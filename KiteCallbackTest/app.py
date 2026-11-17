#!/usr/bin/env python3
"""Local Kite Connect login callback that stores the daily access token."""

import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

HOST = "localhost"
PORT = 3000


def find_env_path():
    candidate = Path(__file__).resolve().with_name(".env")
    return candidate if candidate.is_file() else None


def load_dotenv(path):
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key:
            os.environ.setdefault(key, value)


def update_dotenv(path, key, value):
    prefix = key + "="
    lines = path.read_text(encoding="utf-8").splitlines()
    replacement_index = next(
        (index for index, line in enumerate(lines) if line.lstrip().startswith(prefix)),
        None,
    )
    replacement = prefix + value
    if replacement_index is None:
        lines.append(replacement)
    else:
        lines[replacement_index] = replacement

    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".env.", suffix=".tmp", dir=str(path.parent), text=True
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as temporary_file:
            temporary_file.write("\n".join(lines) + "\n")
        os.chmod(temporary_name, path.stat().st_mode)
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def exchange_request_token(api_key, api_secret, request_token):
    checksum = hashlib.sha256(
        (api_key + request_token + api_secret).encode("utf-8")
    ).hexdigest()
    body = urlencode(
        {
            "api_key": api_key,
            "request_token": request_token,
            "checksum": checksum,
        }
    ).encode("utf-8")
    request = Request(
        "https://api.kite.trade/session/token",
        data=body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Kite-Version": "3",
        },
        method="POST",
    )
    with urlopen(request, timeout=15) as response:
        payload = json.load(response)

    access_token = payload.get("data", {}).get("access_token")
    if not access_token:
        raise ValueError("Kite returned success without an access token")
    return access_token


def create_handler(api_key, api_secret, env_path):
    class KiteCallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlsplit(self.path)

            if parsed.path == "/health":
                self.send_json(200, {"status": "ready"})
                return

            if parsed.path == "/kite/login":
                login_url = "https://kite.trade/connect/login?" + urlencode(
                    {"api_key": api_key, "v": "3"}
                )
                self.send_response(302)
                self.send_header("Location", login_url)
                self.end_headers()
                return

            if parsed.path == "/kite/callback":
                self.handle_callback(parsed.query)
                return

            if parsed.path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return

            self.send_text(404, "Not found")

        def handle_callback(self, query_string):
            query = parse_qs(query_string)
            status = query.get("status", [""])[0]
            request_token = query.get("request_token", [""])[0]
            if status.lower() != "success" or not request_token:
                self.send_text(
                    400,
                    "Kite login was not successful or no request_token was returned.",
                )
                return

            try:
                access_token = exchange_request_token(
                    api_key, api_secret, request_token
                )
                update_dotenv(env_path, "KITE_ACCESS_TOKEN", access_token)
            except (
                HTTPError,
                URLError,
                TimeoutError,
                ValueError,
                json.JSONDecodeError,
            ) as error:
                status_code = error.code if isinstance(error, HTTPError) else 502
                print("Kite session exchange failed (HTTP {}).".format(status_code))
                self.send_text(502, "Kite session exchange failed. Check the terminal.")
                return

            timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
            print("Kite session exchange succeeded at {}.".format(timestamp))
            self.send_text(
                200,
                "Kite authentication succeeded. The daily access token was saved "
                "in the ignored .env file.",
            )

        def send_text(self, status_code, message):
            encoded = message.encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def send_json(self, status_code, payload):
            encoded = json.dumps(payload).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, message_format, *args):
            # Do not log callback query parameters because they contain the
            # short-lived request_token.
            safe_path = urlsplit(self.path).path
            print(
                '{} - "{} {}" {}'.format(
                    self.client_address[0], self.command, safe_path, args[1]
                )
            )

    return KiteCallbackHandler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify-config",
        action="store_true",
        help="verify .env credentials without starting the callback server",
    )
    args = parser.parse_args()

    env_path = find_env_path()
    if env_path is None:
        raise SystemExit("Unable to find KiteCallbackTest/.env.")
    load_dotenv(env_path)

    api_key = os.environ.get("KITE_API_KEY", "").strip()
    api_secret = os.environ.get("KITE_API_SECRET", "").strip()
    if not api_key or not api_secret:
        raise SystemExit("Set KITE_API_KEY and KITE_API_SECRET in .env.")

    if args.verify_config:
        print("Kite configuration loaded successfully (values not displayed).")
        return

    server = ThreadingHTTPServer(
        (HOST, PORT), create_handler(api_key, api_secret, env_path)
    )
    print("Kite callback listening on http://{}:{}".format(HOST, PORT))
    print("Open http://{}:{}/kite/login".format(HOST, PORT))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nKite callback stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
