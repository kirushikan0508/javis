"""Write the trade-* skills into Jarvis. Run again after changing this file."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
PY = HERE.rsplit("/", 1)[0] + "/OpenJarvis/.venv/Scripts/python.exe"
SKILLS = {
 "trade-analyze": ("analyze", ["symbol"], "Technical analysis of a stock, crypto, forex pair or future: trend, moving averages, RSI, ATR, support and resistance."),
 "trade-research": ("research", ["symbol"], "Trading research on a stock: latest price and the news headlines of the last three days."),
 "trade-scan": ("scan", ["symbols"], "Scan US stocks for daily chart setups such as breakouts, bull flags and oversold bounces. symbols is an optional comma-separated list."),
 "trade-entry": ("entry", ["symbol", "level"], "Check whether a US stock has triggered an entry: a 15-minute opening-range breakout, or a close above an optional price level."),
 "trade-plan": ("plan", ["symbol", "entry", "stop", "target"], "Build a US stock day-trade plan from an entry and a stop: target, position size and a check against the saved risk limits. Places nothing."),
 "trade-risk": ("risk", ["account", "risk_pct", "entry", "stop", "target"], "Risk management and position size for any market from account size, risk percent, entry, stop and an optional target."),
 "trade-replay": ("replay", ["symbol", "entry", "stop", "target"], "Replay a US stock day trade thousands of times on past price moves to see how often the stop or the target came first."),
 "trade-rating": ("rating", ["symbol", "interval"], "Live TradingView price, indicator rating, RSI, ADX, MACD and averages for a symbol. interval is optional, such as 1h, 4h or 1D."),
 "trade-tvnews": ("tvnews", ["symbol"], "Latest TradingView news headlines for a stock, crypto, forex pair or future."),
 "trade-tradingview": ("tradingview", ["symbol", "entry", "stop", "target"], "Connect a plan to TradingView: a chart link and a Pine Script with entry, stop, target and alerts."),
}
root = os.path.join(os.path.expanduser("~"), ".openjarvis", "skills")
for name, (cmd, params, desc) in SKILLS.items():
    line = '"%s" -I "%s/jarvis_trade.py" %s %s' % (PY, HERE, cmd, " ".join('"{%s}"' % p for p in params))
    args = json.dumps({"command": line, "timeout": 120, "working_dir": HERE})
    d = os.path.join(root, name); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "skill.toml"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write('[skill]\nname = "%s"\nversion = "0.1.0"\nauthor = "local"\ndescription = "%s"\ntags = ["trading"]\nrequired_capabilities = ["code:execute"]\n\n'
                 "[[skill.steps]]\ntool_name = \"shell_exec\"\narguments_template = '''%s'''\noutput_key = \"report\"\n" % (name, desc, args))
    print("wrote", d)
