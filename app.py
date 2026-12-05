import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="Portfolio AI & Technical Tracker", page_icon="📈", layout="centered")

auto_refresh = st.toggle("🔄 Auto-Update Live Prices (Every 60s)", value=True)
if auto_refresh:
    st_autorefresh(interval=60 * 1000, key="full_portfolio_refresh")

st.title("📈 Daily Portfolio & 1-Year Analyzer")

def load_default_stocks():
    try:
        with open("portfolio.txt", "r") as f:
            return [line.strip().upper() for line in f if line.strip()]
    except FileNotFoundError:
        return ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS"]

url_stocks = st.query_params.get("stocks", "")
if "portfolio" not in st.session_state:
    if url_stocks:
        st.session_state.portfolio = [s.strip().upper() for s in url_stocks.split(",") if s.strip()]
    else:
        st.session_state.portfolio = load_default_stocks()

def sync_url():
    st.query_params["stocks"] = ",".join(st.session_state.portfolio)

with st.expander("➕ / 🗑️ Add or Delete Portfolio Stocks", expanded=False):
    col_add1, col_add2 = st.columns([3, 1])
    new_ticker = col_add1.text_input("Add Ticker (e.g., ITC.NS, BHARTIARTL.NS, AAPL)", placeholder="Enter symbol...").strip().upper()
    if col_add2.button("Add", use_container_width=True):
        if new_ticker and new_ticker not in st.session_state.portfolio:
            st.session_state.portfolio.append(new_ticker)
            sync_url()
            st.rerun()

    if st.session_state.portfolio:
        col_del1, col_del2 = st.columns([3, 1])
        del_ticker = col_del1.selectbox("Select Stock to Remove", st.session_state.portfolio)
        if col_del2.button("Delete", type="primary", use_container_width=True):
            st.session_state.portfolio.remove(del_ticker)
            sync_url()
            st.rerun()

if not st.session_state.portfolio:
    st.warning("Your portfolio is empty. Open 'Add or Delete Portfolio Stocks' above to add tickers.")
    st.stop()

rsi_len = st.sidebar.number_input("RSI Period (Days)", min_value=2, max_value=50, value=14)

def calc_rsi(series, length):
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)
    avg_gain = gain.ewm(alpha=1/length, min_periods=length, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/length, min_periods=length, adjust=False).mean()
    return 100 - (100 / (1 + (avg_gain / avg_loss)))

def detect_candle_pattern(df):
    if len(df) < 2:
        return "None"
    curr, prev = df.iloc[-1], df.iloc[-2]
    o, h, l, c = curr["Open"], curr["High"], curr["Low"], curr["Close"]
    po, pc = prev["Open"], prev["Close"]
    body = abs(c - o)
    total_range = h - l
    if total_range == 0:
        return "Doji (Flat)"
    upper_wick = h - max(o, c)
    lower_wick = min(o, c) - l

    if pc < po and c > o and c >= po and o <= pc:
        return "🟢 Bullish Engulfing"
    if pc > po and c < o and c <= po and o >= pc:
        return "🔴 Bearish Engulfing"
    if lower_wick >= 2 * body and upper_wick <= 0.3 * body:
        return "🟢 Hammer"
    if upper_wick >= 2 * body and lower_wick <= 0.3 * body:
        return "🔴 Shooting Star"
    if body <= 0.1 * total_range:
        return "🟡 Doji (Indecision)"
    return "🟢 Bullish Candle" if c > o else "🔴 Bearish Candle"

NEGATIVE_KEYWORDS = [
    "loss", "fall", "falls", "drop", "drops", "plunge", "crash", "slump", "decline",
    "fraud", "sebi", "penalty", "fine", "probe", "investigation", "lawsuit", "sue",
    "downgrade", "cut", "cuts", "miss", "misses", "weak", "debt", "default", "warning",
    "resign", "resigns", "layoff", "scam", "crisis", "bearish", "sell"
]

def check_negative_news(symbol):
    alerts = []
    try:
        news_items = yf.Ticker(symbol).news or []
        for item in news_items[:8]:
            content = item.get("content", item)
            title = content.get("title", "")
            link = content.get("canonicalUrl", {}).get("url", "") or item.get("link", "")
            title_lower = title.lower()
            matched = [kw for kw in NEGATIVE_KEYWORDS if f" {kw} " in f" {title_lower} " or title_lower.startswith(kw)]
            if matched and title:
                alerts.append({"Stock": symbol, "Headline": title, "Trigger": ", ".join(set(matched)), "Link": link})
    except Exception:
        pass
    return alerts

rows = []
all_neg_news = []
history_cache = {}

for sym in st.session_state.portfolio:
    df = yf.download(sym, period="1y", interval="1d", auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    if df.empty or len(df) < rsi_len:
        continue

    df["RSI"] = calc_rsi(df["Close"], rsi_len)
    df["SMA200"] = df["Close"].rolling(window=200).mean()
    history_cache[sym] = df

    last_close = df["Close"].iloc[-1]
    prev_close = df["Close"].iloc[-2]
    first_close_1y = df["Close"].iloc[0]

    pct_1d = ((last_close - prev_close) / prev_close) * 100
    pct_1y = ((last_close - first_close_1y) / first_close_1y) * 100
    last_rsi = df["RSI"].iloc[-1]
    candle_sig = detect_candle_pattern(df)

    sma200 = df["SMA200"].iloc[-1]
    if pd.notna(sma200):
        lt_trend = "🚀 Strong (>200 DMA)" if last_close > sma200 and pct_1y > 10 else (
            "📈 Above 200 DMA" if last_close > sma200 else "⚠️ Below 200 DMA"
        )
    else:
        lt_trend = "📈 Positive 1Y" if pct_1y > 0 else "⚠️ Negative 1Y"

    if last_rsi > 60:
        rsi_zone = "🟢 Overbought (>60)"
    elif last_rsi < 40:
        rsi_zone = "🔴 Oversold (<40)"
    else:
        rsi_zone = "⚪ 40 - 60 (Neutral)"

    rows.append({
        "Stock": sym,
        "Price": round(last_close, 2),
        "1D %": f"{pct_1d:+.2f}%",
        "Daily RSI": round(last_rsi, 2),
        "RSI Zone": rsi_zone,
        "Candle Pattern": candle_sig,
        "1Y Return": round(pct_1y, 2),
        "1Y Long-Term Health": lt_trend
    })
    all_neg_news.extend(check_negative_news(sym))

# --- SECTION 1: NEGATIVE NEWS ---
st.subheader("🚨 Negative News Radar")
if all_neg_news:
    for n in all_neg_news:
        st.error(f"**{n['Stock']}**: {n['Headline']} *(Flagged: {n['Trigger']})*")
        if n["Link"]:
            st.caption(f"[Read article]({n['Link']})")
else:
    st.success("✅ No negative headlines detected across your portfolio today.")

# --- SECTION 2: RSI + CANDLE PATTERNS + 1-YEAR HORIZON ---
if rows:
    res_df = pd.DataFrame(rows).sort_values(by="Daily RSI", ascending=False).reset_index(drop=True)
    st.subheader("🔍 Daily RSI, Candle Patterns & 1-Year Horizon")
    tab_all, tab_above60, tab_below40, tab_longterm = st.tabs([
        f"All ({len(res_df)})",
        f"🟢 Overbought >60 ({len(res_df[res_df['Daily RSI'] > 60])})",
        f"🔴 Oversold <40 ({len(res_df[res_df['Daily RSI'] < 40])})",
        "🏆 1-Year Leaders"
    ])

    with tab_all:
        st.dataframe(res_df[["Stock", "Price", "1D %", "Daily RSI", "RSI Zone", "Candle Pattern"]], use_container_width=True, hide_index=True)
    with tab_above60:
        sub = res_df[res_df["Daily RSI"] > 60][["Stock", "Price", "Daily RSI", "Candle Pattern"]]
        st.dataframe(sub, use_container_width=True, hide_index=True) if not sub.empty else st.info("No stocks above RSI 60.")
    with tab_below40:
        sub = res_df[res_df["Daily RSI"] < 40][["Stock", "Price", "Daily RSI", "Candle Pattern"]]
        st.dataframe(sub, use_container_width=True, hide_index=True) if not sub.empty else st.info("No stocks below RSI 40.")
    with tab_longterm:
        lt_df = res_df.sort_values(by="1Y Return", ascending=False)[["Stock", "Price", "1Y Return", "1Y Long-Term Health"]]
        lt_df["1Y Return"] = lt_df["1Y Return"].apply(lambda x: f"{x:+.2f}%")
        st.dataframe(lt_df, use_container_width=True, hide_index=True)

# --- SECTION 3: CHART ---
st.subheader("📊 Candlestick, 200-DMA & RSI Chart")
selected_stock = st.selectbox("Select Stock to Inspect:", st.session_state.portfolio)

if selected_stock and selected_stock in history_cache:
    chart_df = history_cache[selected_stock].tail(180)
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.06,
        row_heights=[0.68, 0.32], subplot_titles=(f"{selected_stock} — Daily Candles & 200 DMA", f"Daily RSI ({rsi_len})")
    )
    fig.add_trace(go.Candlestick(
        x=chart_df.index, open=chart_df["Open"], high=chart_df["High"],
        low=chart_df["Low"], close=chart_df["Close"], name="Price"
    ), row=1, col=1)
    if chart_df["SMA200"].notna().any():
        fig.add_trace(go.Scatter(
            x=chart_df.index, y=chart_df["SMA200"], line=dict(color="#ffa726", width=1.8), name="200 DMA"
        ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=chart_df.index, y=chart_df["RSI"], line=dict(color="#bb86fc", width=2.2), name="RSI"
    ), row=2, col=1)

    fig.add_hline(y=60, line_dash="dash", line_color="#00e676", annotation_text="60", row=2, col=1)
    fig.add_hline(y=40, line_dash="dash", line_color="#ff5252", annotation_text="40", row=2, col=1)
    fig.add_hrect(y0=40, y1=60, fillcolor="gray", opacity=0.12, line_width=0, row=2, col=1)

    fig.update_layout(
        height=600, xaxis_rangeslider_visible=False, template="plotly_dark",
        showlegend=True, legend=dict(orientation="h", y=1.05, x=0), margin=dict(l=10, r=10, t=40, b=10)
    )
    fig.update_yaxes(range=[0, 100], row=2, col=1)
    st.plotly_chart(fig, use_container_width=True)
