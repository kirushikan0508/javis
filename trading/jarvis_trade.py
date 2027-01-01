"""Trading helper behind the Jarvis trade-* skills. Standard library only.

It reads public prices and does arithmetic. It never places an order and has no
broker connection. Values that Jarvis leaves unfilled (like "{entry}") count as
missing.
"""
import json, os, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(BASE, "tools")
NOTE = "Education and tooling, not financial advice. Free prices can be delayed or wrong; check your broker."
ASCII = {0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0x2013: "-", 0x2014: "-", 0x2026: "..."}


def out(text=""):
    print(text.translate(ASCII).encode("ascii", "replace").decode(), flush=True)


def fail(msg):
    out("ERROR: " + msg)
    sys.exit(2)


def given(v):
    return bool(v) and not re.fullmatch(r"\{\w*\}", v)


def symbol(v):
    if not given(v):
        fail("a symbol is needed, e.g. symbol=TSLA, BTC-USD, EURUSD=X or GC=F")
    v = v.strip().upper()
    if not re.fullmatch(r"[A-Z0-9^][A-Z0-9.\-=^]{0,14}", v):
        fail("that does not look like a symbol")
    return v


def number(v, name, required=True):
    if not given(v):
        if required:
            fail("%s is needed, e.g. %s=100" % (name, name))
        return None
    try:
        x = float(v.replace(",", "").replace("$", "").replace("%", ""))
    except ValueError:
        fail("%s must be a number" % name)
    if not 0 < x < 1e12:
        fail("%s must be above 0" % name)
    return x


def tool(name, *args):
    """Run one of the trading tools in this folder and show what it says."""
    if not os.path.exists(os.path.join(TOOLS, name + ".py")):
        fail("this command needs trading/tools/%s.py, which is not part of this repo" % name)
    env = dict(os.environ, PYTHONUTF8="1")
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(TOOLS, name + ".py"), *args],
                       cwd=BASE, env=env, capture_output=True, text=True, encoding="utf-8", timeout=240)
    text = (r.stdout + ("\n" + r.stderr if r.stderr.strip() else "")).strip()
    # These tools name Claude-only helpers as next steps; Jarvis does not have them.
    text = "\n".join(l for l in text.splitlines() if not re.match(r"\s*Next: ", l))
    out(text)
    return r.returncode


def bars(sym):
    q = urllib.parse.quote(sym, safe="")
    err = None
    for host in ("query2", "query1"):
        req = urllib.request.Request("https://%s.finance.yahoo.com/v8/finance/chart/%s?range=2y&interval=1d" % (host, q),
                                     headers={"User-Agent": "Mozilla/5.0"})
        try:
            d = json.load(urllib.request.urlopen(req, timeout=20))["chart"]["result"][0]
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                fail("no data for %s. Use Yahoo symbols: TSLA, BTC-USD, EURUSD=X, GC=F (gold), ^GSPC" % sym)
            err = e
        except (OSError, KeyError, TypeError, IndexError, ValueError) as e:
            err = e
        time.sleep(1)
    else:
        fail("could not get prices: %s" % err)
    k = d["indicators"]["quote"][0]
    rows = [r for r in zip(d["timestamp"], k["open"], k["high"], k["low"], k["close"], k["volume"])
            if None not in r[:5]]
    if len(rows) < 30:
        fail("not enough price history for %s" % sym)
    return d["meta"], rows


def rsi(c, n=14):
    gains = [max(b - a, 0) for a, b in zip(c, c[1:])]
    losses = [max(a - b, 0) for a, b in zip(c, c[1:])]
    g, l = sum(gains[:n]) / n, sum(losses[:n]) / n
    for x, y in zip(gains[n:], losses[n:]):
        g, l = (g * (n - 1) + x) / n, (l * (n - 1) + y) / n
    return 100.0 if l == 0 else 100 - 100 / (1 + g / l)


def atr(rows, n=14):
    tr = [max(b[2] - b[3], abs(b[2] - a[4]), abs(b[3] - a[4])) for a, b in zip(rows, rows[1:])]
    v = sum(tr[:n]) / n
    for x in tr[n:]:
        v = (v * (n - 1) + x) / n
    return v


def fmt(x):
    return "%.5f" % x if x < 10 else "{:,.2f}".format(x)


def levels(rows, price, a):
    """Swing highs and lows (3 bars each side) from the last 120 bars, merged within half an ATR."""
    r = rows[-120:]
    pts = []
    for i in range(3, len(r) - 3):
        w = r[i - 3:i + 4]
        if r[i][2] == max(b[2] for b in w): pts.append(r[i][2])
        if r[i][3] == min(b[3] for b in w): pts.append(r[i][3])
    groups = []
    for p in sorted(pts):
        if groups and p - groups[-1][-1] <= a / 2: groups[-1].append(p)
        else: groups.append([p])
    lv = [(sum(g) / len(g), len(g)) for g in groups]
    return [x for x in lv if x[0] < price][-3:][::-1], [x for x in lv if x[0] > price][:3]


def latest(sym, meta):
    """The newest quote with its time and age, because a daily bar can be hours or days old."""
    now = time.time()
    def line(label, value, ts):
        old = max(now - ts, 0) / 60
        age = "%d min ago" % old if old < 120 else "%.0f hours ago" % (old / 60) if old < 2880 else "%.0f days ago" % (old / 1440)
        out("  %-12s %s  at %s your time (%s)" % (label, fmt(value), datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M"), age))
    if meta.get("regularMarketPrice") and meta.get("regularMarketTime"):
        line("Latest trade", meta["regularMarketPrice"], meta["regularMarketTime"])
    if sym != "GC=F": return
    out("               this is the %s futures contract, which differs from spot gold (XAU/USD)" % (meta.get("shortName") or "gold"))
    try:
        req = urllib.request.Request("https://api.gold-api.com/price/XAU", headers={"User-Agent": "Mozilla/5.0"})
        d = json.load(urllib.request.urlopen(req, timeout=10))
        line("Spot gold", float(d["price"]), datetime.fromisoformat(d["updatedAt"].replace("Z", "+00:00")).timestamp())
    except (OSError, KeyError, TypeError, ValueError):
        out("  Spot gold    not available right now")


def analyze(a):
    sym = symbol(a[0] if a else "")
    meta, rows = bars(sym)
    c = [r[4] for r in rows]
    price, at = c[-1], atr(rows)
    day = datetime.fromtimestamp(rows[-1][0] + meta.get("gmtoffset", 0), timezone.utc).strftime("%Y-%m-%d")
    out("%s daily analysis, last bar %s (%s)" % (sym, day, meta.get("currency", "?")))
    latest(sym, meta)
    out("  Daily close  %s  (%+.2f%% on the day, %+.1f%% over 20 bars)" % (fmt(price), (price / c[-2] - 1) * 100, (price / c[-21] - 1) * 100))
    ma = {n: sum(c[-n:]) / n for n in (20, 50, 200) if len(c) >= n}
    for n, v in ma.items():
        out("  %-12s %s  price is %s" % ("%d-day avg" % n, fmt(v), "above" if price > v else "below"))
    if len(ma) == 3:
        up = price > ma[50] > ma[200]; down = price < ma[50] < ma[200]
        out("  Trend        %s" % ("UP (price > 50-day > 200-day)" if up else "DOWN (price < 50-day < 200-day)" if down else "MIXED (averages disagree)"))
    r = rsi(c)
    out("  RSI 14       %.1f  %s" % (r, "overbought zone" if r >= 70 else "oversold zone" if r <= 30 else "neutral zone"))
    out("  ATR 14       %s  (%.1f%% of price: a normal day's range)" % (fmt(at), at / price * 100))
    yr = rows[-252:]
    out("  52-week      low %s, high %s" % (fmt(min(x[3] for x in yr)), fmt(max(x[2] for x in yr))))
    vol = [x[5] or 0 for x in rows[-21:]]
    if sum(vol[:-1]):
        out("  Volume       %.2fx the 20-day average" % (vol[-1] / (sum(vol[:-1]) / 20)))
    sup, res = levels(rows, price, at)
    out("  Resistance   " + (", ".join("%s (%d touch%s)" % (fmt(p), n, "" if n == 1 else "es") for p, n in res) or "none found above in 120 bars"))
    out("  Support      " + (", ".join("%s (%d touch%s)" % (fmt(p), n, "" if n == 1 else "es") for p, n in sup) or "none found below in 120 bars"))
    out("The averages, RSI and levels use the daily close, not the latest trade.")
    out("These describe past prices. They do not say where the price goes next.")
    out(NOTE)


def risk(a):
    a = list(a) + [""] * 5
    acct, pct = number(a[0], "account"), number(a[1], "risk_pct")
    entry, stop, target = number(a[2], "entry"), number(a[3], "stop"), number(a[4], "target", False)
    if entry == stop: fail("the entry and the stop cannot be the same price")
    if pct > 100: fail("risk_pct is a percent of the account, e.g. risk_pct=1")
    long = entry > stop
    if target and (target > entry) != long: fail("the target must be on the other side of the entry from the stop")
    per, loss = abs(entry - stop), acct * pct / 100
    units = loss / per
    out("Position size, %s trade" % ("long (buy)" if long else "short (sell)"))
    out("  Entry %s, stop %s: risk %s per unit (%.2f%%)" % (fmt(entry), fmt(stop), fmt(per), per / entry * 100))
    out("  Max loss     %s  (%g%% of %s)" % (fmt(loss), pct, fmt(acct)))
    out("  Size         %s units (whole units: %d)" % ("{:,.4f}".format(units), int(units + 1e-6)))
    out("  Value        %s  (%.2fx the account)" % (fmt(units * entry), units * entry / acct))
    if units * entry > acct: out("  WARNING      bigger than the account: this needs leverage, which raises the risk")
    if pct > 2: out("  WARNING      10 losses in a row at %g%% would leave %.0f%% of the account" % (pct, (1 - min(pct, 100) / 100) ** 10 * 100))
    if target:
        rr = abs(target - entry) / per
        out("  Target %s: reward:risk %.2f, break-even win rate %.0f%% before costs" % (fmt(target), rr, 100 / (1 + rr)))
    out("  Assumes the price and the account use the same currency, and 1 unit = 1 share or coin")
    out("  (forex: 100,000 units = 1 lot; futures and CFDs have their own contract size).")
    out("A stop can fill worse than its price in a fast market. " + NOTE)


def plan(a):
    a = list(a) + [""] * 4
    sym = symbol(a[0]); e, s, t = number(a[1], "entry"), number(a[2], "stop"), number(a[3], "target", False)
    out("--- 1. Exit plan ---")
    if tool("exit", "plan", "--symbol", sym, "--setup", "level", "--entry", repr(e), "--stop", "price:%r" % s,
            "--target", "price:%r" % t if t else "2R", "--write"): sys.exit(1)
    out("\n--- 2. Position size (your limits: trading/trader/config.json) ---")
    if tool("size", "--write"): sys.exit(1)
    out("\n--- 3. Risk check ---")
    tool("check")
    out("\nNothing was placed. Jarvis has no broker connection.")


PINE = '''//@version=6
// Made by Jarvis on @DAY@. Paste into TradingView: Pine Editor > Add to chart.
indicator("Jarvis plan @SYM@", overlay = true)
entry  = input.float(@ENTRY@, "Entry")
stop   = input.float(@STOP@, "Stop")
target = input.float(@TARGET@, "Target")

ema20  = ta.ema(close, 20)
ema50  = ta.ema(close, 50)
ema200 = ta.ema(close, 200)
plot(ema20,  "EMA 20",  color = color.orange)
plot(ema50,  "EMA 50",  color = color.blue)
plot(ema200, "EMA 200", color = color.gray)

plot(entry  > 0 ? entry  : na, "Entry",  color = color.aqua,  linewidth = 2)
plot(stop   > 0 ? stop   : na, "Stop",   color = color.red,   linewidth = 2)
plot(target > 0 ? target : na, "Target", color = color.green, linewidth = 2)

hitEntry  = ta.cross(close, entry)
hitStop   = ta.cross(close, stop)
hitTarget = ta.cross(close, target)
alertcondition(entry  > 0 and hitEntry,  "Entry crossed",  "@SYM@ crossed the planned entry")
alertcondition(stop   > 0 and hitStop,   "Stop crossed",   "@SYM@ crossed the planned stop")
alertcondition(target > 0 and hitTarget, "Target crossed", "@SYM@ crossed the planned target")
'''


def tv_symbol(sym):
    """Yahoo-style symbol -> TradingView symbol."""
    tv = {"GC=F": "COMEX:GC1!", "SI=F": "COMEX:SI1!", "CL=F": "NYMEX:CL1!", "ES=F": "CME_MINI:ES1!", "NQ=F": "CME_MINI:NQ1!",
          "^GSPC": "SP:SPX", "^NDX": "NASDAQ:NDX", "^VIX": "TVC:VIX"}.get(sym)
    if not tv:
        tv = sym[:-2] if sym.endswith("=X") else sym.replace("-", "") if re.search(r"-(USD|USDT|EUR|GBP)$", sym) else sym.replace("-", ".")
    return tv


def tv_call(name, args):
    sys.path.insert(0, BASE)
    import tv
    try:
        # TradingView can add a note (such as a usage warning) after the data.
        text = tv.Client().call(name, args).lstrip()
        data, end = json.JSONDecoder().raw_decode(text)
        if text[end:].strip(): out("Note from TradingView: " + " ".join(text[end:].split())[:300])
        return data
    except tv.TVError as e:
        fail(str(e))
    except ValueError:
        fail("TradingView sent an answer Jarvis could not read")


def listing(raw):
    """The EXCHANGE:TICKER that TradingView needs. Stock lookups are remembered, to save daily calls."""
    raw = raw.strip().upper()
    if re.fullmatch(r"[A-Z0-9_]{1,15}:[A-Z0-9.!_]{1,20}", raw): return raw
    sym = symbol(raw)
    tvs = tv_symbol(sym)
    if ":" in tvs: return tvs
    if sym.endswith("=X"): return "FX:" + tvs
    if re.search(r"-(USD|EUR|GBP)$", sym): return "COINBASE:" + tvs
    if sym.endswith("-USDT"): return "BINANCE:" + tvs
    path = os.path.join(BASE, "trader", "tv_symbols.json")
    try:
        with open(path, encoding="utf-8") as fh: known = json.load(fh)
    except (OSError, ValueError): known = {}
    if sym not in known:
        found = (tv_call("search_symbols", {"query": tvs}).get("data") or {}).get("symbols") or []
        ids = [x.get("symbol", "") for x in found]
        us = [i for i in ids if i in ("NASDAQ:" + tvs, "NYSE:" + tvs, "AMEX:" + tvs)]
        if not us: fail("no US listing found for %s. Use the full name, e.g. one of: %s" % (sym, ", ".join(ids[:5]) or "EXCHANGE:TICKER"))
        known[sym] = us[0]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh: json.dump(known, fh, indent=1)
    return known[sym]


def rating(a):
    a = list(a) + [""] * 2
    frame = a[1].strip() if given(a[1]) else "1D"
    if frame not in ("1m", "5m", "15m", "30m", "1h", "2h", "4h", "1D", "1W", "1M"):
        fail("interval must be one of 1m 5m 15m 30m 1h 2h 4h 1D 1W 1M")
    sym = listing(a[0])
    d = tv_call("get_technicals_rating", {"symbol": sym, "interval": frame}).get("data") or fail("TradingView has no rating for " + sym)
    o, m, t = d.get("oscillators", {}), d.get("moving_averages", {}), d.get("summary", {})
    if o.get("rsi") is None: fail("TradingView sent no indicator values for %s on %s bars, so there is no rating to show. Try 1D" % (sym, frame))
    f = lambda v: "n/a" if v is None else fmt(v) if abs(v) >= 10 or v > 0 else "%.5f" % v
    label = lambda v: str(v or "n/a").replace("_", " ").lower()
    out("%s on TradingView, %s bars" % (d.get("symbol", sym), d.get("interval", frame)))
    out("  Price        %s  (%+.2f%%)" % (f(d.get("price")), d.get("change") or 0))
    out("  Indicators   %s  (averages: %s, oscillators: %s)" % (label(t.get("recommendation")), label(t.get("ma")), label(t.get("other"))))
    out("  RSI %s | ADX %s | MACD %s vs signal %s" % tuple(f(o.get(k)) for k in ("rsi", "adx", "macd", "macd_signal")))
    out("  EMA 20 %s | EMA 50 %s | EMA 200 %s" % tuple(f(m.get(k)) for k in ("ema20", "ema50", "ema200")))
    if (o.get("adx") or 99) < 20: out("  ADX is under 20: the trend is weak, so average-based ratings are less reliable")
    out("The rating is TradingView's indicator formula, not advice to buy or sell. " + NOTE)


def tvnews(a):
    sym = listing(a[0] if a else "")
    d = tv_call("get_news", {"symbol": sym})
    d = d.get("data", d)
    items = d if isinstance(d, list) else next((v for v in d.values() if isinstance(v, list)), [])
    out("TradingView headlines for %s" % sym)
    for n in items[:12]:
        when = n.get("published")
        out("  %s  %s  (%s)" % (datetime.fromtimestamp(when).strftime("%Y-%m-%d %H:%M") if isinstance(when, (int, float)) else "?",
                                n.get("title", "?"), n.get("provider", "?") if not isinstance(n.get("provider"), dict) else n["provider"].get("name", "?")))
    if not items: out("  none found")


def tradingview(a):
    a = list(a) + [""] * 4
    sym = symbol(a[0])
    vals = [number(v, n, False) for v, n in zip(a[1:4], ("entry", "stop", "target"))]
    tv = tv_symbol(sym)
    code = PINE.replace("@SYM@", sym).replace("@DAY@", datetime.now().strftime("%Y-%m-%d"))
    for k, v in zip(("@ENTRY@", "@STOP@", "@TARGET@"), vals):
        code = code.replace(k, "%.5f" % v if v else "0.0")
    os.makedirs(os.path.join(BASE, "pine"), exist_ok=True)
    path = os.path.join(BASE, "pine", re.sub(r"[^A-Z0-9]", "_", sym) + ".pine")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(code)
    url = "https://www.tradingview.com/chart/?symbol=" + urllib.parse.quote(tv, safe="")
    out("TradingView chart: " + url)
    out("Pine Script saved: " + path)
    out("1. Open the chart link. 2. Open the Pine Editor and paste the script. 3. Click Add to chart.")
    out("Levels: " + ", ".join("%s %s" % (n, fmt(v) if v else "not set") for n, v in zip(("entry", "stop", "target"), vals)))
    out("It draws the levels and the 20/50/200 EMAs, and adds three alert conditions you can switch on.")


def main():
    if len(sys.argv) < 2: fail("no command given")
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "analyze": analyze(a)
    elif cmd == "risk": risk(a)
    elif cmd == "plan": plan(a)
    elif cmd == "tradingview": tradingview(a)
    elif cmd == "research":
        s = symbol(a[0] if a else ""); tool("alerts", "quote", s); out()
        sys.exit(tool("news", "--tickers", s, "--no-sec", "--all", "--hours", "72", "--dry-run"))
    elif cmd == "entry":
        s = symbol(a[0] if a else ""); lv = number(a[1], "level", False) if len(a) > 1 else None
        sys.exit(1 if tool("entry", "check", s, *(["--setup", "level", "--level", repr(lv)] if lv else [])) > 1 else 0)
    elif cmd == "scan":
        raw = a[0] if a and given(a[0]) else "AAPL,MSFT,NVDA,AMZN,GOOGL,META,TSLA,AMD,AVGO,NFLX,JPM,V,UNH,XOM,COST,WMT,LLY,ORCL,CRM,PLTR,COIN,INTC,BA,DIS,UBER"
        sys.exit(tool("scan", "daily", "--symbols", ",".join(symbol(x) for x in raw.split(",") if x.strip())))
    elif cmd == "replay":
        a = list(a) + [""] * 4; s = symbol(a[0]); e, st, t = (number(v, n) for v, n in zip(a[1:4], ("entry", "stop", "target")))
        meta, rows = bars(s)
        day = datetime.fromtimestamp(rows[-1][0] + meta.get("gmtoffset", 0), timezone.utc).strftime("%Y-%m-%d")
        out("Replays a US-stock day trade entered at 10:15 AM New York, using the session of %s." % day)
        sys.exit(tool("timemachine", "run", "--symbol", s, "--entry", repr(e), "--stop", repr(st), "--target", repr(t), "--entry-time", "10:15 AM", "--setup", "level", "--date", day))
    elif cmd == "rating": rating(a)
    elif cmd == "tvnews": tvnews(a)
    elif cmd == "tv": sys.exit(subprocess.call([sys.executable, "-I", "-X", "utf8", os.path.join(BASE, "tv.py"), *a]))
    else: fail("unknown command")


main()
