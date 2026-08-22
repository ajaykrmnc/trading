import json
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


class HttpError(RuntimeError):
    pass


class UrllibHttpClient:
    def request_bytes(
        self, request, attempts=4, timeout=30, allow_not_found=False
    ):
        last_error = None
        for attempt in range(attempts):
            try:
                with urlopen(request, timeout=timeout) as response:
                    return response.read()
            except HTTPError as error:
                if allow_not_found and error.code == 404:
                    return None
                last_error = error
                if error.code != 429 and error.code < 500:
                    break
            except (URLError, TimeoutError) as error:
                last_error = error

            if attempt + 1 < attempts:
                time.sleep(1.5 * (2**attempt))

        status = getattr(last_error, "code", "network error")
        raise HttpError(f"HTTP request failed ({status})")

    def request_json(self, request, **kwargs):
        raw = self.request_bytes(request, **kwargs)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise HttpError("Invalid JSON response") from error
