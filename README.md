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

### Berita dan analisis otomatis per aset

RSS untuk kelima aset diperiksa pada startup jika cache berita lebih lama dari
lima menit, lalu setiap lima menit selama backend berjalan. Status menampilkan
waktu mulai/selesai pemeriksaan yang sebenarnya, meskipun tidak ada artikel
baru. Duplikasi URL/judul tetap dicegah; kegagalan sumber tetap memakai cache
disertai status error. Kuotasi dan histori mempertahankan jadwalnya sendiri.

Panel **Analisis terbaru · semua aset** menyegarkan diri setiap 60 detik dan
ketika tab browser kembali aktif. Panel ini memakai data pasar aktual di luar
filter histori; disembunyikan bila pengguna memilih Demo. Setiap aset berisi
kuotasi bertimestamp, tren histori terhadap SMA20, sentimen berita 24 jam,
jumlah artikel, dan tautan sampai tiga berita terbaru. Berita bertanggal masa
depan/invalid tidak masuk perhitungan. Tidak ada berita ditandai tidak tersedia,
bukan dianggap sentimen netral. Waktu analisis berbeda dari waktu observasi.

Harga kuotasi tidak masuk SMA adjusted close maupun backtest. Analisis memakai
ringkasan aturan yang dapat diperiksa, tanpa membuat klaim sebab-akibat atau
rekomendasi beli/jual. Polling tidak menjamin latensi publikasi RSS atau feed
bursa; emas dan kurs masih memakai data harian. Indikator tren tetap harian,
bukan sinyal intraday real-time. Radar/overview ikut dimuat ulang tiap 60 detik
tanpa menghilangkan pencarian atau draft parameter strategi yang sedang diedit.

### Kuotasi terbaru (polling, bukan feed real-time terverifikasi)

Panel kuotasi terpisah memeriksa saham/IHSG dari IDX REST Wrapper setiap
60 detik dan selalu menampilkan timestamp transaksi dari `summary.lastTime`
(epoch detik). Waktu unduh tidak menggantikan timestamp transaksi; kolom
`lastDate` penyedia yang salah mengartikan epoch tidak digunakan. Keterlambatan
feed gratis ini belum terverifikasi sehingga tidak dilabeli real-time. Emas
futures dan USD/IDR tetap ditampilkan sebagai penutupan/referensi harian dengan
tanggal observasi. Kuotasi tidak masuk ke histori adjusted close atau backtest.

Backend memeriksa usia cache histori setiap lima menit dan memulai pembaruan
jika sudah lebih dari enam jam, termasuk saat semua aset sudah terisi.
Pada startup, cache lengkap yang sudah lama juga diperbarui otomatis.
Histori harian mengikuti ketersediaan arsip penyedia, bukan setiap transaksi.
Feed real-time bursa yang terverifikasi memerlukan integrasi layanan penyedia
yang sesuai; polling lebih sering tidak mengubah delay sumber menjadi real-time.

SQLite `data/indoinvest.db` dibuat otomatis. Startup mengambil harga tiga tahun
atau berita jika tabel sumber tersebut masih kosong. Cache harga parsial juga
memicu pemulihan otomatis ketika ada aset yang belum tersedia. Cache langsung tersedia;
pengambilan berjalan di latar belakang. Tombol **Perbarui data** mengambil ulang
kedua sumber. Satu proses per sumber dapat berjalan pada satu waktu. Filter
halaman tidak memicu pengambilan jaringan ulang. Status dipantau tiap 10 detik.

Jika cache harga kosong, dashboard menampilkan **MODE DEMO** dengan harga dan
berita sintetis berlabel jelas. Demo tidak disimpan di SQLite atau dicampur
dengan data pasar. Pilihan Data pasar beralih otomatis setelah harga tersedia.
Cache parsial ditampilkan disertai keterangan aset yang belum tersedia.
Mode Demo dapat dipilih secara eksplisit. Data di luar rentang filter
menampilkan kondisi kosong, bukan menggantinya dengan demo.

Harga diperoleh dari arsip pasar alternatif, dengan Yahoo langsung sebagai fallback; RSS Google News Bahasa Indonesia
melalui feedparser. URL atau judul duplikat tidak disimpan ulang. Berita yang
muncul di beberapa query dikaitkan dengan query pertama yang menemukannya.

### Sumber harga alternatif (tanpa API key)

Urutan utama sekarang adalah arsip Aethereal untuk saham, IHSG, serta emas,
dan Frankfurter untuk kurs referensi USD/IDR. Koneksi langsung ke Yahoo tidak
diperlukan ketika sumber alternatif berhasil. Jika sumber alternatif gagal,
aplikasi masih mencoba jalur Yahoo yang dibatasi waktunya.

| Aset | Sumber / data yang digunakan |
| --- | --- |
| BBCA, BBRI, BMRI | [Aethereal IDX Stock Prices](https://dataset.aethereal.top/datasets/idx-stock-prices), kolom `adj_close` dalam IDR per saham |
| IHSG | [Aethereal Global Indices](https://dataset.aethereal.top/datasets/global-indices), simbol `^JKSE`, level indeks |
| Emas | [Aethereal Commodity Prices](https://dataset.aethereal.top/datasets/commodity-prices), simbol `GC=F`, USD per troy ounce futures |
| USD/IDR | [Frankfurter v1](https://frankfurter.dev/v1/), kurs referensi ECB dalam IDR per USD; fallback arsip FX Aethereal |

Aethereal adalah penyedia arsip **yang menerbitkan ulang data Yahoo**, bukan
sumber bursa independen. Dokumen dataset mengizinkan riset dan edukasi dan
menyebut pembaruan harian; data bukan kuotasi real-time dan bisa tertunda.
Frankfurter memberi kurs referensi, sehingga hasil konversi emas dapat berbeda
dari kurs penutupan Yahoo. Emas tetap futures `GC=F`, tanpa substitusi spot/Antam
dan tanpa pembagian ke gram. Kalender sesi mengikuti tanggal pada arsip penyedia
(sesi futures dapat berbeda dari IDX); tidak cocok untuk simulasi intraday.

CSV mentah disimpan di `data/provider_cache/` maksimal enam jam untuk menghindari
unduhan dataset besar berulang kali. Pengunduhan bersifat atomik dan dibatasi
80 MB serta tenggat pemeriksaan 60 detik (dengan read timeout 15 detik). Satu
unduhan dataset saham dipakai bersama oleh ketiga ticker. CSV mentah tidak
masuk Git. Cache kedaluwarsa yang gagal diperbarui tidak diklaim sebagai fetch
jaringan sukses; cache harga SQLite tetap tersedia.

SQLite dimigrasikan otomatis tanpa menghapus data lama. Setiap harga mencatat
`source`, `source_url`, `source_symbol`, `price_basis`, `unit`, `observed_date`,
dan `fetched_at`. Harga hasil forward-fill tetap menyimpan tanggal observasi
asal. Buka **Sumber harga & cakupan data** di dashboard untuk melihat asal,
satuan, rentang cache, dan tanggal observasi terakhir per aset. Provenance emas
menyebut penyedia emas dan kurs yang dipakai dalam konversi.

### Jika sumber alternatif dan Yahoo sama-sama gagal

Pengambilan harga memakai maksimal tiga tugas paralel. Setiap pemanggilan fallback
yfinance dijalankan dalam subprocess dengan batas 20 detik, sehingga permintaan
cookie/crumb yang macet juga dapat dihentikan. Jika gagal, aplikasi mencoba
Yahoo Chart API pada `query1.finance.yahoo.com` dan `query2.finance.yahoo.com`,
dua putaran dengan jeda satu detik dan timeout delapan detik per permintaan.
Fallback tetap memakai adjusted close dari Yahoo; tidak mengganti sumber harga
dengan simulasi. HTTP 429 menghentikan retry untuk menghormati pembatasan sumber.
Cache lama tidak dihapus saat fetch gagal. Halaman memuat ulang data ketika
pembaruan selesai, termasuk ketika sebelumnya sedang memakai data pasar parsial.

Jika kedua hostname tidak dapat dijangkau dari jaringan Anda, retry tidak
dapat memperbaiki jalur jaringan tersebut. Gunakan koneksi/VPN yang bisa
mengakses Yahoo, atau proxy Anda sendiri. Konfigurasi proxy bersifat opsional:

```powershell
$env:YAHOO_PROXY = 'http://HOST_PROXY_ANDA:PORT'
python app.py
```

HTTP, HTTPS, SOCKS5, dan SOCKS5H didukung. Gunakan hanya proxy yang benar-benar
tersedia; aplikasi tidak menyediakan atau menyalakan proxy. Restart backend
setelah mengubah environment, lalu klik **Perbarui data**. Jangan commit URL
proxy yang berisi kredensial. Validasi sertifikat TLS tetap aktif; tidak ada
perubahan pengaturan DNS sistem. Status gagal menampilkan host dan kategori
error, tanpa URL atau kredensial proxy.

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
python -m unittest discover -s scripts -p 'test_*.py' -v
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
