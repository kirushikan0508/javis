"""Read-only link to TradingView's official MCP server. Standard library only.

  tv.py login    sign in on tradingview.com in your browser
  tv.py status   is Jarvis signed in?
  tv.py tools    list the read-only features available
  tv.py call TOOL '{"json": "arguments"}'
  tv.py logout   revoke the access and delete it from this PC

The token is encrypted with Windows DPAPI, so only this Windows account can read
it. Anything outside READ_ONLY is refused here, before it reaches TradingView.
"""
import base64, ctypes, hashlib, http.server, json, os, secrets, sys, time
import urllib.error, urllib.parse, urllib.request, webbrowser
from ctypes import wintypes

MCP = "https://mcp.tradingview.com/mcp"
AUTH = "https://www.tradingview.com/mcp/oauth"
SCOPE = "mcp:read mcp:tools"
STORE = os.path.join(os.path.expanduser("~"), ".openjarvis", "tradingview.bin")
UA = "JarvisPersonal/1.0"
READ_ONLY = {"list_watchlists", "get_watchlist", "get_ohlcv", "get_economic_data",
             "get_economic_symbols", "search_symbols", "get_symbol_data", "run_screener", "get_symbol_data_batch",
             "get_screener_columns", "get_technicals_rating", "get_news", "get_news_story", "get_documents",
             "get_document_view", "get_economic_calendar", "list_alerts", "get_alerts", "get_alerts_log",
             "validate_pine_script"}


def full(name):
    """TradingView's own name for one of the short names above."""
    return ("mcp-watchlist-" if name in ("list_watchlists", "get_watchlist") else "mcp-tv-") + name.replace("_", "-")


FULL = {full(n): n for n in READ_ONLY}


class TVError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None  # never carry a token or code to another address


OPENER = urllib.request.build_opener(NoRedirect)


class Blob(ctypes.Structure):
    _fields_ = [("n", wintypes.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]


def dpapi(data, protect):
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    buf = ctypes.create_string_buffer(data, len(data))
    src, dst = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise TVError("Windows could not %s the saved sign-in" % ("encrypt" if protect else "read"))
    try:
        return ctypes.string_at(dst.p, dst.n)
    finally:
        ctypes.windll.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        ctypes.windll.kernel32.LocalFree(dst.p)


def save(d):
    os.makedirs(os.path.dirname(STORE), exist_ok=True)
    with open(STORE + ".tmp", "wb") as fh:
        fh.write(dpapi(json.dumps(d).encode(), True))
    os.replace(STORE + ".tmp", STORE)


def load():
    if not os.path.exists(STORE):
        raise TVError("Not signed in to TradingView. Run: trade.cmd tv login")
    with open(STORE, "rb") as fh:
        return json.loads(dpapi(fh.read(), False))


def post(url, data, form=False, headers=None):
    body = urllib.parse.urlencode(data).encode() if form else json.dumps(data).encode()
    h = {"Content-Type": "application/x-www-form-urlencoded" if form else "application/json",
         "Accept": "application/json", "User-Agent": UA}
    h.update(headers or {})
    return OPENER.open(urllib.request.Request(url, body, h), timeout=60)


def oauth(path, data, form=True):
    try:
        raw = post(AUTH + path, data, form).read()
        return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        try: why = json.loads(e.read()).get("error", "")
        except Exception: why = ""
        raise TVError("TradingView sign-in service answered HTTP %d %s" % (e.code, str(why)[:80]))
    except (OSError, ValueError) as e:
        raise TVError("could not reach the TradingView sign-in service (%s)" % type(e).__name__)


def keep(client_id, t, old=None):
    if not t.get("access_token"): raise TVError("TradingView sent no access token")
    save({"client_id": client_id, "access": t["access_token"], "refresh": t.get("refresh_token") or (old or {}).get("refresh"),
          "until": time.time() + int(t.get("expires_in") or 3600)})


def login(open_browser=webbrowser.open, wait=300):
    got, state = {}, secrets.token_urlsafe(24)

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            ok = u.path == "/callback" and secrets.compare_digest(q.get("state", ""), state)
            if ok: got.update(q)
            self.send_response(200 if ok else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<h2>Done. You can close this tab and go back to the terminal.</h2>" if ok else b"Not found")

        def log_message(self, *a): pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    srv.timeout = 1
    try:
        back = "http://127.0.0.1:%d/callback" % srv.server_port
        cid = oauth("/register", {"client_name": "Jarvis (personal)", "redirect_uris": [back], "grant_types": ["authorization_code", "refresh_token"],
                                  "response_types": ["code"], "token_endpoint_auth_method": "none", "scope": SCOPE}, form=False).get("client_id")
        if not cid: raise TVError("TradingView did not register the app")
        ver = secrets.token_urlsafe(64)
        chal = base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).rstrip(b"=").decode()
        url = AUTH + "/authorize?" + urllib.parse.urlencode({"response_type": "code", "client_id": cid, "redirect_uri": back, "scope": SCOPE,
                                                             "state": state, "code_challenge": chal, "code_challenge_method": "S256", "resource": MCP})
        print("Opening TradingView in your browser. Check the address is www.tradingview.com, then sign in and approve.")
        print("If nothing opens, paste this into your browser:\n" + url, flush=True)
        open_browser(url)
        end = time.time() + wait
        while not got and time.time() < end: srv.handle_request()
    finally:
        srv.server_close()
    if not got: raise TVError("no sign-in within %d minutes. Run it again when ready" % (wait // 60))
    if "code" not in got: raise TVError("sign-in was not approved (%s)" % got.get("error", "no code")[:80])
    keep(cid, oauth("/token", {"grant_type": "authorization_code", "code": got["code"], "redirect_uri": back, "client_id": cid,
                               "code_verifier": ver, "resource": MCP}))
    print("Signed in. Jarvis can now read TradingView data.")


def token():
    s = load()
    if time.time() > s["until"] - 60:
        if not s.get("refresh"): raise TVError("The TradingView sign-in expired. Run: trade.cmd tv login")
        try: keep(s["client_id"], oauth("/token", {"grant_type": "refresh_token", "refresh_token": s["refresh"], "client_id": s["client_id"], "resource": MCP}), s)
        except TVError as e: raise TVError("%s. If this continues, run: trade.cmd tv login" % e)
        s = load()
    return s["access"]


class Client:
    def __init__(self):
        self.h = {"Accept": "application/json, text/event-stream", "Authorization": "Bearer " + token()}
        self.n = 0
        r = self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "jarvis-personal", "version": "1.0"}})
        self.h["MCP-Protocol-Version"] = r.get("protocolVersion", "2025-06-18")
        self.rpc("notifications/initialized", None)

    def rpc(self, method, params):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            self.n += 1; msg.update(id=self.n, params=params)
        try:
            r = post(MCP, msg, headers=self.h)
            if r.headers.get("Mcp-Session-Id"): self.h["Mcp-Session-Id"] = r.headers["Mcp-Session-Id"]
            if params is None: r.read(); return {}
            if "event-stream" in (r.headers.get("Content-Type") or ""):
                for line in r:
                    if line.startswith(b"data:"):
                        try: d = json.loads(line[5:])
                        except ValueError: continue
                        if d.get("id") == self.n: break
                else: raise TVError("TradingView sent no answer")
            else: d = json.loads(r.read())
        except urllib.error.HTTPError as e:
            raise TVError({401: "TradingView did not accept the sign-in. Run: trade.cmd tv login", 403: "your TradingView plan or permissions do not allow this",
                           429: "your TradingView plan's call limit is used up for now"}.get(e.code, "TradingView answered HTTP %d" % e.code))
        except (OSError, ValueError) as e:
            raise TVError("could not reach TradingView (%s)" % type(e).__name__)
        if "error" in d: raise TVError("TradingView: " + str(d["error"].get("message"))[:300])
        return d["result"]

    def tools(self):
        out, cur = [], None
        while True:
            r = self.rpc("tools/list", {"cursor": cur} if cur else {})
            out += r["tools"]; cur = r.get("nextCursor")
            # Both our list and TradingView's own label must say read-only.
            if not cur: return [dict(t, name=FULL[t["name"]]) for t in out if t["name"] in FULL and (t.get("annotations") or {}).get("readOnlyHint") is True]

    def call(self, name, args):
        if name not in READ_ONLY: raise TVError("%s is not on Jarvis's read-only list, so it was not sent" % name)
        r = self.rpc("tools/call", {"name": full(name), "arguments": args})
        text = "\n".join(c.get("text", "") for c in r.get("content", []) if c.get("type") == "text")
        if "QUOTA_EXCEEDED" in text:
            raise TVError("your TradingView plan's request limit is used up. Wait at least 10 minutes; a daily limit resets later. The analyze, research and risk commands still work")
        if r.get("isError"): raise TVError("TradingView: " + text[:500])
        return text or json.dumps(r.get("structuredContent", {}))


def logout():
    if not os.path.exists(STORE): print("Already signed out."); return
    try:
        s = load(); oauth("/revoke", {"token": s.get("refresh") or s["access"], "client_id": s["client_id"]})
        print("Access revoked at TradingView.")
    except TVError as e: print("Could not confirm the revoke (%s). Remove Jarvis in your TradingView account too." % e)
    finally: os.remove(STORE)
    print("Deleted from this PC.")


def main(a):
    cmd = a[0] if a else "status"
    try:
        if cmd == "login": login()
        elif cmd == "logout": logout()
        elif cmd == "status": Client(); print("Signed in, and TradingView is answering.")
        elif cmd == "tools":
            for t in Client().tools(): print("%-24s %s" % (t["name"], " ".join((t.get("description") or "").split())[:110]))
        elif cmd == "schema":
            for t in Client().tools():
                if t["name"] in a[1:]: print(json.dumps(t, indent=1))
        elif cmd == "call" and len(a) > 1: print(Client().call(a[1], json.loads(a[2]) if len(a) > 2 else {}))
        else: print(__doc__)
    except TVError as e: print("ERROR: %s" % e); return 1
    except KeyboardInterrupt: print("Stopped."); return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
