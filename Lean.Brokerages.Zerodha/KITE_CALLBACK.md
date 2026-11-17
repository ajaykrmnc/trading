# Zerodha Kite callback URL

The redirect URL registered for this local Zerodha Kite Connect setup is:

```text
http://localhost:3000/kite/callback
```

Register this exact value in the **Redirect URL** field for the app in the
Zerodha Kite Connect developer console.

After a user signs in and authorizes the app, Kite redirects the browser to
this address and includes a short-lived `request_token` query parameter:

```text
http://localhost:3000/kite/callback?request_token=...&action=login&status=success
```

The local application listening on port `3000` should read the
`request_token` and exchange it on the server for a Kite Connect access token.
Do not expose the API secret or access token in browser code.

For production, register a separate HTTPS callback URL that belongs to the
deployed application.
