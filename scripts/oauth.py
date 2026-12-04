"""Provider login through the user's browser with a local loopback callback."""

from base64 import b64encode
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
import secrets
import sys
from time import monotonic
from urllib.parse import parse_qs, urlencode, urlsplit

from catalog import require
import providers

AUTHORIZE = {
    "naver-cafe": "https://nid.naver.com/oauth2.0/authorize",
    "qiita": "https://qiita.com/api/v2/oauth/authorize",
    "reddit": "https://www.reddit.com/api/v1/authorize",
}


def authorization_url(provider, client_id, uri, state):
    params = {"client_id": client_id, "state": state, "redirect_uri": uri}
    if provider != "qiita":
        params["response_type"] = "code"
    if provider == "reddit":
        params.update(scope="identity submit read", duration="temporary")
    elif provider == "qiita":
        params["scope"] = "read_qiita write_qiita"
    return AUTHORIZE[provider] + "?" + urlencode(params)


def exchange(provider, code, state, client_id, secret, uri, request=providers.request_json):
    if provider == "qiita":
        result = request("POST", "https://qiita.com/api/v2/access_tokens", {}, {
            "client_id": client_id, "client_secret": secret, "code": code,
        })
        require("write_qiita" in result.get("scopes", []), "Qiita did not return write_qiita scope")
        token = result.get("token")
    elif provider == "naver-cafe":
        args = {"grant_type": "authorization_code", "client_id": client_id, "client_secret": secret,
                "code": code, "state": state, "redirect_uri": uri}
        result = request("GET", "https://nid.naver.com/oauth2.0/token?" + urlencode(args), {})
        token = result.get("access_token")
    elif provider == "reddit":
        credentials = b64encode(f"{client_id}:{secret}".encode()).decode()
        result = request("POST", "https://www.reddit.com/api/v1/access_token", {"Authorization": f"Basic {credentials}"},
                         {"grant_type": "authorization_code", "code": code, "redirect_uri": uri}, form=True)
        require({"identity", "submit", "read"} <= set(result.get("scope", "").split()), "Reddit did not return the identity, submit and read scopes")
        token = result.get("access_token")
    else:
        raise ValueError("provider does not use this OAuth flow")
    require(isinstance(token, str) and token and not any(x.isspace() for x in token), "provider did not issue a valid token")
    return token


def callback_params(path, state):
    url = urlsplit(path)
    if url.path != "/callback":
        return None
    values = parse_qs(url.query)
    observed = values.get("state", [])
    if len(observed) != 1 or not secrets.compare_digest(observed[0].encode(), state.encode()):
        return None
    code = values.get("code", [])
    if "error" in values or len(code) != 1:
        return {"error": True}
    return {"code": code[0]}


def oauth_login(connection, port, approved_reddit_app=False):
    provider = connection["provider"]
    require(provider in AUTHORIZE, "provider has no loopback login; use its official connection flow")
    require(provider != "reddit" or approved_reddit_app, "Reddit requires an app approved for this use")
    require(1024 <= port <= 65535, "choose a callback port between 1024 and 65535")
    require(connection.get("token_env") is None, "remove token_env to use local OAuth credentials")
    client_id = os.environ.get("COMMUNITY_MARKET_CLIENT_ID", "")
    secret = os.environ.get("COMMUNITY_MARKET_CLIENT_SECRET", "")
    require(client_id and secret, "set COMMUNITY_MARKET_CLIENT_ID and COMMUNITY_MARKET_CLIENT_SECRET")
    state = secrets.token_urlsafe(32)
    uri = f"http://127.0.0.1:{port}/callback"
    received = {}

    class Callback(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = callback_params(self.path, state)
            self.send_response(200 if payload and "code" in payload else 400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if payload:
                received.update(payload)
            self.wfile.write(b"You can close this tab and return to the terminal.")

        def log_message(self, *_args):
            pass

    with HTTPServer(("127.0.0.1", port), Callback) as server:
        server.timeout = 1
        print("Open this provider authorization URL in your browser:", file=sys.stderr)
        print(authorization_url(provider, client_id, uri, state), file=sys.stderr, flush=True)
        expires = monotonic() + 180
        while not received and monotonic() < expires:
            server.handle_request()
    require("code" in received, "authorization was declined or did not complete")
    token = exchange(provider, received["code"], state, client_id, secret, uri)
    account = providers.account_identity(connection, token)
    require(not connection.get("account") or connection["account"] == account, "login returned a different account")
    providers.write_token(provider, account, token)
    return {"mode": "api", "provider": provider, "account": account}
