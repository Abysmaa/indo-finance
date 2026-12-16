# IndoInvest Sentinel

Tahap 1: pengambilan harga, berita RSS, sentimen lexicon Bahasa Indonesia,
dan cache SQLite. Python 3.10+.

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
`src/metrics.py`, `src/backtester.py`, dan `app.py` disiapkan sebagai placeholder
untuk tahap berikutnya; dashboard belum dapat dijalankan.
