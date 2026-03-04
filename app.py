# app.py
import streamlit as st
import ccxt
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

st.set_page_config(
    page_title="MEXC Penny Stock Pro",
    page_icon="💎",
    layout="wide",
    initial_sidebar_state="expanded"
)

# -------------------- CUSTOM CSS for stunning look --------------------
st.markdown("""
<style>
    /* Main header gradient */
    .main-header {
        background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-size: 3rem;
        font-weight: 800;
        margin-bottom: 0;
    }
    .sub-header {
        color: #a0aec0;
        font-size: 1.1rem;
        margin-top: 0;
    }
    /* Signal cards */
    .signal-card-long {
        background: linear-gradient(135deg, #14532d 0%, #22c55e 100%);
        border-radius: 15px;
        padding: 1.5rem;
        color: white;
        box-shadow: 0 10px 15px -3px rgba(0,0,0,0.3);
    }
    .signal-card-short {
        background: linear-gradient(135deg, #7f1d1d 0%, #ef4444 100%);
        border-radius: 15px;
        padding: 1.5rem;
        color: white;
        box-shadow: 0 10px 15px -3px rgba(0,0,0,0.3);
    }
    .grade-AAA { color: #fbbf24; font-weight: bold; font-size: 1.2rem; }
    .grade-AA { color: #a78bfa; font-weight: bold; }
    .grade-A { color: #60a5fa; font-weight: bold; }
    .metric-box {
        background: #1e1e2e;
        border-radius: 10px;
        padding: 0.8rem;
        text-align: center;
        border-left: 4px solid #667eea;
    }
    /* Progress bar custom */
    .stProgress > div > div > div > div {
        background-color: #667eea;
    }
</style>
""", unsafe_allow_html=True)

st.markdown('<h1 class="main-header">💎 MEXC Penny Stock Pro</h1>', unsafe_allow_html=True)
st.markdown('<p class="sub-header">AI‑powered scanner for low‑cap gems • Accumulation • Breakout • Cyclic pumps</p>', unsafe_allow_html=True)

# -------------------- SIDEBAR CONTROLS --------------------
with st.sidebar:
    st.image("https://img.icons8.com/fluency/96/diamond.png", width=80)
    st.markdown("## 🔧 Scanner Settings")
    
    # Timeframe selection
    tf_options = {
        "1h": "1h", "4h": "4h", "1d": "1d"
    }
    tf_display = st.selectbox("⏱️ Primary Timeframe", list(tf_options.keys()), index=2)
    primary_tf = tf_options[tf_display]
    
    # Market cap filter (via volume proxy)
    st.markdown("### 💰 Penny Stock Filter")
    use_volume_filter = st.checkbox("Enable volume filter (low‑cap proxy)", value=True)
    col1, col2 = st.columns(2)
    with col1:
        min_vol = st.number_input("Min 24h Vol (USDT)", min_value=0, value=50_000, step=10_000)
    with col2:
        max_vol = st.number_input("Max 24h Vol (USDT)", min_value=0, value=2_000_000, step=50_000)
    
    # Scan settings
    st.markdown("### 🚀 Scan Performance")
    batch_size = st.slider("Batch size", 20, 150, 50, 10)
    concurrency = st.slider("Threads", 1, 10, 5)
    
    # Pair source
    st.markdown("### 📋 Pair Source")
    source = st.radio(
        "Load pairs from",
        ["Auto (MEXC live)", "Default penny list (200+)", "Manual input"],
        index=0
    )
    
    if source == "Manual input":
        manual_pairs = st.text_area("Enter pairs (one per line, e.g. BTC/USDT)")
        if st.button("Load manual pairs"):
            if manual_pairs.strip():
                pairs = [p.strip() for p in manual_pairs.split('\n') if p.strip()]
                st.session_state.all_pairs = pairs
                st.session_state.scanned_results = []
                st.session_state.batch_index = 0
                st.rerun()
    
    st.markdown("---")
    if st.button("🔄 Reset Session"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

# -------------------- DEFAULT PENNY LIST (200+ LOW-CAP PAIRS) --------------------
DEFAULT_PENNY_PAIRS = [
    "1INCH/USDT", "AAVE/USDT", "ADA/USDT", "ALGO/USDT", "ALICE/USDT", "ANKR/USDT",
    "ANT/USDT", "APE/USDT", "API3/USDT", "APT/USDT", "AR/USDT", "ARPA/USDT",
    "ASTR/USDT", "ATA/USDT", "ATOM/USDT", "AUDIO/USDT", "AVAX/USDT", "AXS/USDT",
    "BAL/USDT", "BAND/USDT", "BAT/USDT", "BCH/USDT", "BEL/USDT", "BICO/USDT",
    "BLZ/USDT", "BNB/USDT", "BNT/USDT", "BTC/USDT", "BTTC/USDT", "CELO/USDT",
    "CELR/USDT", "CFX/USDT", "CHR/USDT", "CHZ/USDT", "CKB/USDT", "COMP/USDT",
    "COTI/USDT", "CRV/USDT", "CTK/USDT", "CTSI/USDT", "CVC/USDT", "CVX/USDT",
    "DAR/USDT", "DASH/USDT", "DENT/USDT", "DGB/USDT", "DODO/USDT", "DOGE/USDT",
    "DOT/USDT", "DYDX/USDT", "EGLD/USDT", "ENJ/USDT", "ENS/USDT", "EOS/USDT",
    "ETC/USDT", "ETH/USDT", "FIL/USDT", "FITFI/USDT", "FLM/USDT", "FLOW/USDT",
    "FTM/USDT", "FXS/USDT", "GALA/USDT", "GAL/USDT", "GAS/USDT", "GLMR/USDT",
    "GMT/USDT", "GMX/USDT", "GRT/USDT", "GST/USDT", "HBAR/USDT", "HFT/USDT",
    "HNT/USDT", "HOT/USDT", "ICP/USDT", "ICX/USDT", "IDEX/USDT", "ILV/USDT",
    "IMX/USDT", "INJ/USDT", "IOST/USDT", "IOTA/USDT", "IOTX/USDT", "JASMY/USDT",
    "KAVA/USDT", "KLAY/USDT", "KNC/USDT", "KSM/USDT", "LDO/USDT", "LINK/USDT",
    "LIT/USDT", "LOKA/USDT", "LOOM/USDT", "LPT/USDT", "LRC/USDT", "LSK/USDT",
    "LTC/USDT", "LTO/USDT", "LUNA/USDT", "LUNC/USDT", "MAGIC/USDT", "MANA/USDT",
    "MASK/USDT", "MATIC/USDT", "MINA/USDT", "MKR/USDT", "MLN/USDT", "MOVR/USDT",
    "MTL/USDT", "NEAR/USDT", "NEO/USDT", "NKN/USDT", "OCEAN/USDT", "OGN/USDT",
    "OMG/USDT", "ONE/USDT", "ONT/USDT", "OP/USDT", "ORBS/USDT", "ORDI/USDT",
    "OXT/USDT", "PAXG/USDT", "PEOPLE/USDT", "PEPE/USDT", "PERP/USDT", "PHB/USDT",
    "QTUM/USDT", "RARE/USDT", "REN/USDT", "REQ/USDT", "RLC/USDT", "RNDR/USDT",
    "ROSE/USDT", "RSR/USDT", "RUNE/USDT", "RVN/USDT", "SAND/USDT", "SATS/USDT",
    "SC/USDT", "SCRT/USDT", "SFP/USDT", "SHIB/USDT", "SKL/USDT", "SLP/USDT",
    "SNX/USDT", "SOL/USDT", "SPELL/USDT", "STG/USDT", "STORJ/USDT", "STX/USDT",
    "SUI/USDT", "SUSHI/USDT", "SXP/USDT", "SYN/USDT", "THETA/USDT", "TIA/USDT",
    "TLM/USDT", "TOMO/USDT", "TRB/USDT", "TRX/USDT", "TWT/USDT", "UMA/USDT",
    "UNI/USDT", "VET/USDT", "WAVES/USDT", "WAXP/USDT", "WLD/USDT", "WOO/USDT",
    "XEM/USDT", "XLM/USDT", "XMR/USDT", "XRP/USDT", "XTZ/USDT", "YFI/USDT",
    "YGG/USDT", "ZEC/USDT", "ZEN/USDT", "ZIL/USDT", "ZRX/USDT"
]

# -------------------- SESSION STATE --------------------
if 'all_pairs' not in st.session_state:
    st.session_state.all_pairs = []
if 'scanned_results' not in st.session_state:
    st.session_state.scanned_results = []
if 'batch_index' not in st.session_state:
    st.session_state.batch_index = 0

# -------------------- LOAD PAIRS (ROBUST) --------------------
def load_pairs_from_mexc(use_vol_filter, min_vol, max_vol):
    """Load USDT pairs from MEXC tickers, optionally filter by 24h volume."""
    try:
        exchange = ccxt.mexc({'enableRateLimit': True, 'timeout': 30000})
        tickers = exchange.fetch_tickers()
        all_usdt = [s for s in tickers.keys() if s.endswith('/USDT')]
        if not use_vol_filter:
            return all_usdt
        filtered = []
        for sym in all_usdt:
            t = tickers.get(sym)
            if t and 'quoteVolume' in t and min_vol <= t['quoteVolume'] <= max_vol:
                filtered.append(sym)
        return filtered if filtered else all_usdt  # fallback if filter empties
    except Exception as e:
        st.warning(f"MEXC ticker fetch failed: {e}")
        return []

if source == "Auto (MEXC live)" and not st.session_state.all_pairs:
    with st.spinner("📡 Fetching pairs from MEXC..."):
        loaded = load_pairs_from_mexc(use_volume_filter, min_vol, max_vol)
        if loaded:
            st.session_state.all_pairs = loaded[:500]
            st.success(f"✅ Loaded {len(loaded)} pairs from MEXC")
        else:
            st.warning("Auto load failed. Using default penny list.")
            st.session_state.all_pairs = DEFAULT_PENNY_PAIRS

elif source == "Default penny list (200+)" and not st.session_state.all_pairs:
    st.session_state.all_pairs = DEFAULT_PENNY_PAIRS
    st.info(f"📋 Using default list of {len(DEFAULT_PENNY_PAIRS)} low‑cap pairs")

if not st.session_state.all_pairs:
    st.error("No pairs loaded. Please select a source and try again.")
    st.stop()

# -------------------- INDICATORS & SCORING --------------------
@st.cache_data(ttl=600)
def fetch_ohlcv(symbol, tf, limit=300):
    try:
        ex = ccxt.mexc({'enableRateLimit': True, 'timeout': 30000})
        ohlcv = ex.fetch_ohlcv(symbol, tf, limit=limit)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        return df
    except:
        return None

def analyze_penny_stock(pair):
    """Advanced analysis for penny stocks: accumulation, breakout, cyclical patterns."""
    # Fetch primary timeframe data
    df = fetch_ohlcv(pair, primary_tf, 300)
    if df is None or len(df) < 150:
        return None
    
    # Also fetch hourly for early signals (if primary is daily, use 4h; if 4h, use 1h)
    if primary_tf == '1d':
        fast_tf = '4h'
    elif primary_tf == '4h':
        fast_tf = '1h'
    else:
        fast_tf = '15m'
    df_fast = fetch_ohlcv(pair, fast_tf, 168)  # 7 days of fast data
    
    close = df['close']
    high = df['high']
    low = df['low']
    volume = df['volume']
    
    # ---------- Accumulation / Bottom Detection ----------
    # 52-period low (approx 1 year if daily, adjust)
    period_low = 52 if primary_tf == '1d' else 200
    year_low = low.rolling(period_low).min()
    proximity_to_low = (close - year_low) / year_low * 100
    near_low = proximity_to_low.iloc[-1] < 15  # within 15% of 52-period low
    
    # RSI (14)
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    rsi_val = rsi.iloc[-1] if not pd.isna(rsi.iloc[-1]) else 50
    oversold = rsi_val < 35
    
    # Volume drying up (accumulation phase)
    vol_ma20 = volume.rolling(20).mean()
    vol_ratio = volume / vol_ma20
    avg_vol_ratio = vol_ratio.rolling(30).mean().iloc[-1]  # avg volume relative to 20d ma
    volume_dry = avg_vol_ratio < 0.8  # volume below average
    
    # Consolidation (tight range)
    range_20 = (high.rolling(20).max() - low.rolling(20).min()) / close.rolling(20).mean()
    range_100 = (high.rolling(100).max() - low.rolling(100).min()) / close.rolling(100).mean()
    consolidation = (range_20.iloc[-1] / range_100.iloc[-1]) < 0.4
    
    # ---------- Breakout / Momentum ----------
    # 20-period high breakout
    recent_high = high.rolling(20).max()
    above_high = close.iloc[-1] > recent_high.iloc[-2]
    
    # Volume surge
    vol_surge = volume.iloc[-1] / vol_ma20.iloc[-1] if vol_ma20.iloc[-1] > 0 else 1
    
    # ADX for trend strength
    high_low = high - low
    plus_dm = high.diff()
    minus_dm = low.diff()
    plus_dm[plus_dm < 0] = 0
    minus_dm[minus_dm > 0] = 0
    tr = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1/14).mean() / atr)
    minus_di = 100 * (minus_dm.abs().ewm(alpha=1/14).mean() / atr)
    dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
    adx = dx.rolling(14).mean().iloc[-1]
    strong_trend = adx > 25
    
    # ---------- Early Pump Detection (fast timeframe) ----------
    early_pump = False
    if df_fast is not None and len(df_fast) > 24:
        fast_vol = df_fast['volume']
        fast_close = df_fast['close']
        fast_vol_ma4 = fast_vol.rolling(4).mean()
        fast_vol_surge = fast_vol.iloc[-1] / fast_vol_ma4.iloc[-1] if fast_vol_ma4.iloc[-1] > 0 else 1
        price_change_24h = (fast_close.iloc[-1] - fast_close.iloc[-24]) / fast_close.iloc[-24] if len(fast_close) >= 24 else 0
        early_pump = (fast_vol_surge > 2) and (abs(price_change_24h) < 0.05)  # volume spike without big move
    
    # ---------- Cyclical Pattern (rolling window) ----------
    # Check if price is near a recurring low (simple: compare current low to recent lows)
    last_50_lows = low.iloc[-50:].values
    current_low = low.iloc[-1]
    # How many times in last 50 did price dip within 5% of current low?
    near_current = (abs(last_50_lows - current_low) / current_low) < 0.05
    cycle_support = near_current.sum() > 3  # at least 3 touches near this level
    
    # ---------- Composite Score ----------
    score = 0
    reasons = []
    
    # Accumulation factors
    if near_low:
        score += 25
        reasons.append("Near 52‑period low")
    if oversold:
        score += 20
        reasons.append("Oversold (RSI < 35)")
    if volume_dry:
        score += 15
        reasons.append("Volume drying up (accumulation)")
    if consolidation:
        score += 15
        reasons.append("Tight consolidation")
    
    # Breakout factors
    if above_high:
        score += 30
        reasons.append("Breaking above 20‑period high")
    if vol_surge > 1.8:
        score += 25
        reasons.append(f"Volume surge {vol_surge:.1f}x")
    if strong_trend and adx > 30:
        score += 20
        reasons.append(f"Strong trend (ADX {adx:.0f})")
    
    # Early pump bonus
    if early_pump:
        score += 30
        reasons.append("Early pump detected (hourly)")
    
    # Cyclical support
    if cycle_support:
        score += 15
        reasons.append("Cyclic support level")
    
    # Determine direction (long only for penny stocks)
    direction = "LONG" if score >= 60 else None
    if direction is None:
        return None
    
    # Grade based on score
    if score >= 120:
        grade = "AAA"
    elif score >= 100:
        grade = "AA"
    elif score >= 80:
        grade = "A"
    elif score >= 60:
        grade = "B"
    else:
        return None
    
    # Entry / SL / TP (dynamic based on ATR)
    entry = close.iloc[-1]
    atr_val = atr.iloc[-1] if not pd.isna(atr.iloc[-1]) else entry * 0.03
    sl = entry - atr_val * 1.5
    tp1 = entry + atr_val * 3
    tp2 = entry + atr_val * 5
    tp3 = entry + atr_val * 8
    
    return {
        'Pair': pair,
        'Grade': grade,
        'Score': score,
        'Direction': direction,
        'Price': entry,
        'RSI': round(rsi_val, 1),
        'Proximity to Low %': round(proximity_to_low.iloc[-1], 1),
        'Volume Surge': round(vol_surge, 2),
        'ADX': round(adx, 1) if not pd.isna(adx) else 0,
        'Early Pump': early_pump,
        'Consolidation': consolidation,
        'Reasons': ", ".join(reasons[:3]),  # show top 3 reasons
        'Entry': entry,
        'Stop Loss': sl,
        'TP1': tp1,
        'TP2': tp2,
        'TP3': tp3,
        'Risk/Reward (1->3)': round((tp1 - entry) / (entry - sl), 2) if direction == 'LONG' else 0
    }

def scan_batch(pairs, workers):
    results = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        future_map = {ex.submit(analyze_penny_stock, p): p for p in pairs}
        for f in as_completed(future_map):
            try:
                res = f.result(timeout=25)
                if res:
                    results.append(res)
            except:
                pass
    return results

# -------------------- MAIN UI --------------------
total = len(st.session_state.all_pairs)
scanned = len(st.session_state.scanned_results)
progress = scanned / total if total else 0

# Metrics row
col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric("📊 Total Pairs", total)
with col2:
    st.metric("✅ Scanned", scanned)
with col3:
    st.metric("💎 Gems Found", len(st.session_state.scanned_results))
with col4:
    st.metric("⚡ Batch", st.session_state.batch_index + 1)

st.progress(progress)

# Scan buttons
col_btn1, col_btn2 = st.columns(2)
with col_btn1:
    if st.button("🔍 Scan Next Batch", use_container_width=True, disabled=(scanned >= total)):
        start = scanned
        end = min(start + batch_size, total)
        batch = st.session_state.all_pairs[start:end]
        with st.status(f"Scanning batch {st.session_state.batch_index+1}...", expanded=True) as status:
            new = scan_batch(batch, concurrency)
            st.session_state.scanned_results.extend(new)
            st.session_state.batch_index += 1
            status.update(label=f"Batch complete! Found {len(new)} gems", state="complete")
        st.rerun()

with col_btn2:
    if st.button("⚡ Full Scan (All Pairs)", use_container_width=True, disabled=(scanned >= total)):
        st.session_state.scanned_results = []
        st.session_state.batch_index = 0
        total_batches = (total + batch_size - 1) // batch_size
        progress_bar = st.progress(0)
        status_text = st.empty()
        for batch_idx in range(total_batches):
            start = batch_idx * batch_size
            end = min(start + batch_size, total)
            batch = st.session_state.all_pairs[start:end]
            status_text.text(f"Scanning batch {batch_idx+1}/{total_batches}...")
            new = scan_batch(batch, concurrency)
            st.session_state.scanned_results.extend(new)
            progress_bar.progress((batch_idx + 1) / total_batches)
        st.success(f"Full scan complete! Found {len(st.session_state.scanned_results)} potential gems.")
        st.rerun()

# Display results
if st.session_state.scanned_results:
    df = pd.DataFrame(st.session_state.scanned_results)
    
    # Sort by score descending
    df = df.sort_values('Score', ascending=False)
    
    st.markdown("---")
    st.subheader("💎 Top Penny Stock Gems")
    
    # Display as cards for top 5
    top5 = df.head(5)
    cols = st.columns(5)
    for i, (_, row) in enumerate(top5.iterrows()):
        with cols[i]:
            if row['Direction'] == 'LONG':
                st.markdown(f"""
                <div class="signal-card-long">
                    <h3>{row['Pair'].replace('/USDT','')}</h3>
                    <h2 style="font-size:2rem;">{row['Grade']}</h2>
                    <p>Score: {row['Score']}</p>
                    <p>RSI: {row['RSI']}</p>
                    <p>Vol: {row['Volume Surge']}x</p>
                    <p>{row['Reasons']}</p>
                    <hr>
                    <p>Entry: ${row['Entry']:.6f}</p>
                    <p>SL: ${row['Stop Loss']:.6f}</p>
                    <p>TP1: ${row['TP1']:.6f}</p>
                </div>
                """, unsafe_allow_html=True)
    
    # Full table
    with st.expander("📋 All Gems", expanded=True):
        st.dataframe(
            df[['Pair', 'Grade', 'Score', 'Price', 'RSI', 'Proximity to Low %', 
                'Volume Surge', 'ADX', 'Early Pump', 'Reasons', 'Entry', 'Stop Loss', 'TP1', 'TP2', 'TP3']],
            use_container_width=True,
            hide_index=True,
            column_config={
                "Score": st.column_config.ProgressColumn("Score", format="%d", min_value=0, max_value=150),
                "Price": st.column_config.NumberColumn("Price", format="$%.8f"),
                "Entry": st.column_config.NumberColumn("Entry", format="$%.8f"),
                "Stop Loss": st.column_config.NumberColumn("SL", format="$%.8f"),
                "TP1": st.column_config.NumberColumn("TP1", format="$%.8f"),
                "TP2": st.column_config.NumberColumn("TP2", format="$%.8f"),
                "TP3": st.column_config.NumberColumn("TP3", format="$%.8f"),
                "Proximity to Low %": st.column_config.NumberColumn("Near Low %", format="%.1f%%"),
                "Volume Surge": st.column_config.NumberColumn("Vol Surge", format="%.2fx"),
                "Early Pump": st.column_config.CheckboxColumn("Early Pump"),
            }
        )
    
    # Download CSV
    csv = df.to_csv(index=False)
    st.download_button("📥 Download All Gems", csv, "penny_gems.csv", mime="text/csv")
    
    # Detailed chart for selected pair
    st.markdown("---")
    st.subheader("📈 Detailed Analysis")
    selected = st.selectbox("Choose a gem for deep dive", df['Pair'].unique())
    if selected:
        row = df[df['Pair'] == selected].iloc[0]
        df_detail = fetch_ohlcv(selected, primary_tf, 200)
        if df_detail is not None:
            fig = make_subplots(rows=2, cols=1, shared_xaxes=True, 
                                vertical_spacing=0.05, row_heights=[0.7, 0.3])
            # Candlestick
            fig.add_trace(go.Candlestick(
                x=df_detail['timestamp'][-100:],
                open=df_detail['open'][-100:],
                high=df_detail['high'][-100:],
                low=df_detail['low'][-100:],
                close=df_detail['close'][-100:],
                name="Price"
            ), row=1, col=1)
            # Volume
            colors = ['red' if c < o else 'green' for c, o in zip(df_detail['close'][-100:], df_detail['open'][-100:])]
            fig.add_trace(go.Bar(
                x=df_detail['timestamp'][-100:],
                y=df_detail['volume'][-100:],
                name="Volume",
                marker_color=colors
            ), row=2, col=1)
            # Add EMAs
            ema9 = df_detail['close'].ewm(span=9).mean()[-100:]
            ema20 = df_detail['close'].ewm(span=20).mean()[-100:]
            fig.add_trace(go.Scatter(x=df_detail['timestamp'][-100:], y=ema9, name="EMA9", line=dict(color="cyan")), row=1, col=1)
            fig.add_trace(go.Scatter(x=df_detail['timestamp'][-100:], y=ema20, name="EMA20", line=dict(color="orange")), row=1, col=1)
            
            fig.update_layout(
                title=f"{selected} – {tf_display}",
                xaxis_rangeslider_visible=False,
                height=600,
                template="plotly_dark",
                showlegend=False
            )
            st.plotly_chart(fig, use_container_width=True)
            
            # Signal details
            st.markdown(f"""
            ### Signal Summary
            - **Grade:** <span style="color:#fbbf24;font-size:1.5rem;">{row['Grade']}</span>
            - **Score:** {row['Score']}/150
            - **Direction:** {row['Direction']}
            - **RSI:** {row['RSI']}
            - **Proximity to 52‑period low:** {row['Proximity to Low %']}%
            - **Volume Surge:** {row['Volume Surge']}x
            - **ADX:** {row['ADX']}
            - **Early Pump Detected:** {'✅' if row['Early Pump'] else '❌'}
            - **Consolidation:** {'✅' if row['Consolidation'] else '❌'}
            - **Key Reasons:** {row['Reasons']}
            
            ### Trade Levels
            - **Entry:** ${row['Entry']:.8f}
            - **Stop Loss:** ${row['Stop Loss']:.8f}
            - **Take Profit 1 (3x ATR):** ${row['TP1']:.8f}
            - **Take Profit 2 (5x ATR):** ${row['TP2']:.8f}
            - **Take Profit 3 (8x ATR):** ${row['TP3']:.8f}
            - **Risk/Reward (to TP1):** 1:{row['Risk/Reward (1->3)']}
            """, unsafe_allow_html=True)
else:
    st.info("👆 Click 'Scan Next Batch' or 'Full Scan' to discover penny stock gems")

# Footer
st.markdown("---")
st.caption(f"🕒 Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | ⚠️ High risk – never risk more than 1% per trade")
