import os
import requests
import yfinance as yf
import pandas as pd

RESEND_API_KEY = os.environ["RESEND_API_KEY"].strip()
RECEIVER_EMAIL = os.environ["RECEIVER_EMAIL"].strip()

with open("portfolio.txt", "r") as f:
    tickers = [line.strip().upper() for line in f if line.strip()]

def calc_rsi(series, length=14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)
    avg_gain = gain.ewm(alpha=1/length, min_periods=length, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/length, min_periods=length, adjust=False).mean()
    return 100 - (100 / (1 + (avg_gain / avg_loss)))

def detect_candle(df):
    curr, prev = df.iloc[-1], df.iloc[-2]
    o, h, l, c = curr["Open"], curr["High"], curr["Low"], curr["Close"]
    po, pc = prev["Open"], prev["Close"]
    body, total_range = abs(c - o), h - l
    if total_range == 0:
        return "Doji"
    upper_wick, lower_wick = h - max(o, c), min(o, c) - l
    if pc < po and c > o and c >= po and o <= pc:
        return "Bullish Engulfing"
    if pc > po and c < o and c <= po and o >= pc:
        return "Bearish Engulfing"
    if lower_wick >= 2 * body and upper_wick <= 0.3 * body:
        return "Hammer"
    if upper_wick >= 2 * body and lower_wick <= 0.3 * body:
        return "Shooting Star"
    if body <= 0.1 * total_range:
        return "Doji"
    return "Bullish Candle" if c > o else "Bearish Candle"

NEG_WORDS = [
    "loss", "fall", "falls", "drop", "drops", "plunge", "crash", "slump", "decline",
    "fraud", "sebi", "penalty", "fine", "probe", "investigation", "lawsuit", "sue",
    "downgrade", "cut", "cuts", "miss", "misses", "weak", "debt", "default", "warning",
    "resign", "resigns", "layoff", "scam", "crisis", "bearish", "sell"
]

overbought, oversold, long_term, neg_news = [], [], [], []

for sym in tickers:
    df = yf.download(sym, period="1y", interval="1d", auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    if df.empty or len(df) < 15:
        continue

    df["RSI"] = calc_rsi(df["Close"])
    df["SMA200"] = df["Close"].rolling(200).mean()

    close = df["Close"].iloc[-1]
    rsi = df["RSI"].iloc[-1]
    candle = detect_candle(df)
    ret_1y = ((close - df["Close"].iloc[0]) / df["Close"].iloc[0]) * 100
    sma200 = df["SMA200"].iloc[-1]

    if rsi > 60:
        overbought.append(f"• {sym}: Close ₹{close:,.2f} | RSI {rsi:.1f} | {candle}")
    elif rsi < 40:
        oversold.append(f"• {sym}: Close ₹{close:,.2f} | RSI {rsi:.1f} | {candle}")

    if pd.notna(sma200) and close > sma200 and ret_1y > 10:
        long_term.append((ret_1y, f"• {sym}: +{ret_1y:.1f}% (1Y) | Above 200-DMA (₹{close:,.2f})"))

    for item in (yf.Ticker(sym).news or [])[:6]:
        content = item.get("content", item)
        title = content.get("title", "")
        if any(f" {w} " in f" {title.lower()} " for w in NEG_WORDS):
            neg_news.append(f"• [{sym}] {title}")

long_term.sort(reverse=True)

report_text = "\n".join([
    "📈 DAILY PORTFOLIO RSI, CANDLE & 1-YEAR REPORT\n",
    "🟢 OVERBOUGHT / STRONG MOMENTUM (RSI > 60):",
    *(overbought or ["• None today"]),
    "\n🔴 OVERSOLD / WEAK MOMENTUM (RSI < 40):",
    *(oversold or ["• None today"]),
    "\n🏆 1-YEAR LONG-TERM OUTPERFORMERS (>200 DMA & >10% 1Y Return):",
    *([x[1] for x in long_term] or ["• None meeting criteria today"]),
    "\n🚨 NEGATIVE NEWS ALERTS:",
    *(neg_news or ["• No negative headlines detected today"])
])

# Send directly via Resend API (No sender Gmail required)
api_url = "https://" + "https://resend.com" + "/emails"

response = requests.post(
    api_url,
    headers={
        "Authorization": f"Bearer {RESEND_API_KEY}",
        "Content-Type": "application/json"
    },
    json={
        "from": "Stock Tracker <onboarding@resend.dev>",
        "to": [RECEIVER_EMAIL],
        "subject": "📊 Daily Stock Alert: RSI 60/40, Candle Patterns & News",
        "text": report_text
    }
)

print("Resend Status:", response.status_code, response.text, flush=True)
