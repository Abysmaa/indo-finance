# IndoInvest Sentinel

Aplikasi web untuk membandingkan investasi Indonesia, membaca sentimen berita,
dan menguji strategi investasi. Frontend **TypeScript + Vite + Chart.js**,
backend **Python + FastAPI**, cache **SQLite**. Tidak memerlukan Streamlit.

## Menjalankan aplikasi

Prasyarat: Python 3.10+ dan Node.js 22.12+ (atau 20.19+).
Dari root proyek, jalankan di PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd frontend
npm.cmd ci
npm.cmd run build
cd ..
.\.venv\Scripts\python.exe app.py
```

Buka **http://127.0.0.1:8000**. Setelah instalasi dan build pertama,
cukup jalankan `python app.py` dengan environment yang sesuai.
Backend melayani halaman web dan API pada alamat yang sama.
`npm.cmd` digunakan agar tidak tergantung kebijakan eksekusi skrip PowerShell.

Untuk mengembangkan frontend dengan hot reload, jalankan backend seperti di
atas, kemudian pada terminal kedua:

```powershell
cd frontend
npm.cmd run dev
```

Buka URL Vite yang tercetak di terminal (biasanya http://127.0.0.1:5173).
Request `/api` diteruskan ke backend port 8000. Untuk versi produksi lokal,
build ulang frontend dan restart backend setelah perubahan.

## Empat halaman dashboard

- **Overview:** ringkasan metrik, kurva pertumbuhan basis 100 pada tanggal bersama,
  dan scatter risiko vs return dengan warna berdasarkan Sharpe.
- **Radar Berita:** distribusi sentimen, marker berita pada harga, pencarian
  judul/sumber, tanggal publikasi WIB, dan tautan sumber.
- **Simulasi Strategi:** modal akhir dan return Buy & Hold versus Sentimen + SMA,
  selisih modal, kurva portofolio, parameter SMA/window/threshold, dan transaksi.
- **Metodologi:** rumus, asumsi strategi, satuan harga, sumber, dan disclaimer.

Filter tanggal, aset utama, risk-free rate, dan sumber data ada di sidebar.
Klik **Terapkan filter** setelah mengubahnya. Overview membandingkan kelima
aset; radar dan strategi memakai aset utama.

## Data dan pengambilan otomatis

SQLite `data/indoinvest.db` dibuat otomatis. Startup mengambil harga tiga tahun
atau berita jika tabel sumber tersebut masih kosong. Cache langsung tersedia;
pengambilan berjalan di latar belakang. Tombol **Perbarui data** mengambil ulang
kedua sumber. Satu proses per sumber dapat berjalan pada satu waktu. Filter
halaman tidak memicu pengambilan jaringan ulang. Status dipantau tiap 10 detik.

Jika cache harga kosong, dashboard menampilkan **MODE DEMO** dengan harga dan
berita sintetis berlabel jelas. Demo tidak disimpan di SQLite atau dicampur
dengan data pasar. Pilihan Data pasar beralih otomatis setelah harga tersedia.
Cache parsial ditampilkan disertai keterangan aset yang belum tersedia.
Mode Demo dapat dipilih secara eksplisit. Data di luar rentang filter
menampilkan kondisi kosong, bukan menggantinya dengan demo.

Harga adjusted close diperoleh lewat yfinance; RSS Google News Bahasa Indonesia
melalui feedparser. URL atau judul duplikat tidak disimpan ulang. Berita yang
muncul di beberapa query dikaitkan dengan query pertama yang menemukannya.

## Satuan dan kalkulasi

`GC=F ? USDIDR=X` bersatuan **IDR per troy ounce futures emas**. Nilai tidak
dibagi 31,1035 dan bukan harga ritel Antam per gram. Harga saham dalam IDR per
saham, IHSG dalam poin, kurs dalam IDR per USD. Metadata `fetch_prices()['units']`
mencantumkan satuan. Harga dan kurs di-forward-fill pada gabungan kalender
sebelum dikalikan; tanpa zero-fill/backward-fill. Perubahan kurs saat emas
libur tetap dapat mengubah nilai emas dalam IDR.

CAGR memakai durasi kalender aktual dengan 365,25 hari/tahun. Volatilitas
memakai standar deviasi sampel return harian dikali akar 252. Sharpe mengikuti
PRD: `(CAGR - risk_free_rate) / volatilitas` dalam desimal, default risk-free
rate 0,06. Maximum drawdown bertanda negatif. Output metrik memakai persen,
kecuali Sharpe berupa rasio. Hasil tak terdefinisi atau overflow menjadi
`None`/JSON `null`, ditampilkan sebagai tanda ?, tanpa NaN/infinity.

Modul analitik menerima Series bertanggal atau DataFrame `date/close` satu
instrumen. Tanggal diurutkan, duplikat memakai baris terakhir. Harga tidak
valid menjadi missing dan di-forward-fill; celah awal dibuang. Parameter
invalid menghasilkan ValueError (API menerjemahkannya menjadi respons 422).

Sentimen memakai lexicon finansial Indonesia dan negasi sederhana. Skor ?1
sampai +1, dirata-ratakan per tanggal WIB lalu rolling mean kalender (default
7 hari). Hari tanpa berita netral. Berita akhir pekan dapat berkontribusi ke
window sesi berikutnya. Timestamp tanpa zona waktu dianggap UTC.

Strategi membeli jika rolling sentimen > ambang dan close > SMA, menjual jika
sentimen < ?ambang atau close < SMA. Default SMA20, ambang ?0,1. Sinyal
penutupan hari ini dieksekusi pada penutupan sesi berikutnya. Modal awal
Rp10 juta, seluruh modal, unit pecahan, tanpa biaya/slippage/bunga kas.
Setiap beli/jual satu transaksi. Posisi akhir dinilai tanpa likuidasi paksa.
Riwayat RSS dapat jauh lebih pendek dari harga; hasil backtest bukan bukti
performa riil. Aplikasi ini untuk edukasi, bukan saran investasi profesional.

## Pengujian

```powershell
python -m unittest scripts.test_api scripts.test_prices scripts.test_analytics -v
```

Tes harga/RSS langsung dengan jaringan dan penyimpanan SQLite:

```powershell
python -m scripts.smoke_test --db data/indoinvest.db
```

Tes antarmuka (backend harus berjalan di port 8000):

```powershell
cd frontend
npx.cmd playwright install chromium
npm.cmd run test:e2e
```

## Struktur

```text
app.py                   FastAPI dan server halaman web
frontend/src/main.ts     Antarmuka TypeScript
frontend/src/style.css   Tampilan responsif
frontend/tests/          Tes browser
src/database.py          Skema dan persistensi SQLite
src/data_fetcher.py      Yahoo Finance dan RSS
src/sentiment.py         Skor lexicon
src/metrics.py           Metrik risiko/return
src/backtester.py        Simulasi strategi
src/dashboard_data.py    Loader, background ingestion, data demo
scripts/                 Tes API, analitik, harga, dan smoke test
```

PRD asli tetap tersedia sebagai acuan fitur; implementasi UI sekarang memakai
TypeScript dan FastAPI sesuai perubahan kebutuhan, menggantikan Streamlit.
