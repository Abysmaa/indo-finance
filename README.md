# IndoInvest Sentinel

Dashboard Streamlit dengan perbandingan investasi, radar berita/sentimen,
backtesting, dan metodologi. Python 3.10+.

## Menjalankan dashboard

```powershell
python -m pip install -r requirements.txt
streamlit run app.py
```

Buka URL lokal yang dicetak Streamlit (biasanya `http://localhost:8501`).
Database dibuat otomatis. Harga tiga tahun dan berita diambil di latar belakang
jika tabelnya belum terisi; data cache langsung ditampilkan. Halaman memeriksa
hasil pengambilan setiap lima detik tanpa mengunduh ulang saat filter berubah.
Tombol **Perbarui data pasar** memperbarui kedua sumber; proses yang masih
berjalan tidak diduplikasi. Cache yang sudah terisi diperbarui lewat tombol ini.

Jika harga pasar belum ada atau Yahoo tidak dapat dihubungi, dashboard langsung
menampilkan **MODE DEMO**, berisi harga dan berita sintetis berlabel jelas.
Demo tidak disimpan ke SQLite dan tidak dicampur dengan data pasar. Setelah
harga tersedia, pilihan **Data pasar** otomatis memakai cache asli. Data parsial
ditampilkan dengan keterangan aset yang belum tersedia; error jaringan dapat
dilihat melalui detail status. Pilih **Demo** untuk eksplorasi tanpa data pasar.

Sidebar mengatur tanggal, aset utama, dan risk-free rate. Tab Overview berisi
kelima aset dan normalisasi mulai dari tanggal bersama. Radar dan simulasi
mengikuti aset utama. Periode SMA, ambang sentimen, dan rolling window dapat
diubah di tab simulasi. Berita ditampilkan dalam WIB.

Tes dashboard dan analitik tanpa jaringan:

```powershell
python -m unittest scripts.test_dashboard scripts.test_analytics -v
```

## Menjalankan (PowerShell, dari root proyek)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.smoke_test --db data/indoinvest.db
```

Tes mengambil harga 45 hari untuk seluruh ticker dan hingga 5 berita per
query, memeriksa isi kedua tabel serta deduplikasi. `PASS` hanya muncul jika
semua sumber berhasil. Tanpa `--db`, tes memakai database sementara yang bersih.
Kegagalan jaringan akan dilaporkan dan tes keluar dengan status gagal.

## Pemakaian modul

```python
from src.database import init_db
from src.data_fetcher import fetch_prices, fetch_news

init_db()
print(fetch_prices())  # default tiga tahun, end eksklusif
print(fetch_news())
```

Database default berada di `data/indoinvest.db`, independen dari direktori
terminal. Fungsi fetch mengembalikan jumlah baris tersimpan dan error per sumber;
data yang sudah tersimpan tetap tersedia saat jaringan gagal. Pemanggil dapat
memeriksa `errors` untuk menampilkan status dan mengatur kapan cache diperbarui.
Harga memakai adjusted close dari Yahoo, diselaraskan pada gabungan tanggal
perdagangan dengan forward-fill tanpa backward-fill. IHSG bersatuan poin;
emas `GC=F` adalah futures dalam IDR per troy ounce setelah dikalikan USD/IDR,
bukan harga ritel Antam per gram. Kurs USDIDR=X disimpan sebagai IDR per USD.
Berita menggunakan waktu UTC; tanggal publikasi tak terbaca disimpan NULL.
URL atau judul yang sama tidak disimpan ulang; satu berita dikaitkan ke query
pertama yang menemukannya. Sentimen menghitung keseimbangan kata positif dan
negatif dengan negasi sederhana, sehingga belum memahami seluruh konteks.

Struktur saat ini: `data/`, `src/`, `scripts/`, `requirements.txt`, `README.md`.
`src/metrics.py` dan `src/backtester.py` sudah tersedia (Tahap 2).
`app.py` sudah menghubungkan semua modul dalam dashboard empat tab (Tahap 3).

## Metrik dan backtest (Tahap 2)

```python
import pandas as pd
from src.database import get_connection
from src.metrics import calculate_metrics
from src.backtester import run_backtest

with get_connection() as conn:
    prices = pd.read_sql_query(
        'SELECT date, close FROM price_history WHERE ticker = ? ORDER BY date',
        conn, params=('BBCA.JK',))
    news = pd.read_sql_query(
        'SELECT published_at, score FROM news_sentiment WHERE ticker = ?',
        conn, params=('BBCA.JK',))

print(calculate_metrics(prices, risk_free_rate=0.06))
result = run_backtest(prices, news, sma_period=20, sentiment_window=7)
print(result['summary'])
print(result['trades'])
# result['curve']: close, sma, sentiment, signal, position, strategy, buy_and_hold
```

Harga juga boleh berupa Series dengan DatetimeIndex. Data diurutkan, tanggal
duplikat memakai baris terakhir. Harga kosong/nonfinite/nol/negatif menjadi
missing, di-forward-fill dari harga valid terakhir; celah awal dibuang tanpa
backward-fill. Kalender harga gabungan dibentuk oleh data fetcher.
Input harus dipilih untuk satu instrumen. Parameter konfigurasi tidak valid
menghasilkan `ValueError`.

Output metrik memakai persen, kecuali Sharpe yang berupa rasio. CAGR memakai
durasi kalender aktual dengan 365,25 hari/tahun. Volatilitas memakai standar
deviasi sampel return harian dan 252 hari perdagangan/tahun; Sharpe mengikuti
rumus PRD `(CAGR - risk_free_rate) / volatilitas`. Maximum drawdown bertanda
negatif. Data kosong menghasilkan `None`; satu harga menghasilkan return dan
drawdown nol. CAGR tanpa durasi, volatilitas dengan kurang dari dua return,
serta Sharpe dengan volatilitas nol/mendekati nol menghasilkan `None`.
Hasil overflow juga menjadi `None`, sehingga keluaran metrik tidak pernah
berisi NaN atau infinity. `None` berarti tidak dapat dihitung, bukan nol;
dashboard menampilkannya sebagai tanda —. Backtest menolak rasio/modal ekstrem
yang menghasilkan overflow dengan `ValueError`.

Konversi emas tetap `GC=F × USDIDR=X` dalam **IDR per troy ounce**, tanpa
pembagian 31,1035. Metadata `fetch_prices()['units']` mencantumkan satuan
per ticker. Kedua komponen emas dan kurs di-forward-fill secara terpisah
sebelum dikalikan: perubahan kurs ketika pasar emas libur tetap mengubah
nilai emas dalam IDR secara wajar. Tidak ada zero-fill atau backward-fill.
Forward-fill mencegah lonjakan karena nilai kosong/nol pada hari libur;
perubahan harga riil pada sesi berikutnya tetap dipertahankan.

Sentimen dikelompokkan per tanggal Asia/Jakarta, dirata-ratakan per hari,
kemudian rolling mean selama 7 hari kalender (dapat diubah). Hari tanpa berita
bernilai nol; berita akhir pekan tetap berkontribusi ke window sesi berikutnya.
Tanggal publikasi kosong atau skor di luar [-1, 1] diabaikan. Timestamp tanpa
zona waktu dianggap UTC. Sinyal beli: rolling sentimen > 0,1 DAN close > SMA20;
jual: rolling sentimen < -0,1 ATAU close < SMA20. Threshold bersifat ketat,
nilai sama mempertahankan posisi, dan jual mendapat prioritas. SMA harus
memiliki window penuh sebelum bisa membeli. Sinyal di penutupan hari ini
dieksekusi pada penutupan sesi berikutnya; sinyal terakhir belum dieksekusi.

Simulasi memakai unit pecahan, seluruh modal, tanpa biaya transaksi/slippage
atau bunga kas. Setiap beli/jual dihitung satu transaksi; tidak ada likuidasi
paksa di akhir. Buy & Hold membeli pada harga pertama. Data kosong menghasilkan
kurva kosong, nol transaksi/return, dan modal akhir sama dengan modal awal.
Riwayat RSS yang baru dikumpulkan hanya mendukung backtest pada periode berita
tersebut; berita terbaru tidak mengisi sentimen historis yang belum tersedia.

Jalankan tes offline tanpa jaringan:

```powershell
python -m unittest scripts.test_analytics -v
```
