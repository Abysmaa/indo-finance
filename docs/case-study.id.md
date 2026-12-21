# Studi kasus portofolio analis data

IndoInvest Sentinel menunjukkan proses ETL, audit kualitas data, SQL SQLite,
pengukuran risiko dan penyampaian temuan melalui dashboard BI. UI kaca dan empat
halaman lama dipertahankan. Frontend memakai TypeScript; backend FastAPI.

Contoh yang disertakan memakai seed 42: seluruh harga dan berita sengaja
sintetis. Return 49,68% GC=F dan drawdown -42,49% BMRI.JK hanya hasil fixture,
bukan hasil pasar, rekomendasi investasi atau bukti akurasi model sentimen.

Perbaikan utama adalah memisahkan observasi asli dari forward-fill grafik.
Berita hanya boleh memengaruhi keputusan setelah diterima sistem, lalu order
simulasi menunggu sesi berikutnya. Fee, slippage, kas dan posisi tercatat di
ledger. Emas tetap IDR per troy ounce; sesi futures tanpa penutupan terverifikasi
tidak boleh digunakan untuk eksekusi simulasi.

Lihat README untuk menjalankan demo offline, docs/methodology.md untuk rumus,
sql/ untuk bukti kueri, serta reports/demo/ untuk hasil yang dapat direproduksi.
Dataset evaluasi manusia dan perbandingan ML belum tersedia. Status proyek
masih kandidat rilis yang menunggu review pemilik, bukan layanan publik siap pakai.
