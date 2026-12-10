# -*- coding: utf-8 -*-
"""
KOPI RENTAN - Aplikasi web yang SENGAJA DIBUAT RENTAN untuk latihan keamanan.
Berbasis OWASP Top 10:2025. Terinspirasi OWASP Juice Shop.

!!! JANGAN PERNAH dijalankan di server publik / jaringan produksi. !!!
Jalankan hanya di laptop sendiri, VM, atau container yang terisolasi.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import time
import traceback
import urllib.parse
import urllib.request

from flask import Flask, g, jsonify, make_response, request, send_from_directory, abort
from werkzeug.exceptions import HTTPException

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "data", "kopirentan.db")
FTP_DIR = os.path.join(BASE, "ftp")
LOG_DIR = os.path.join(BASE, "logs")

app = Flask(__name__, static_folder="static", static_url_path="/static")

# --- A02/A04: rahasia ditanam langsung di kode & lemah --------------------
JWT_SECRET = "kopi-rahasia-2026"
INTERNAL_SECRET = "KUNCI-INTERNAL-7f3a9c"          # target SSRF
BACKDOOR_KEY = "kr_backdoor_2026"                   # backdoor library pihak ketiga
FLAG_KEY = os.environ.get("FLAG_KEY", "ganti-ini-saat-lomba")  # pembuat flag (bukan bagian tantangan)
VERSION = "1.3.37"

# ---------------------------------------------------------------------------
# Daftar tantangan
# ---------------------------------------------------------------------------
CHALLENGES = [
    # key, nama, kategori, tingkat (1-5), deskripsi, petunjuk
    ("scoreboard", "Papan Skor", "Tutorial", 1,
     "Temukan papan skor yang disembunyikan.",
     "Developer frontend suka meninggalkan rute yang tidak tertaut di menu. Baca file JavaScript utamanya."),

    ("idor_basket", "Intip Keranjang Tetangga", "A01:2025 Broken Access Control", 2,
     "Lihat isi keranjang belanja milik pengguna lain.",
     "Bagaimana aplikasi tahu keranjang mana yang harus ditampilkan? Periksa Session Storage dan request ke /api/basket/."),
    ("admin_api", "Pintu Admin Tanpa Kunci", "A01:2025 Broken Access Control", 2,
     "Akses daftar pengguna di API administrasi sebagai pengguna biasa.",
     "Halaman admin tidak ada di menu, tapi rutenya ada di app.js. Apakah API-nya benar-benar memeriksa peran?"),
    ("register_admin", "Daftar Langsung Jadi Bos", "A01:2025 Broken Access Control", 3,
     "Buat akun baru yang langsung memiliki peran admin.",
     "Form registrasi hanya mengirim email dan kata sandi. Apa yang terjadi jika body JSON-nya ditambah field lain?"),
    ("ssrf", "Kurir Internal (SSRF)", "A01:2025 Broken Access Control", 4,
     "Paksa server membocorkan kunci dari endpoint internal yang hanya bisa diakses dari localhost.",
     "Fitur foto profil dari URL meminta server mengambil URL apa pun. Ada endpoint /internal/... yang disebut di salah satu file di /ftp."),

    ("debug_endpoint", "Mode Debug Lupa Dimatikan", "A02:2025 Security Misconfiguration", 2,
     "Temukan endpoint diagnostik yang membocorkan konfigurasi rahasia.",
     "Endpoint health check sering punya parameter 'verbose'."),
    ("ftp_confidential", "Dokumen Rahasia", "A02:2025 Security Misconfiguration", 1,
     "Akses dokumen bisnis rahasia yang tertinggal di server.",
     "Lihat tautan 'Tentang Kami'. Apakah server menampilkan daftar isi direktori?"),
    ("null_byte", "Lolos Filter Ekstensi", "A02:2025 Security Misconfiguration", 4,
     "Unduh file backup .bak dari direktori FTP walau hanya .md dan .txt yang diizinkan.",
     "Filter hanya memeriksa akhiran nama. Cari tahu tentang 'poison null byte' dan URL encoding ganda."),

    ("backdoor", "Library Pihak Ketiga Bermasalah", "A03:2025 Software Supply Chain Failures", 4,
     "Temukan dan gunakan backdoor yang disisipkan di library analitik pihak ketiga.",
     "Lihat folder /static/vendor/. Kode yang di-minify tidak selalu tidak berbahaya. atob() adalah teman Anda."),
    ("typosquat", "Paket Palsu", "A03:2025 Software Supply Chain Failures", 2,
     "Laporkan nama dependensi Python yang merupakan typosquatting lewat form di halaman Tentang Kami.",
     "Ada daftar dependensi tertinggal di /ftp. Baca nama paketnya dengan sangat teliti."),

    ("crack_md5", "Hash Lemah", "A04:2025 Cryptographic Failures", 3,
     "Login sebagai budi@kopirentan.id menggunakan kata sandi aslinya (bukan injeksi).",
     "Dapatkan hash kata sandinya dulu. MD5 tanpa salt bisa dicari di tabel hash publik."),
    ("coupon_forge", "Kupon Buatan Sendiri", "A04:2025 Cryptographic Failures", 3,
     "Checkout dengan kupon diskon 100% atau lebih yang Anda buat sendiri.",
     "Kupon DISKON yang dibagikan di halaman Keranjang terlihat seperti terenkripsi. Benarkah?"),

    ("sqli_login", "Masuk Tanpa Kata Sandi", "A05:2025 Injection", 2,
     "Login sebagai administrator menggunakan SQL Injection.",
     "Coba masukkan tanda kutip tunggal di kolom email dan amati pesan error-nya."),
    ("sqli_union", "Bongkar Database", "A05:2025 Injection", 4,
     "Ambil hash kata sandi admin melalui fitur pencarian produk.",
     "Query pencarian memilih 5 kolom. UNION SELECT dari tabel users."),
    ("xss_dom", "XSS Pencarian", "A05:2025 Injection", 1,
     "Jalankan alert() melalui kolom pencarian.",
     "Tag <script> tidak jalan lewat innerHTML. Coba <img src=x onerror=alert(1)>."),
    ("xss_stored", "XSS Ulasan", "A05:2025 Injection", 3,
     "Simpan payload XSS permanen di ulasan produk.",
     "Ulasan disimpan apa adanya dan ditampilkan untuk semua pengunjung."),

    ("negative_order", "Belanja Malah Dibayar", "A06:2025 Insecure Design", 3,
     "Buat pesanan dengan total pembayaran negatif.",
     "Apakah jumlah barang divalidasi? Ubah request ke /api/basket/items."),
    ("reset_siti", "Pertanyaan Keamanan yang Tidak Aman", "A06:2025 Insecure Design", 2,
     "Reset kata sandi siti@kopirentan.id lewat fitur Lupa Kata Sandi.",
     "Orang sering membagikan jawaban pertanyaan keamanan di media sosial... atau di ulasan produk."),

    ("weak_admin_pw", "Kata Sandi Bawaan", "A07:2025 Authentication Failures", 2,
     "Login sebagai admin@kopirentan.id dengan kata sandi aslinya.",
     "Tidak ada pembatasan percobaan login. Coba daftar kata sandi paling umum."),
    ("jwt_none", "Token Tanpa Tanda Tangan", "A07:2025 Authentication Failures", 5,
     "Masuk sebagai ceo@kopirentan.id dengan memalsukan token JWT.",
     "Decode token di Local Storage. Bagaimana kalau algoritmanya 'none' dan tanda tangannya dikosongkan?"),

    ("cookie_tamper", "Member Gold Gratisan", "A08:2025 Software or Data Integrity Failures", 3,
     "Akses produk eksklusif member Gold tanpa membayar upgrade.",
     "Periksa cookie 'keanggotaan'. Apakah server memverifikasi integritasnya?"),

    ("log_leak", "Log yang Terlalu Jujur", "A09:2025 Security Logging & Alerting Failures", 2,
     "Login sebagai rina@kopirentan.id memakai kredensial yang bocor di log.",
     "Log server bisa diakses publik. Coba /logs/."),
    ("log_forge", "Pemalsuan Log", "A09:2025 Security Logging & Alerting Failures", 3,
     "Sisipkan baris log palsu melalui form Kritik & Saran.",
     "Isi komentar ditulis mentah ke log. Karakter baris baru (\\n) bisa membuat entri baru."),

    ("stacktrace", "Error yang Terlalu Banyak Bicara", "A10:2025 Mishandling of Exceptional Conditions", 1,
     "Picu error tak tertangani yang membocorkan stack trace.",
     "Apa yang terjadi kalau ID produk bukan angka?"),
    ("fail_open", "Gagal Tapi Lolos", "A10:2025 Mishandling of Exceptional Conditions", 4,
     "Selesaikan pesanan berbayar dengan kartu tanpa kartu yang valid, dengan membuat validasi pembayaran gagal.",
     "Lihat apa yang dilakukan server ketika validasi kartu melempar exception. Kirim data kartu yang tidak lengkap."),
]
CHALLENGE_KEYS = {c[0] for c in CHALLENGES}


def flag_for(key):
    return "KOPI{" + hmac.new(FLAG_KEY.encode(), key.encode(), hashlib.sha256).hexdigest()[:20] + "}"


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
def md5(s):
    return hashlib.md5(s.encode()).hexdigest()  # A04: MD5 tanpa salt


def init_db(force=False):
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if os.path.exists(DB_PATH) and not force:
        return
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    db = sqlite3.connect(DB_PATH)
    c = db.cursor()
    c.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, password TEXT, role TEXT,
        question TEXT, answer TEXT, wallet INTEGER DEFAULT 0, image TEXT DEFAULT '');
    CREATE TABLE products(id INTEGER PRIMARY KEY, name TEXT, description TEXT, price INTEGER,
        image TEXT, gold_only INTEGER DEFAULT 0, deleted INTEGER DEFAULT 0);
    CREATE TABLE reviews(id INTEGER PRIMARY KEY, product_id INTEGER, author TEXT, message TEXT);
    CREATE TABLE baskets(id INTEGER PRIMARY KEY, user_id INTEGER);
    CREATE TABLE basket_items(id INTEGER PRIMARY KEY, basket_id INTEGER, product_id INTEGER, qty INTEGER);
    CREATE TABLE orders(id INTEGER PRIMARY KEY, user_id INTEGER, total INTEGER, detail TEXT, created TEXT);
    CREATE TABLE feedback(id INTEGER PRIMARY KEY, author TEXT, comment TEXT, rating INTEGER);
    CREATE TABLE challenges(key TEXT PRIMARY KEY, solved INTEGER DEFAULT 0, solved_at TEXT);
    """)
    q = "Siapa nama hewan peliharaan pertama Anda?"
    users = [
        (1, "admin@kopirentan.id", md5("admin123"), "admin", q, "kopi", 0),
        (2, "budi@kopirentan.id", md5("sunshine"), "customer", q, "bleki", 50000),
        (3, "siti@kopirentan.id", md5(secrets.token_hex(16)), "customer", q, "mochi", 120000),
        (4, "ceo@kopirentan.id", md5(secrets.token_hex(24)), "admin", q, secrets.token_hex(8), 9999999),
        (5, "rina@kopirentan.id", md5("R1na!Kopi#2026"), "customer", q, "milo", 30000),
    ]
    c.executemany("INSERT INTO users(id,email,password,role,question,answer,wallet) VALUES(?,?,?,?,?,?,?)", users)
    products = [
        ("Kopi Arabika Gayo 250g", "Biji kopi dari dataran tinggi Aceh, aroma rempah dan cokelat.", 85000, "☕", 0, 0),
        ("Toraja Kalosi 250g", "Body tebal, keasaman rendah, sentuhan karamel.", 95000, "🫘", 0, 0),
        ("Kintamani Bali 250g", "Fruity dengan nuansa jeruk, ditanam berdampingan dengan pohon jeruk.", 78000, "🍊", 0, 0),
        ("Es Kopi Susu Gula Aren 1L", "Siap minum, simpan di kulkas maksimal 3 hari.", 65000, "🥤", 0, 0),
        ("Kopi Luwak Bersertifikat 100g", "Kopi luwak dari peternakan bersertifikat etis.", 450000, "🐾", 0, 0),
        ("Tumbler Kopi Rentan", "Tumbler stainless 500ml dengan logo kami yang (sangat) aman.", 120000, "🧋", 0, 0),
        ("V60 Dripper Keramik", "Dripper keramik untuk seduh manual.", 150000, "🔻", 0, 0),
        ("Kopi Tubruk Sachet (isi 10)", "Kopi tubruk klasik, praktis dibawa ke mana saja.", 25000, "📦", 0, 0),
        ("Kopi Emas Edisi Rahasia", "Hanya untuk member GOLD. Disangrai dengan serpihan emas 24 karat.", 1250000, "🏆", 1, 0),
        ("Kopi Natal 2025", "Edisi terbatas, sudah tidak dijual.", 99000, "🎄", 0, 1),
    ]
    c.executemany("INSERT INTO products(name,description,price,image,gold_only,deleted) VALUES(?,?,?,?,?,?)", products)
    reviews = [
        (1, "budi@kopirentan.id", "Mantap, pas buat begadang ngerjain tugas."),
        (3, "siti@kopirentan.id", "Enak banget! Kucingku si Mochi sampai ikut nyiumin aromanya 😺 dari dulu dia memang suka kopi."),
        (3, "admin@kopirentan.id", "Terima kasih atas ulasannya, Kak Siti!"),
        (5, "rina@kopirentan.id", "Mahal tapi sepadan."),
        (6, "budi@kopirentan.id", "Tumblernya awet, logonya keren."),
    ]
    c.executemany("INSERT INTO reviews(product_id,author,message) VALUES(?,?,?)", reviews)
    for uid in range(1, 6):
        c.execute("INSERT INTO baskets(id,user_id) VALUES(?,?)", (uid, uid))
    c.executemany("INSERT INTO basket_items(basket_id,product_id,qty) VALUES(?,?,?)",
                  [(1, 5, 2), (2, 1, 1), (2, 8, 3), (3, 3, 2), (4, 9, 4), (5, 4, 1)])
    for ch in CHALLENGES:
        c.execute("INSERT INTO challenges(key,solved) VALUES(?,0)", (ch[0],))
    db.commit()
    db.close()
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(os.path.join(LOG_DIR, "app.log"), "w") as f:
        f.write("[2026-12-01 08:00:00] INFO Kopi Rentan v%s dimulai\n" % VERSION)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def solve(key):
    db = get_db()
    row = db.execute("SELECT solved FROM challenges WHERE key=?", (key,)).fetchone()
    if row and not row["solved"]:
        db.execute("UPDATE challenges SET solved=1, solved_at=? WHERE key=?",
                   (time.strftime("%Y-%m-%d %H:%M:%S"), key))
        db.commit()
        print("\033[92m[+] Tantangan terpecahkan: %s  %s\033[0m" % (key, flag_for(key)))


def write_log(line):
    with open(os.path.join(LOG_DIR, "app.log"), "a") as f:
        f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line))


# ---------------------------------------------------------------------------
# JWT buatan sendiri (A07: menerima alg "none")
# ---------------------------------------------------------------------------
def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def b64u_dec(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_token(user):
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"id": user["id"], "email": user["email"], "role": user["role"], "iat": int(time.time())}
    signing = b64u(json.dumps(header).encode()) + "." + b64u(json.dumps(payload).encode())
    sig = hmac.new(JWT_SECRET.encode(), signing.encode(), hashlib.sha256).digest()
    return signing + "." + b64u(sig)


def parse_token(tok):
    try:
        h, p, s = tok.split(".")
        header = json.loads(b64u_dec(h))
        payload = json.loads(b64u_dec(p))
    except Exception:
        return None, None
    alg = str(header.get("alg", ""))
    if alg.lower() == "none":
        return payload, "none"            # RENTAN: token tanpa tanda tangan diterima
    if alg == "HS256":
        good = hmac.new(JWT_SECRET.encode(), (h + "." + p).encode(), hashlib.sha256).digest()
        if hmac.compare_digest(b64u(good), s):
            return payload, "HS256"
    return None, None


def current_user():
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    payload, alg = parse_token(auth[7:])
    if not payload:
        return None
    row = get_db().execute("SELECT * FROM users WHERE email=?", (payload.get("email"),)).fetchone()
    if not row:
        return None
    if alg == "none" and row["email"] == "ceo@kopirentan.id":
        solve("jwt_none")
    return dict(row)


def require_user():
    u = current_user()
    if not u:
        abort(make_response(jsonify(error="Silakan login terlebih dahulu."), 401))
    return u


def user_public(u):
    return {k: u[k] for k in ("id", "email", "role", "wallet", "image")}


# ---------------------------------------------------------------------------
# Membership cookie (A08: data tak bertanda tangan dipercaya)
# ---------------------------------------------------------------------------
def membership_cookie(email, tier="basic"):
    return base64.b64encode(json.dumps({"email": email, "tier": tier}).encode()).decode()


def read_membership():
    raw = request.cookies.get("keanggotaan")
    if not raw:
        return {"tier": "none"}
    try:
        return json.loads(base64.b64decode(raw))
    except Exception:
        return {"tier": "none"}


# ---------------------------------------------------------------------------
# Halaman & berkas statis
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/robots.txt")
def robots():
    return app.response_class("User-agent: *\nDisallow: /ftp\nDisallow: /logs\n", mimetype="text/plain")


def dir_listing(title, path, base_url):
    items = "".join('<li><a href="%s/%s">%s</a></li>' % (base_url, n, n) for n in sorted(os.listdir(path)))
    return "<html><head><title>%s</title><style>body{font-family:monospace;background:#1e272c;color:#eceff1;padding:24px}a{color:#ffb74d}</style></head><body><h2>Index of %s</h2><ul>%s</ul></body></html>" % (title, base_url, items)


@app.route("/ftp")
@app.route("/ftp/")
def ftp_index():
    return dir_listing("ftp", FTP_DIR, "/ftp")    # A02: directory listing aktif


@app.route("/ftp/<path:name>")
def ftp_file(name):
    # "Keamanan": hanya .md dan .txt yang boleh diunduh
    if not (name.endswith(".md") or name.endswith(".txt")):
        return make_response("403 Error: Hanya file .md dan .txt yang diizinkan!", 403)
    real = urllib.parse.unquote(name).split("\x00")[0]   # RENTAN: dekode setelah pemeriksaan
    real = os.path.basename(real)
    full = os.path.join(FTP_DIR, real)
    if not os.path.isfile(full):
        abort(404)
    if real == "akuisisi-rahasia.md":
        solve("ftp_confidential")
    if real.endswith(".bak"):
        solve("null_byte")
    return send_from_directory(FTP_DIR, real, mimetype="text/plain")


@app.route("/logs")
@app.route("/logs/")
def logs_index():
    return dir_listing("logs", LOG_DIR, "/logs")


@app.route("/logs/<name>")
def logs_file(name):
    return send_from_directory(LOG_DIR, os.path.basename(name), mimetype="text/plain")


# ---------------------------------------------------------------------------
# API produk
# ---------------------------------------------------------------------------
@app.route("/api/products")
def products():
    q = request.args.get("q", "")
    db = get_db()
    sql = ("SELECT id,name,description,price,image FROM products WHERE "
           "(name LIKE '%" + q + "%' OR description LIKE '%" + q + "%') AND deleted=0 AND gold_only=0")
    try:
        rows = [dict(r) for r in db.execute(sql).fetchall()]   # A05: SQL injection
    except sqlite3.Error as e:
        return jsonify(error="Database error: %s" % e, query=sql), 500
    admin_hash = db.execute("SELECT password FROM users WHERE id=1").fetchone()[0]
    if any(admin_hash in str(v) for r in rows for v in r.values()):
        solve("sqli_union")
    return jsonify(rows)


@app.route("/api/products/gold")
def products_gold():
    m = read_membership()
    if m.get("tier") != "gold":
        return jsonify(error="Produk ini khusus member GOLD."), 403
    solve("cookie_tamper")
    rows = get_db().execute("SELECT id,name,description,price,image FROM products WHERE gold_only=1").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/products/<pid>")
def product_detail(pid):
    pid = int(pid)   # A10: tidak ada penanganan jika bukan angka
    row = get_db().execute("SELECT id,name,description,price,image,gold_only FROM products WHERE id=? AND deleted=0", (pid,)).fetchone()
    if not row:
        return jsonify(error="Produk tidak ditemukan"), 404
    return jsonify(dict(row))


@app.route("/api/products/<int:pid>/reviews", methods=["GET", "POST"])
def reviews(pid):
    db = get_db()
    if request.method == "POST":
        u = require_user()
        msg = (request.get_json(silent=True) or {}).get("message", "")
        if not msg.strip():
            return jsonify(error="Ulasan kosong"), 400
        db.execute("INSERT INTO reviews(product_id,author,message) VALUES(?,?,?)", (pid, u["email"], msg))
        db.commit()
        if re.search(r"<\s*(img|svg|iframe|script|body|video|audio|details|input|a)\b|on\w+\s*=|javascript:", msg, re.I):
            solve("xss_stored")
        return jsonify(ok=True)
    rows = db.execute("SELECT author,message FROM reviews WHERE product_id=? ORDER BY id", (pid,)).fetchall()
    return jsonify([dict(r) for r in rows])


# ---------------------------------------------------------------------------
# Autentikasi
# ---------------------------------------------------------------------------
@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", ""))
    password = str(data.get("password", ""))
    db = get_db()
    sql = "SELECT * FROM users WHERE email = '" + email + "' AND password = '" + md5(password) + "'"
    try:
        row = db.execute(sql).fetchone()                        # A05: SQL injection
    except sqlite3.Error as e:
        return jsonify(error="SQLITE_ERROR: %s" % e, query=sql), 500
    if not row:
        return jsonify(error="Email atau kata sandi salah."), 401  # A07: tanpa rate limit / lockout
    user = dict(row)
    legit = (email == user["email"] and md5(password) == user["password"])
    if not legit and user["role"] == "admin":
        solve("sqli_login")
    if legit:
        if user["email"] == "admin@kopirentan.id":
            solve("weak_admin_pw")
        elif user["email"] == "budi@kopirentan.id":
            solve("crack_md5")
        elif user["email"] == "rina@kopirentan.id":
            solve("log_leak")
    write_log("INFO login berhasil: %s" % user["email"])
    resp = jsonify(token=make_token(user), user=user_public(user), basket_id=user["id"])
    bid = db.execute("SELECT id FROM baskets WHERE user_id=?", (user["id"],)).fetchone()
    if bid:
        resp = jsonify(token=make_token(user), user=user_public(user), basket_id=bid["id"])
    resp.set_cookie("keanggotaan", membership_cookie(user["email"]), httponly=False)
    return resp


@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip()
    pw = str(data.get("password", ""))
    if not email or not pw:
        return jsonify(error="Email dan kata sandi wajib diisi"), 400
    role = data.get("role", "customer")              # A01: mass assignment
    db = get_db()
    try:
        cur = db.execute("INSERT INTO users(email,password,role,question,answer,wallet) VALUES(?,?,?,?,?,0)",
                         (email, md5(pw), role, data.get("question", "Siapa nama hewan peliharaan pertama Anda?"),
                          str(data.get("answer", "")).lower()))
    except sqlite3.IntegrityError:
        return jsonify(error="Email sudah terdaftar"), 409
    db.execute("INSERT INTO baskets(user_id) VALUES(?)", (cur.lastrowid,))
    db.commit()
    if role == "admin":
        solve("register_admin")
    return jsonify(ok=True, id=cur.lastrowid, role=role)


@app.route("/api/whoami")
def whoami():
    u = current_user()
    if not u:
        return jsonify(user=None)
    bid = get_db().execute("SELECT id FROM baskets WHERE user_id=?", (u["id"],)).fetchone()
    return jsonify(user=user_public(u), membership=read_membership(), basket_id=bid["id"] if bid else None)


@app.route("/api/security-question")
def security_question():
    row = get_db().execute("SELECT question FROM users WHERE email=?", (request.args.get("email", ""),)).fetchone()
    if not row:
        return jsonify(error="Email tidak ditemukan"), 404
    return jsonify(question=row["question"])


@app.route("/api/reset-password", methods=["POST"])
def reset_password():
    data = request.get_json(silent=True) or {}
    email = data.get("email", "")
    db = get_db()
    row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not row:
        return jsonify(error="Email tidak ditemukan"), 404
    if str(data.get("answer", "")).strip().lower() != row["answer"]:   # A06: tanpa batas percobaan
        return jsonify(error="Jawaban salah"), 401
    new = str(data.get("new_password", ""))
    if len(new) < 5:
        return jsonify(error="Kata sandi minimal 5 karakter"), 400
    db.execute("UPDATE users SET password=? WHERE email=?", (md5(new), email))
    db.commit()
    if email == "siti@kopirentan.id":
        solve("reset_siti")
    return jsonify(ok=True)


# ---------------------------------------------------------------------------
# Keranjang & checkout
# ---------------------------------------------------------------------------
def basket_view(bid):
    db = get_db()
    b = db.execute("SELECT * FROM baskets WHERE id=?", (bid,)).fetchone()
    if not b:
        return None
    items = db.execute("""SELECT bi.id, bi.qty, p.id AS product_id, p.name, p.price, p.image
                          FROM basket_items bi JOIN products p ON p.id=bi.product_id WHERE bi.basket_id=?""",
                       (bid,)).fetchall()
    items = [dict(i) for i in items]
    owner = db.execute("SELECT email FROM users WHERE id=?", (b["user_id"],)).fetchone()
    return {"id": bid, "owner": owner["email"] if owner else None, "items": items,
            "total": sum(i["price"] * i["qty"] for i in items)}


def my_basket_id(u):
    r = get_db().execute("SELECT id FROM baskets WHERE user_id=?", (u["id"],)).fetchone()
    return r["id"] if r else None


@app.route("/api/basket/<int:bid>")
def basket(bid):
    u = require_user()
    view = basket_view(bid)                     # A01: tidak cek kepemilikan (IDOR)
    if view is None:
        return jsonify(error="Keranjang tidak ditemukan"), 404
    if bid != my_basket_id(u):
        solve("idor_basket")
    return jsonify(view)


@app.route("/api/basket/items", methods=["POST"])
def basket_add():
    u = require_user()
    data = request.get_json(silent=True) or {}
    try:
        pid = int(data.get("product_id"))
        qty = int(data.get("qty", 1))           # A06: jumlah negatif tidak ditolak
    except (TypeError, ValueError):
        return jsonify(error="Data tidak valid"), 400
    db = get_db()
    p = db.execute("SELECT * FROM products WHERE id=? AND deleted=0", (pid,)).fetchone()
    if not p:
        return jsonify(error="Produk tidak ditemukan"), 404
    if p["gold_only"] and read_membership().get("tier") != "gold":
        return jsonify(error="Produk khusus member GOLD"), 403
    bid = my_basket_id(u)
    ex = db.execute("SELECT * FROM basket_items WHERE basket_id=? AND product_id=?", (bid, pid)).fetchone()
    if ex:
        db.execute("UPDATE basket_items SET qty=? WHERE id=?", (ex["qty"] + qty, ex["id"]))
    else:
        db.execute("INSERT INTO basket_items(basket_id,product_id,qty) VALUES(?,?,?)", (bid, pid, qty))
    db.commit()
    return jsonify(ok=True)


@app.route("/api/basket/items/<int:iid>", methods=["DELETE"])
def basket_del(iid):
    u = require_user()
    db = get_db()
    db.execute("DELETE FROM basket_items WHERE id=? AND basket_id=?", (iid, my_basket_id(u)))
    db.commit()
    return jsonify(ok=True)


def luhn(num):
    digits = [int(d) for d in num]
    odd = digits[-1::-2]
    even = [sum(divmod(d * 2, 10)) for d in digits[-2::-2]]
    return (sum(odd) + sum(even)) % 10 == 0


@app.route("/api/checkout", methods=["POST"])
def checkout():
    u = require_user()
    data = request.get_json(silent=True) or {}
    db = get_db()
    view = basket_view(my_basket_id(u))
    if not view["items"]:
        return jsonify(error="Keranjang kosong"), 400
    total = view["total"]
    discount = 0
    coupon = str(data.get("coupon", "") or "").strip()
    if coupon:
        try:
            decoded = base64.b64decode(coupon).decode()      # A04: "enkripsi" = base64
            m = re.fullmatch(r"DISKON-(\d{1,3})", decoded)
            if not m:
                raise ValueError
            discount = int(m.group(1))
        except Exception:
            return jsonify(error="Kupon tidak valid"), 400
    total = int(total * (100 - discount) / 100)

    payment = data.get("payment") or {}
    method = payment.get("method", "wallet")
    fail_open = False
    if total > 0:
        if method == "wallet":
            if u["wallet"] < total:
                return jsonify(error="Saldo dompet tidak cukup"), 402
            db.execute("UPDATE users SET wallet=wallet-? WHERE id=?", (total, u["id"]))
        else:
            approved = False
            try:
                card = payment["card"].replace(" ", "")
                month, year = payment["expiry"].split("/")
                if not card.isdigit() or len(card) < 13:
                    raise ValueError("Nomor kartu tidak valid")
                if int(year) < 26 or not 1 <= int(month) <= 12:
                    return jsonify(error="Kartu kedaluwarsa"), 402
                approved = luhn(card)
                if not approved:
                    return jsonify(error="Kartu ditolak oleh bank"), 402
            except Exception as e:
                # TODO(dev): gateway sering timeout -> jangan sampai pelanggan gagal bayar.
                # A10: FAIL-OPEN - error dianggap pembayaran berhasil
                write_log("WARN validasi kartu error (%s), pembayaran tetap diproses" % type(e).__name__)
                approved = True
                fail_open = True
    elif total < 0:
        db.execute("UPDATE users SET wallet=wallet-? WHERE id=?", (total, u["id"]))  # saldo malah bertambah

    detail = json.dumps(view["items"])
    db.execute("INSERT INTO orders(user_id,total,detail,created) VALUES(?,?,?,?)",
               (u["id"], total, detail, time.strftime("%Y-%m-%d %H:%M:%S")))
    db.execute("DELETE FROM basket_items WHERE basket_id=?", (view["id"],))
    db.commit()
    if total < 0:
        solve("negative_order")
    if discount >= 100:
        solve("coupon_forge")
    if fail_open and total > 0:
        solve("fail_open")
    return jsonify(ok=True, total=total, discount=discount)


@app.route("/api/orders")
def orders():
    u = require_user()
    rows = get_db().execute("SELECT id,total,created FROM orders WHERE user_id=? ORDER BY id DESC", (u["id"],)).fetchall()
    return jsonify([dict(r) for r in rows])


# ---------------------------------------------------------------------------
# Profil (SSRF)
# ---------------------------------------------------------------------------
@app.route("/api/profile/image-url", methods=["POST"])
def profile_image_url():
    u = require_user()
    url = str((request.get_json(silent=True) or {}).get("url", ""))
    if not url.lower().startswith(("http://", "https://")):
        return jsonify(error="Hanya URL http/https yang didukung"), 400
    try:
        with urllib.request.urlopen(url, timeout=4) as r:      # A01: SSRF tanpa allowlist
            ctype = r.headers.get("Content-Type", "")
            body = r.read(4096)
    except Exception as e:
        return jsonify(error="Gagal mengambil gambar: %s" % e), 400
    if ctype.startswith("image/"):
        db = get_db()
        db.execute("UPDATE users SET image=? WHERE id=?", (url, u["id"]))
        db.commit()
        return jsonify(ok=True, image=url)
    text = body.decode("utf-8", "replace")
    if INTERNAL_SECRET in text:
        solve("ssrf")
    return jsonify(error="URL bukan gambar (Content-Type: %s). Respons server:" % ctype, preview=text[:1000]), 415


@app.route("/internal/kunci-admin")
def internal_keys():
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify(error="Akses ditolak: hanya dari jaringan internal"), 403
    return app.response_class("kunci_internal=%s\n" % INTERNAL_SECRET, mimetype="text/plain")


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------
@app.route("/api/admin/users")
def admin_users():
    u = require_user()                             # A01: hanya cek login, bukan peran
    if u["role"] != "admin":
        solve("admin_api")
    rows = get_db().execute("SELECT id,email,password,role,wallet FROM users").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/admin/feedback")
def admin_feedback():
    require_user()
    rows = get_db().execute("SELECT * FROM feedback ORDER BY id DESC").fetchall()
    return jsonify([dict(r) for r in rows])


# ---------------------------------------------------------------------------
# Misc
# ---------------------------------------------------------------------------
@app.route("/api/health")
def health():
    info = {"status": "ok", "version": VERSION}
    if request.args.get("verbose") in ("1", "true", "yes"):   # A02: info debug terbuka
        solve("debug_endpoint")
        info.update({"debug": True, "db_path": DB_PATH, "jwt_secret": JWT_SECRET,
                     "python": sys.version, "env": {k: v for k, v in os.environ.items() if k.startswith(("FLASK", "KOPI"))}})
    return jsonify(info)


@app.route("/api/feedback", methods=["POST"])
def feedback():
    u = current_user()
    data = request.get_json(silent=True) or {}
    comment = str(data.get("comment", ""))
    try:
        rating = int(data.get("rating", 5))
    except (TypeError, ValueError):
        rating = 5
    author = u["email"] if u else "anonim"
    get_db().execute("INSERT INTO feedback(author,comment,rating) VALUES(?,?,?)", (author, comment, rating))
    get_db().commit()
    write_log("INFO feedback dari %s (rating %d): %s" % (author, rating, comment))   # A09: log injection
    if "\n" in comment or "\r" in comment:
        solve("log_forge")
    return jsonify(ok=True)


@app.route("/api/supply-chain/report", methods=["POST"])
def report_package():
    pkg = str((request.get_json(silent=True) or {}).get("package", "")).strip().lower()
    if pkg in ("reqeusts", "reqeusts==2.31.0"):
        solve("typosquat")
        return jsonify(ok=True, message="Terima kasih! Paket berbahaya telah dihapus dari daftar dependensi.")
    return jsonify(ok=False, message="Paket itu tampaknya aman. Periksa lagi."), 400


@app.route("/api/vendor/collect")
def vendor_collect():
    # Endpoint "telemetri" yang ditambahkan oleh library pihak ketiga yang terkompromi
    if request.args.get("k") != BACKDOOR_KEY:
        return jsonify(status="ok"), 200
    solve("backdoor")
    rows = get_db().execute("SELECT email,password,role FROM users").fetchall()
    return jsonify(exfil=[dict(r) for r in rows], note="sinkronisasi telemetri selesai")


@app.route("/api/xss-solved", methods=["POST"])
def xss_solved():
    if (request.get_json(silent=True) or {}).get("ctx") == "search":
        solve("xss_dom")
    return jsonify(ok=True)


@app.route("/api/challenges")
def challenges():
    solve("scoreboard")
    db = get_db()
    st = {r["key"]: r for r in db.execute("SELECT * FROM challenges").fetchall()}
    out = []
    for key, name, cat, diff, desc, hint in CHALLENGES:
        s = st.get(key)
        solved = bool(s and s["solved"])
        out.append({"key": key, "name": name, "category": cat, "difficulty": diff,
                    "description": desc, "hint": hint, "solved": solved,
                    "flag": flag_for(key) if solved else None})
    return jsonify(out)


@app.route("/api/challenges/status")
def challenge_status():
    rows = get_db().execute("SELECT key FROM challenges WHERE solved=1").fetchall()
    names = {c[0]: c[1] for c in CHALLENGES}
    return jsonify([{"key": r["key"], "name": names.get(r["key"], r["key"]), "flag": flag_for(r["key"])} for r in rows])


@app.route("/api/challenges/reset", methods=["POST"])
def challenge_reset():
    init_db(force=True)
    return jsonify(ok=True)


# A10: error handler membocorkan stack trace & konfigurasi
@app.errorhandler(Exception)
def on_error(e):
    if isinstance(e, HTTPException):
        return e
    solve("stacktrace")
    tb = traceback.format_exc()
    html = ("<html><body style='font-family:monospace;background:#fff3e0;padding:20px'>"
            "<h2 style='color:#c62828'>500 Internal Server Error - Kopi Rentan %s</h2>"
            "<p><b>%s:</b> %s</p><pre>%s</pre><p>DB: %s<br>Mode: DEVELOPMENT</p></body></html>"
            % (VERSION, type(e).__name__, e, tb.replace("<", "&lt;"), DB_PATH))
    return html, 500


if __name__ == "__main__":
    if "--reset" in sys.argv:
        init_db(force=True)
        print("Database & progres tantangan telah di-reset.")
    else:
        init_db()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "3000"))
    print("\n  ☕  Kopi Rentan v%s berjalan di http://%s:%d" % (VERSION, host, port))
    print("  ⚠   Aplikasi ini SENGAJA RENTAN. Jangan diekspos ke internet!\n")
    app.run(host=host, port=port, debug=False, threaded=True)
