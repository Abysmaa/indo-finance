# Product Requirements Document (PRD)

**Nama Proyek:** IndoInvest Sentinel — *Indonesia Investment Comparison & News Sentiment Analytics*  
**Tujuan:** Aplikasi web interaktif berbasis data untuk membandingkan performa instrumen investasi populer di Indonesia berdasarkan profil risiko-imbal hasil (*risk-adjusted return*) dan menguji efektivitas strategi investasi berbasis sentimen berita (*news sentiment backtesting*).  
**Target Pengguna:** Investor ritel Indonesia, perekrut/HR teknis (sebagai portofolio Data Analyst & Software Developer).

---

## 1. Tech Stack & Arsitektur
* **Bahasa & Core:** Python 3.10+
* **Pengambilan Data:** `yfinance` (harga historis pasar), `feedparser` (Google News RSS Indonesia untuk berita bisnis).
* **Pengolahan Data:** `pandas`, `numpy`.
* **Analisis Sentimen (NLP):** Lexicon-based finansial Bahasa Indonesia sebagai default (cepat & ringan), dengan opsi integrasi model Hugging Face `transformers` (misal: IndoBERT sentiment) yang dapat diaktifkan secara modular.
* **Database Lokal:** SQLite (`sqlite3` / `sqlalchemy`) untuk menyimpan cache harga historis dan berita hasil *scraping* agar aplikasi tidak melakukan *fetch* berulang kali.
* **Visualisasi & Frontend:** `streamlit` + `plotly` (grafik interaktif).

---

## 2. Struktur Direktori Proyek
Minta *coding agent* membuat struktur folder berikut:

```text
indoinvest-sentinel/
├── data/
│   └── indoinvest.db          # Database SQLite (dibuat otomatis)
├── src/
│   ├── __init__.py
│   ├── database.py            # Manajemen koneksi & skema tabel SQLite
│   ├── data_fetcher.py        # Pengambilan data harga (yfinance) & RSS berita
│   ├── sentiment.py           # Scoring sentimen berita (Positif/Netral/Negatif)
│   ├── metrics.py             # Kalkulasi CAGR, Volatilitas, Sharpe Ratio, Max Drawdown
│   └── backtester.py          # Simulasi Buy & Hold vs Strategi Sentimen + MA
├── app.py                     # Dashboard utama Streamlit
├── requirements.txt
└── README.md
```

---

## 3. Kebutuhan Fungsional (Functional Requirements)

### A. Modul Data Harga (`src/data_fetcher.py`)
* Mengambil data harga historis harian (default 3 tahun terakhir) menggunakan `yfinance` untuk instrumen berikut:
  * **BBCA.JK** (Bank Central Asia)
  * **BBRI.JK** (Bank Rakyat Indonesia)
  * **BMRI.JK** (Bank Mandiri)
  * **^JKSE** (IHSG sebagai benchmark pasar)
  * **GC=F** (Emas Spot — dikonversi ke IDR menggunakan **USDIDR=X**)
* Menangani *missing values* (hari libur bursa yang berbeda antara IDX dan pasar global) dengan metode *forward-fill* (`ffill`).
* Menyimpan hasil ke tabel `price_history` di SQLite.

### B. Modul Berita & Sentimen (`src/data_fetcher.py` & `src/sentiment.py`)
* Mengambil berita terbaru terkait instrumen investasi menggunakan Google News RSS Bahasa Indonesia (contoh query: `"saham BBCA" OR "Bank Central Asia"`, `"harga emas antam"`, `"IHSG"`).
* Membersihkan judul dan deskripsi berita dari tag HTML.
* Memberikan skor sentimen pada setiap berita:
  * `score`: rentang `-1.0` (sangat negatif) hingga `+1.0` (sangat positif).
  * `label`: `"Positif"`, `"Netral"`, atau `"Negatif"`.
* Menyimpan berita ke tabel `news_sentiment` di SQLite dengan pencegahan duplikasi berdasarkan URL/judul.

### C. Modul Metrik Kuantitatif (`src/metrics.py`)
Menghitung metrik berikut untuk setiap instrumen pada rentang waktu yang dipilih pengguna:
* **Total Return (%)**: Persentase pertumbuhan dari awal hingga akhir periode.
* **CAGR (%)**: *Compound Annual Growth Rate*.
* **Annualized Volatility (%)**: Standar deviasi *daily return* $\times \sqrt{252}$.
* **Sharpe Ratio**: $\frac{CAGR - \text{Risk Free Rate}}{\text{Volatilitas}}$ (gunakan asumsi *risk-free rate* SBN Indonesia = `6.0%` yang bisa diubah via slider).
* **Maximum Drawdown (%)**: Penurunan persentase terbesar dari titik puncak (*peak*) ke titik terendah (*trough*).

### D. Modul Backtesting Strategi (`src/backtester.py`)
Membandingkan dua strategi investasi untuk satu instrumen terpilih:
1. **Baseline (Buy & Hold):** Membeli di hari pertama dan menahan hingga akhir periode.
2. **Strategi Sentimen + Tren (Moving Average):**
   * **Sinyal Beli (Buy):** Skor sentimen berita rata-rata bergulir (`rolling mean`) > threshold (misal `0.1`) **DAN** harga penutupan di atas `SMA 20` (tren naik).
   * **Sinyal Jual (Sell):** Skor sentimen < `-0.1` **ATAU** harga penutupan turun di bawah `SMA 20`.
* Output berupa perbandingan kurva nilai portofolio (modal awal Rp 10.000.000), Total Return akhir, dan jumlah transaksi (*trades*) yang dilakukan.

---

## 4. Desain Antarmuka Dashboard (`app.py`)
Dashboard Streamlit harus memiliki **Sidebar Filter** (pemilihan rentang tanggal, nilai *risk-free rate*, dan pilihan aset utama) serta **4 Tab Utama**:

1. **Tab 1: Perbandingan Investasi (Overview)**
   * Tabel ringkasan metrik (Total Return, CAGR, Volatilitas, Sharpe Ratio, Max Drawdown).
   * Grafik *Scatter Plot* **Risk vs. Return** (Sumbu X = Volatilitas, Sumbu Y = CAGR, warna = Sharpe Ratio).
   * Grafik garis perbandingan pertumbuhan investasi ternormalisasi (basis indeks = 100 di hari pertama).
2. **Tab 2: Radar Berita & Sentimen**
   * Distribusi sentimen berita (Positif / Netral / Negatif) dalam bentuk *bar chart* atau *pie chart*.
   * Grafik harga aset yang ditumpuk dengan *marker* (titik hijau untuk sentimen positif, merah untuk negatif).
   * Tabel daftar berita terbaru lengkap dengan label sentimen, skor, tanggal, dan tautan sumber.
3. **Tab 3: Simulasi Strategi (Backtesting)**
   * Kartu KPI (*metric cards*): Modal Akhir *Buy & Hold* vs Modal Akhir Strategi Sentimen, beserta selisihnya.
   * Grafik perbandingan nilai portofolio dari waktu ke waktu.
   * Pengaturan parameter interaktif (periode SMA dan batas ambang sentimen).
4. **Tab 4: Metodologi & Disclaimer**
   * Penjelasan singkat rumus metrik dan logika sentimen.
   * *Disclaimer* bahwa alat ini dibuat untuk tujuan edukasi & portofolio analisis data, bukan saran keuangan profesional.

---

## 5. Instruksi Eksekusi untuk Coding Agent
Salin instruksi berikut ke *coding agent* Anda:

> "Tolong buatkan aplikasi **IndoInvest Sentinel** sesuai dengan PRD di atas secara lengkap. Kerjakan secara bertahap:
> 1. Buat `requirements.txt` dan struktur folder proyek.
> 2. Implementasikan `src/database.py`, `src/data_fetcher.py`, dan `src/sentiment.py` dengan penanganan error (*try-except*) yang baik agar aplikasi tidak *crash* jika jaringan bermasalah atau data kosong.
> 3. Implementasikan `src/metrics.py` dan `src/backtester.py`.
> 4. Bangun `app.py` menggunakan Streamlit dan Plotly dengan desain yang bersih, modern, dan responsif.
> 5. Pastikan aplikasi dapat langsung dijalankan dengan perintah `streamlit run app.py` dan otomatis menginisialisasi database SQLite serta data awal saat pertama kali dibuka."