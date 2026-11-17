# Kite Connect real authentication test

This is a local, one-time authentication test for the registered callback URL:

```text
http://localhost:3000/kite/callback
```

It saves the daily access token to the ignored `KiteCallbackTest/.env` file as
`KITE_ACCESS_TOKEN`, but never displays it. A successful response confirms that
the API key, API secret, registered callback URL, and Kite login flow work
together.

## Before running

1. In the Kite developer console, revoke the API secret previously shared in
   chat and generate a new one.
2. Confirm that the app's registered redirect URL is exactly
   `http://localhost:3000/kite/callback`.
3. Copy `KiteCallbackTest/.env.example` to `KiteCallbackTest/.env`, then
   replace the placeholder values with
   the newly generated credentials. This file is ignored by Git. The app loads
   it automatically when run from the repository root.

   Alternatively, set the values only for one terminal session:

```zsh
export KITE_API_KEY='your_api_key'
export KITE_API_SECRET='your_new_api_secret'
```

Do not put either value in source files, `config.json`, Git, or screenshots.

## Run the Python callback

From the repository root:

```zsh
python3 KiteCallbackTest/app.py
```

Leave that process running. In the same browser, visit:

```text
http://localhost:3000/kite/login
```

Log in to Kite and approve the app. Kite returns to `/kite/callback`; success
in the browser and terminal means the real authentication test passed.

The Kite access token is normally valid for the trading day. Repeat the login
flow each trading day before starting LEAN.

The Python version uses only the standard library, so no package installation
is required.
