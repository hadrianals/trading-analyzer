import streamlit as st
import pandas as pd
import numpy as np
import requests
import yfinance as yf
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime

st.set_page_config(page_title="Trading Analyzer 2.0", page_icon="⚡", layout="wide")
st.title("⚡ Trading Analyzer 2.0")
st.caption("Aggressive scanner · Indonesian stocks & crypto · Long and short setups")

DEFAULT_CRYPTO = "BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT, DOGEUSDT, ADAUSDT, LINKUSDT"
DEFAULT_STOCKS = "BBCA.JK, BBRI.JK, BMRI.JK, TLKM.JK, ASII.JK, ANTM.JK, MDKA.JK, GOTO.JK"

with st.sidebar:
    st.header("Pengaturan")
    mode = st.radio("Mode", ["Scanner", "Manual Analyzer"], horizontal=True)
    market = st.radio("Instrumen", ["Crypto", "Saham Indonesia"])
    tf = st.selectbox("Timeframe analisis", ["1m", "5m", "15m"], index=1)
    st.caption("Saham Indonesia memakai interval intraday Yahoo Finance; ketersediaannya dapat berbeda per ticker.")
    if mode == "Manual Analyzer":
        symbol = st.text_input("Kode aset", "BTCUSDT" if market == "Crypto" else "BBCA.JK").upper().replace(" ", "")
    else:
        default = DEFAULT_CRYPTO if market == "Crypto" else DEFAULT_STOCKS
        symbols_text = st.text_area("Daftar aset (pisahkan koma)", default, height=120)
        symbols = [x.strip().upper().replace("/", "") for x in symbols_text.split(",") if x.strip()]
        max_scan = st.slider("Maksimum aset dipindai", 3, 30, min(12, max(3, len(symbols))))
        symbols = symbols[:max_scan]
    bars = st.slider("Jumlah candle", 100, 1000, 400, 50)
    st.markdown("**Profil strategi: AGGRESSIVE**")
    min_score = st.slider("Minimum skor sinyal", 50, 100, 67, 1)
    min_volume = st.slider("Volume minimum vs MA20", 0.5, 3.0, 0.8, 0.1)
    fee_pct = st.number_input("Estimasi total biaya transaksi (%)", 0.0, 5.0,
                              0.20 if market == "Crypto" else 0.30, 0.05)
    refresh = st.button("🔄 Refresh data", type="primary", use_container_width=True)
    if refresh:
        st.cache_data.clear()
    st.divider()
    st.caption("Sinyal adalah hasil aturan teknikal, bukan instruksi transaksi atau jaminan profit.")

@st.cache_data(ttl=30, show_spinner=False)
def get_crypto(pair, interval, limit):
    url = "https://api.binance.com/api/v3/klines"
    response = requests.get(url, params={"symbol": pair, "interval": interval, "limit": min(limit, 1000)}, timeout=12)
    response.raise_for_status()
    raw = response.json()
    if not raw:
        raise ValueError("Pair tidak ditemukan atau tidak memiliki data.")
    cols = ["timestamp","Open","High","Low","Close","Volume","close_time","qv","trades","tb","tq","ignore"]
    d = pd.DataFrame(raw, columns=cols)
    d["time"] = pd.to_datetime(d.timestamp, unit="ms", utc=True).dt.tz_convert("Asia/Jakarta")
    for c in ["Open","High","Low","Close","Volume"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    return d[["time","Open","High","Low","Close","Volume"]].dropna()

@st.cache_data(ttl=60, show_spinner=False)
def get_stock(ticker, interval, limit):
    period = "5d" if interval in ["1m","5m","15m"] else "1mo"
    d = yf.download(ticker, period=period, interval=interval, auto_adjust=True, progress=False, threads=False)
    if d is None or d.empty:
        raise ValueError("Data saham tidak tersedia.")
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    d = d.reset_index()
    tc = "Datetime" if "Datetime" in d.columns else "Date"
    d = d.rename(columns={tc:"time"})
    d["time"] = pd.to_datetime(d["time"])
    if d["time"].dt.tz is None:
        d["time"] = d["time"].dt.tz_localize("UTC").dt.tz_convert("Asia/Jakarta")
    else:
        d["time"] = d["time"].dt.tz_convert("Asia/Jakarta")
    d = d.rename(columns={x:x.title() for x in ["open","high","low","close","volume"]})
    return d[["time","Open","High","Low","Close","Volume"]].dropna().tail(limit)

def calc_rsi(s, n=7):
    delta = s.diff()
    up = delta.clip(lower=0).ewm(alpha=1/n, adjust=False).mean()
    dn = (-delta.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100/(1 + up/dn.replace(0, np.nan))

def indicators(df):
    d = df.copy()
    for n in [9, 21, 50]:
        d[f"EMA{n}"] = d.Close.ewm(span=n, adjust=False).mean()
    d["RSI7"] = calc_rsi(d.Close, 7)
    d["RSI14"] = calc_rsi(d.Close, 14)
    e12, e26 = d.Close.ewm(span=12, adjust=False).mean(), d.Close.ewm(span=26, adjust=False).mean()
    d["MACD"] = e12-e26
    d["MACDsig"] = d.MACD.ewm(span=9, adjust=False).mean()
    pc = d.Close.shift(1)
    tr = pd.concat([(d.High-d.Low), (d.High-pc).abs(), (d.Low-pc).abs()], axis=1).max(axis=1)
    d["ATR"] = tr.ewm(alpha=1/14, adjust=False).mean()
    d["ATRpct"] = d.ATR/d.Close*100
    d["VolMA20"] = d.Volume.rolling(20).mean()
    d["VolRatio"] = d.Volume/d.VolMA20.replace(0, np.nan)
    tp = (d.High+d.Low+d.Close)/3
    grp = d.time.dt.date
    d["VWAP"] = (tp*d.Volume).groupby(grp).cumsum()/d.Volume.groupby(grp).cumsum().replace(0,np.nan)
    up, down = d.High.diff(), -d.Low.diff()
    plus = pd.Series(np.where((up>down)&(up>0),up,0), index=d.index)
    minus = pd.Series(np.where((down>up)&(down>0),down,0), index=d.index)
    pdi = 100*plus.ewm(alpha=1/14,adjust=False).mean()/d.ATR.replace(0,np.nan)
    mdi = 100*minus.ewm(alpha=1/14,adjust=False).mean()/d.ATR.replace(0,np.nan)
    dx = 100*(pdi-mdi).abs()/(pdi+mdi).replace(0,np.nan)
    d["ADX"] = dx.ewm(alpha=1/14,adjust=False).mean()
    # Short-term breakout context
    d["High20"] = d.High.shift(1).rolling(20).max()
    d["Low20"] = d.Low.shift(1).rolling(20).min()
    return d.dropna().reset_index(drop=True)

def evaluate(d, threshold=67, vol_floor=.8):
    r = d.iloc[-1]
    # Aggressive scoring: trend, VWAP, momentum, volume and recent range break.
    long_flags = {
        "EMA9 > EMA21": r.EMA9 > r.EMA21,
        "Close > EMA9": r.Close > r.EMA9,
        "Close > VWAP": r.Close > r.VWAP,
        "RSI momentum": 50 < r.RSI7 < 80,
        "MACD bullish": r.MACD > r.MACDsig,
        "Volume active": r.VolRatio >= vol_floor,
        "Breakout 20": r.Close > r.High20
    }
    short_flags = {
        "EMA9 < EMA21": r.EMA9 < r.EMA21,
        "Close < EMA9": r.Close < r.EMA9,
        "Close < VWAP": r.Close < r.VWAP,
        "RSI momentum": 20 < r.RSI7 < 50,
        "MACD bearish": r.MACD < r.MACDsig,
        "Volume active": r.VolRatio >= vol_floor,
        "Breakdown 20": r.Close < r.Low20
    }
    ls = round(sum(long_flags.values())/len(long_flags)*100)
    ss = round(sum(short_flags.values())/len(short_flags)*100)
    # Avoid forcing entries during very low trend strength; aggressive threshold is still not unconditional.
    trend_ok = r.ADX >= 10
    if ls >= threshold and ls > ss and trend_ok:
        signal = "BUY / LONG"
    elif ss >= threshold and ss > ls and trend_ok:
        signal = "SELL / SHORT"
    else:
        signal = "WAIT"
    regime = "TREND KUAT" if r.ADX >= 25 else ("TREND MULAI TERBENTUK" if r.ADX >= 15 else "SIDEWAYS / LEMAH")
    return {"signal":signal,"long_score":ls,"short_score":ss,"regime":regime,
            "long_flags":long_flags,"short_flags":short_flags}

def levels(d, signal):
    r = d.iloc[-1]
    p, a = float(r.Close), float(r.ATR)
    if signal == "BUY / LONG":
        return p, p-1.0*a, p+1.5*a, p+2.0*a
    if signal == "SELL / SHORT":
        return p, p+1.0*a, p-1.5*a, p-2.0*a
    return p, np.nan, np.nan, np.nan

def analyze_one(sym, mkt, interval, limit, threshold, vol_floor):
    raw = get_crypto(sym, interval, limit) if mkt == "Crypto" else get_stock(sym, interval, limit)
    d = indicators(raw)
    if len(d) < 40:
        raise ValueError("Candle valid tidak cukup.")
    ev = evaluate(d, threshold, vol_floor)
    p, sl, tp1, tp2 = levels(d, ev["signal"])
    r = d.iloc[-1]
    return d, { "symbol":sym, "signal":ev["signal"], "long_score":ev["long_score"],
                "short_score":ev["short_score"], "price":p, "sl":sl, "tp1":tp1, "tp2":tp2,
                "rsi":float(r.RSI7), "adx":float(r.ADX), "volume_ratio":float(r.VolRatio),
                "atr_pct":float(r.ATRpct), "updated":r.time, "regime":ev["regime"] }, ev

if mode == "Scanner":
    st.subheader("🔎 Market Scanner")
    st.write(f"Memindai **{len(symbols)} aset {market.lower()}** pada timeframe **{tf}**. Skor minimum: **{min_score}/100**.")
    if not symbols:
        st.warning("Masukkan setidaknya satu simbol.")
        st.stop()
    results, errors = [], []
    progress = st.progress(0)
    status = st.empty()
    for i, sym in enumerate(symbols):
        status.caption(f"Menganalisis {sym} ({i+1}/{len(symbols)})...")
        try:
            _, row, _ = analyze_one(sym, market, tf, bars, min_score, min_volume)
            results.append(row)
        except Exception as e:
            errors.append(f"{sym}: {str(e)[:100]}")
        progress.progress((i+1)/len(symbols))
    status.empty()
    progress.empty()
    if results:
        out = pd.DataFrame(results)
        order = {"BUY / LONG":0, "SELL / SHORT":1, "WAIT":2}
        out["_o"] = out.signal.map(order)
        out = out.sort_values(["_o","long_score","short_score"], ascending=[True,False,False]).drop(columns="_o")
        actionable = out[out.signal != "WAIT"]
        a,b,c,dcol = st.columns(4)
        a.metric("Aset dipindai", len(results))
        b.metric("BUY / LONG", int((out.signal=="BUY / LONG").sum()))
        c.metric("SELL / SHORT", int((out.signal=="SELL / SHORT").sum()))
        dcol.metric("WAIT", int((out.signal=="WAIT").sum()))
        st.markdown("**Hasil scanner — peluang dengan skor tertinggi berada di atas**")
        display = out.copy()
        for col in ["price","sl","tp1","tp2"]:
            display[col] = display[col].map(lambda x: "-" if pd.isna(x) else f"{x:,.5f}")
        display["updated"] = pd.to_datetime(display.updated).dt.strftime("%d-%m %H:%M")
        display = display.rename(columns={"symbol":"Aset","signal":"Sinyal","long_score":"Skor Long",
                    "short_score":"Skor Short","price":"Harga","sl":"Stop Loss","tp1":"TP1",
                    "tp2":"TP2","rsi":"RSI7","adx":"ADX","volume_ratio":"Vol/MA20",
                    "atr_pct":"ATR %","updated":"Update","regime":"Kondisi"})
        st.dataframe(display, use_container_width=True, hide_index=True)
        st.download_button("⬇️ Unduh hasil scanner CSV", out.to_csv(index=False).encode(),
                           f"scanner_{market.lower()}_{tf}.csv", "text/csv")
        if len(actionable):
            st.success(f"Ditemukan {len(actionable)} aset dengan setup terkonfirmasi menurut aturan scanner.")
        else:
            st.info("Belum ada setup yang melewati ambang skor. Jangan memaksakan entry.")
    if errors:
        with st.expander(f"Aset gagal dipindai ({len(errors)})"):
            st.write("\n".join(errors))
    st.caption("Scanner hanya memeriksa daftar simbol yang dimasukkan, bukan seluruh bursa. Candle terakhir dapat masih berjalan.")

else:
    st.subheader("📊 Manual Analyzer")
    try:
        d, row, ev = analyze_one(symbol, market, tf, bars, min_score, min_volume)
    except Exception as e:
        st.error(f"Gagal menganalisis {symbol}: {e}")
        st.stop()
    c1,c2,c3,c4,c5 = st.columns(5)
    c1.metric("Harga", f"{row['price']:,.5f}")
    c2.metric("Sinyal", row["signal"])
    c3.metric("Skor Long", f"{row['long_score']}/100")
    c4.metric("Skor Short", f"{row['short_score']}/100")
    c5.metric("ADX", f"{row['adx']:.1f}")
    if row["signal"] == "BUY / LONG":
        st.success("Setup BUY/LONG memenuhi ambang strategi agresif.")
    elif row["signal"] == "SELL / SHORT":
        st.error("Setup SELL/SHORT memenuhi ambang strategi agresif. Pastikan instrumen dan broker mendukung short selling.")
    else:
        st.warning("WAIT — belum ada konfirmasi cukup.")
    if row["signal"] != "WAIT":
        x,y,z,w = st.columns(4)
        x.metric("Entry referensi", f"{row['price']:,.5f}")
        y.metric("Stop Loss (1 ATR)", f"{row['sl']:,.5f}")
        z.metric("Take Profit 1", f"{row['tp1']:,.5f}")
        w.metric("Take Profit 2", f"{row['tp2']:,.5f}")
    st.caption(f"Kondisi: {row['regime']} · RSI7 {row['rsi']:.1f} · Volume/MA20 {row['volume_ratio']:.2f}x · ATR {row['atr_pct']:.2f}%")
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=.04,
                        row_heights=[.62,.19,.19], subplot_titles=("Candlestick + EMA + VWAP","RSI 7","Volume"))
    fig.add_trace(go.Candlestick(x=d.time,open=d.Open,high=d.High,low=d.Low,close=d.Close,name="Harga"),row=1,col=1)
    for c,n in [("EMA9","EMA 9"),("EMA21","EMA 21"),("VWAP","VWAP")]:
        fig.add_trace(go.Scatter(x=d.time,y=d[c],name=n),row=1,col=1)
    fig.add_trace(go.Scatter(x=d.time,y=d.RSI7,name="RSI 7"),row=2,col=1)
    fig.add_hline(y=70,line_dash="dot",row=2,col=1)
    fig.add_hline(y=30,line_dash="dot",row=2,col=1)
    fig.add_trace(go.Bar(x=d.time,y=d.Volume,name="Volume"),row=3,col=1)
    fig.update_layout(height=760,xaxis_rangeslider_visible=False,legend_orientation="h")
    st.plotly_chart(fig,use_container_width=True)
    with st.expander("Rincian konfirmasi sinyal"):
        st.write("**BUY / LONG**")
        st.json({k:bool(v) for k,v in ev["long_flags"].items()})
        st.write("**SELL / SHORT**")
        st.json({k:bool(v) for k,v in ev["short_flags"].items()})
    st.download_button("⬇️ Unduh indikator CSV",d.to_csv(index=False).encode(),
                       f"{symbol}_{tf}_analysis.csv","text/csv")

st.divider()
st.subheader("📉 Catatan strategi & risiko")
st.markdown("""
- Profil agresif menurunkan ambang skor dan menerima momentum lebih awal. Ini meningkatkan frekuensi sinyal sekaligus potensi false signal.
- Skor adalah jumlah konfirmasi aturan, **bukan probabilitas menang**.
- Level SL/TP memakai ATR: 1 ATR untuk stop, 1.5 ATR untuk TP1, dan 2 ATR untuk TP2. Level ini indikatif dan tidak menjamin eksekusi pada harga tersebut.
- SHORT hanya dapat dilakukan bila instrumen, akun, dan broker/exchange mengizinkan. Saham Indonesia tidak otomatis dapat di-short oleh semua investor.
- Data intraday Yahoo Finance dapat tertunda, terbatas, atau tidak tersedia. Binance endpoint menggunakan candle spot publik.
- Belum ada integrasi order execution, order book, spread real-time, slippage, pajak, ataupun backtest tick-by-tick.
- Uji setiap simbol dan timeframe dengan paper trading. Jangan menganggap sinyal scanner sebagai rekomendasi investasi.
""")
