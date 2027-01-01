# javis

Windows launchers and trading helpers for [OpenJarvis](https://github.com/open-jarvis/OpenJarvis), a personal AI that runs on your own PC.

- Chat with a local model in the terminal or in your browser
- Voice chat, with replies spoken by ElevenLabs
- Trading analysis, position sizing and TradingView data as simple commands and Jarvis skills

This is a personal add-on, not part of OpenJarvis. It **cannot place trades**: there is no broker connection.

## What you need

- Windows 10 or 11
- [Git](https://git-scm.com), [Python](https://www.python.org) 3.11 to 3.13, and [uv](https://docs.astral.sh/uv/)
- [Ollama](https://ollama.com) for the local model
- For the browser page: [Node.js](https://nodejs.org) 22.22 or newer with npm 11.19 or newer
- Optional: an ElevenLabs API key (voice) and a paid TradingView plan (live TradingView data)

## Setup

Run these in PowerShell, one at a time.

1. Get this repo, then OpenJarvis **inside** it. The launchers expect that folder layout.

   ```powershell
   git clone https://github.com/kirushikan0508/javis.git
   cd javis
   git clone https://github.com/open-jarvis/OpenJarvis.git
   ```

2. Install OpenJarvis.

   ```powershell
   cd OpenJarvis
   uv sync --extra desktop
   cd ..
   ```

   This is enough for chat and voice. Jarvis's memory feature also needs a compiled Rust extension (`uv sync --extra desktop --group desktop-native`), which needs C++ build tools. See the [OpenJarvis Windows guide](https://github.com/open-jarvis/OpenJarvis/blob/main/docs/getting-started/windows-native.md).

3. Download a model and create the settings file.

   ```powershell
   ollama pull qwen3.5:2b
   .\jarvis.cmd init --engine ollama --no-analytics --no-download
   ```

   Then open `%USERPROFILE%\.openjarvis\config.toml` and set `default_model = "qwen3.5:2b"`.

4. For the browser page, install its packages.

   ```powershell
   cd OpenJarvis\frontend
   npm ci
   cd ..\..
   ```

5. Add the trading skills to Jarvis.

   ```powershell
   .\OpenJarvis\.venv\Scripts\python.exe trading\make_skills.py
   ```

## Chat

| What | Command |
|---|---|
| Ask one question | `.\jarvis.cmd ask "your question"` |
| Chat in the terminal | `.\jarvis.cmd` |
| Chat in the browser | `powershell -ExecutionPolicy Bypass -File .\start-gui.ps1` |
| Voice chat | `powershell -ExecutionPolicy Bypass -File .\start-voice.ps1` |

### Voice

1. Save your ElevenLabs key as a Windows **user environment variable** named `ELEVENLABS_API_KEY`. Never put it in a file in this folder.
2. Add this to `config.toml`, with the ID of a voice your plan includes:

   ```toml
   [speech]
   tts_backend = "elevenlabs"
   voice_id = "your-voice-id"
   ```

The text of spoken replies is sent to ElevenLabs. Your speech is turned into text on your PC.

## Trading commands

Symbols use Yahoo's style: `TSLA`, `BTC-USD`, `EURUSD=X`, `GC=F` (gold).

| Command | What it does |
|---|---|
| `.\trade.cmd analyze TSLA` | Trend, averages, RSI, ATR, support and resistance |
| `.\trade.cmd risk 2000 1 100 95 110` | Position size from account, risk %, entry, stop and optional target |
| `.\trade.cmd tradingview TSLA 390 380 410` | Chart link and a Pine Script with your entry, stop, target and alerts |
| `.\trade.cmd rating TSLA 1h` | TradingView rating, RSI, ADX and MACD (needs sign-in) |
| `.\trade.cmd tvnews TSLA` | TradingView headlines (needs sign-in) |

In Jarvis, the same features are skills, for example `.\jarvis.cmd skill run trade-analyze -a symbol=TSLA`.

**Not included:** `research`, `scan`, `entry`, `plan` and `replay` call separate scripts in `trading/tools` that are not in this repo, so they will not work from a fresh copy.

### TradingView sign-in

```powershell
.\trade.cmd tv login
```

This opens TradingView's own sign-in page. It uses TradingView's official MCP server, which needs a paid plan and has a daily request limit.

- Only read-only features are allowed. The script refuses anything that changes alerts or watchlists, or places paper orders.
- The sign-in token is encrypted for your Windows account and stored outside this folder.
- `.\trade.cmd tv logout` cancels the access and deletes the token.

## Good to know

- **Do not trust market numbers from normal chat.** Small local models make them up. Use the trading commands, which use real price data.
- Free prices can be delayed or wrong. Check your broker.
- Ratings and levels describe past prices. They do not predict the next move.

This project is for education and planning. It is not financial advice.
