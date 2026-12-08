# Trading Analyzer 2.0 — Aggressive Scanner

Aplikasi Streamlit untuk scan dan analisis manual saham Indonesia serta cryptocurrency, dengan setup BUY/LONG dan SELL/SHORT.

## Fitur
- Scanner untuk daftar saham / coin yang ditentukan pengguna.
- Manual analyzer untuk satu simbol.
- Timeframe 1m, 5m, 15m.
- EMA 9/21/50, session VWAP, RSI 7/14, MACD, ATR, ADX, volume ratio, breakout/breakdown 20 candle.
- Skor terpisah Long dan Short.
- Setup BUY/LONG dan SELL/SHORT.
- Level indikatif Stop Loss, TP1, TP2 berbasis ATR.
- Unduh hasil scanner dan indikator CSV.

## Simbol contoh
Crypto Binance spot: `BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `BNBUSDT`, `XRPUSDT`.
Saham Yahoo Finance: `BBCA.JK`, `BBRI.JK`, `BMRI.JK`, `TLKM.JK`, `ANTM.JK`.

## Jalankan lokal
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Deploy dengan GitHub
1. Buat repository baru di https://github.com/new.
2. Upload `app.py`, `requirements.txt`, `README.md`, `.gitignore`.
3. Login di https://share.streamlit.io/ menggunakan GitHub.
4. Pilih repository, branch `main`, main file `app.py`, lalu Deploy.
5. Setiap perubahan yang di-push ke GitHub dapat memicu deployment ulang.

## Batasan penting
- Scanner hanya memindai simbol yang dimasukkan pengguna; bukan seluruh pasar.
- Binance menggunakan endpoint candle spot publik. Yahoo Finance adalah sumber pihak ketiga dan ketersediaan intraday dapat berubah.
- Candle terakhir bisa masih berjalan sehingga sinyal berubah sebelum candle tutup.
- Skor bukan probabilitas profit dan parameter agresif dapat meningkatkan false signal.
- Short selling saham Indonesia bergantung pada aturan, produk, dan fasilitas broker; tidak semua saham/akun dapat short.
- Aplikasi tidak mengirim order, tidak mengakses akun broker, dan tidak memberikan rekomendasi investasi.
