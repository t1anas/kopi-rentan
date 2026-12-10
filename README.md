# ☕ Kopi Rentan — Aplikasi Web Sengaja Rentan (OWASP Top 10:2025)

Kopi Rentan adalah toko kopi online fiktif yang **sengaja dibuat rentan** untuk latihan keamanan aplikasi web,
terinspirasi dari OWASP Juice Shop. Ada **25 tantangan** yang mencakup kesepuluh kategori **OWASP Top 10:2025**,
lengkap dengan papan skor tersembunyi, petunjuk, dan flag otomatis (`KOPI{...}`) untuk format CTF.

> ⚠️ **PERINGATAN** — Aplikasi ini penuh celah keamanan secara sengaja (SQL injection, SSRF, backdoor, dll).
> Jalankan **hanya** di komputer sendiri, VM, atau container terisolasi. **Jangan pernah** mengeksposnya ke internet
> atau jaringan kantor/kampus.

## Menjalankan

**Python (3.9+)**
```bash
pip install -r requirements.txt
python app.py            # buka http://127.0.0.1:3000
python app.py --reset    # reset database & progres tantangan
```

**Docker**
```bash
docker build -t kopi-rentan .
docker run --rm -p 127.0.0.1:3000:3000 kopi-rentan
```

Variabel lingkungan:
| Variabel | Default | Fungsi |
|---|---|---|
| `HOST` | `127.0.0.1` | Alamat bind (di Docker otomatis `0.0.0.0`) |
| `PORT` | `3000` | Port |
| `FLAG_KEY` | `ganti-ini-saat-lomba` | Kunci pembuat flag. **Ganti untuk setiap lomba** agar flag tidak bisa ditebak dari repositori. |

## Cara bermain

1. Langkah pertama: temukan **papan skor** yang tersembunyi (petunjuk: baca JavaScript-nya).
2. Setiap tantangan yang selesai memunculkan notifikasi hijau berisi flag `KOPI{...}`.
3. Alat yang membantu: DevTools browser, Burp Suite / OWASP ZAP, `curl`, CyberChef, jwt.io.

## Daftar tantangan

| Kategori OWASP Top 10:2025 | Tantangan | Tingkat |
|---|---|---|
| Tutorial | Papan Skor | ★ |
| A01 Broken Access Control | Intip Keranjang Tetangga (IDOR) | ★★ |
| | Pintu Admin Tanpa Kunci | ★★ |
| | Daftar Langsung Jadi Bos (mass assignment) | ★★★ |
| | Kurir Internal (SSRF) | ★★★★ |
| A02 Security Misconfiguration | Mode Debug Lupa Dimatikan | ★★ |
| | Dokumen Rahasia (directory listing) | ★ |
| | Lolos Filter Ekstensi (poison null byte) | ★★★★ |
| A03 Software Supply Chain Failures | Library Pihak Ketiga Bermasalah (backdoor) | ★★★★ |
| | Paket Palsu (typosquatting) | ★★ |
| A04 Cryptographic Failures | Hash Lemah (MD5 tanpa salt) | ★★★ |
| | Kupon Buatan Sendiri (encoding ≠ enkripsi) | ★★★ |
| A05 Injection | Masuk Tanpa Kata Sandi (SQLi) | ★★ |
| | Bongkar Database (UNION SQLi) | ★★★★ |
| | XSS Pencarian (DOM XSS) | ★ |
| | XSS Ulasan (stored XSS) | ★★★ |
| A06 Insecure Design | Belanja Malah Dibayar (jumlah negatif) | ★★★ |
| | Pertanyaan Keamanan yang Tidak Aman | ★★ |
| A07 Authentication Failures | Kata Sandi Bawaan | ★★ |
| | Token Tanpa Tanda Tangan (JWT `alg:none`) | ★★★★★ |
| A08 Software or Data Integrity Failures | Member Gold Gratisan (cookie tak bertanda tangan) | ★★★ |
| A09 Security Logging & Alerting Failures | Log yang Terlalu Jujur | ★★ |
| | Pemalsuan Log (log injection) | ★★★ |
| A10 Mishandling of Exceptional Conditions | Error yang Terlalu Banyak Bicara | ★ |
| | Gagal Tapi Lolos (fail-open) | ★★★★ |

## Struktur

```
app.py                 backend Flask + SQLite (semua kerentanan ditandai komentar "A0x")
static/                frontend SPA (index.html, app.js, style.css)
static/vendor/         library pihak ketiga yang "terkompromi"
ftp/                   file server publik (sengaja salah konfigurasi)
logs/                  log publik
solusi/                PANDUAN SOLUSI & solver otomatis — hapus sebelum dibagikan ke peserta!
```

## Untuk instruktur

- `solusi/SOLUSI.md` berisi langkah eksploitasi dan perbaikan setiap celah.
- `python solusi/solver.py` menyelesaikan semua tantangan secara otomatis (berguna untuk mengecek instalasi).
- Sebelum membagikan ke peserta, **hapus folder `solusi/`** dan atur `FLAG_KEY` yang baru.
- Komentar `A0x` di `app.py` membocorkan lokasi celah. Untuk lomba black-box, bagikan aplikasinya (URL atau
  container) saja, jangan kode sumbernya.
