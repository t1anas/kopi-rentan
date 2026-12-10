/* Kopi Rentan - frontend SPA sederhana (sengaja rentan, untuk latihan) */
(function () {
  "use strict";

  const $ = (s, r = document) => r.querySelector(s);
  const view = $("#view");
  const rupiah = (n) => (n < 0 ? "-" : "") + "Rp " + Math.abs(n).toLocaleString("id-ID");
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // ---------------- state ----------------
  const state = {
    get token() { return localStorage.getItem("token"); },
    set token(v) { v ? localStorage.setItem("token", v) : localStorage.removeItem("token"); },
    user: null,
  };

  async function api(path, opts = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    if (state.token) headers.Authorization = "Bearer " + state.token;
    const res = await fetch(path, Object.assign({}, opts, { headers }));
    let data;
    const txt = await res.text();
    try { data = JSON.parse(txt); } catch { data = { error: txt }; }
    if (!res.ok) { const e = new Error(data.error || "Terjadi kesalahan"); e.data = data; e.status = res.status; throw e; }
    return data;
  }

  async function refreshUser() {
    try {
      const r = await api("/api/whoami");
      state.user = r.user;
      if (r.basket_id) sessionStorage.setItem("bid", r.basket_id);
    } catch { state.user = null; }
    renderAccountMenu();
    updateBasketCount();
  }

  async function updateBasketCount() {
    const el = $("#basketCount");
    if (!state.user) { el.textContent = "0"; return; }
    try {
      const b = await api("/api/basket/" + sessionStorage.getItem("bid"));
      el.textContent = b.items.reduce((a, i) => a + i.qty, 0);
    } catch { el.textContent = "0"; }
  }

  // ---------------- UI helpers ----------------
  function toast(html, type = "", ms = 9000) {
    const t = document.createElement("div");
    t.className = "toast " + type;
    t.innerHTML = '<span class="ms">' + (type === "info" ? "ℹ️" : "🏆") + "</span><div>" + html + '</div><button aria-label="Tutup"><span class="ms">✕</span></button>';
    t.querySelector("button").onclick = () => t.remove();
    $("#toasts").appendChild(t);
    if (ms) setTimeout(() => t.remove(), ms);
  }

  function openModal(html) { $("#modalCard").innerHTML = html; $("#modal").classList.add("open"); }
  function closeModal() { $("#modal").classList.remove("open"); }
  $("#modal").addEventListener("click", (e) => { if (e.target.id === "modal") closeModal(); });

  function toggleNav(open) {
    $("#sidenav").classList.toggle("open", open);
    $("#scrim").classList.toggle("open", open);
  }
  $("#menuBtn").onclick = () => toggleNav(true);
  $("#scrim").onclick = () => toggleNav(false);
  $("#sidenav").addEventListener("click", (e) => { if (e.target.closest("a")) toggleNav(false); });

  $("#accountBtn").onclick = (e) => { e.stopPropagation(); $("#accountMenu").classList.toggle("open"); };
  document.addEventListener("click", () => $("#accountMenu").classList.remove("open"));

  function renderAccountMenu() {
    const m = $("#accountMenu");
    if (state.user) {
      m.innerHTML = '<div class="who">' + esc(state.user.email) + "</div>" +
        '<a href="#/profil"><span class="ms">👤</span>Profil Saya</a>' +
        '<button id="logoutBtn"><span class="ms">🚪</span>Keluar</button>';
      $("#logoutBtn").onclick = () => { state.token = null; sessionStorage.removeItem("bid"); document.cookie = "keanggotaan=; Max-Age=0; path=/"; state.user = null; renderAccountMenu(); updateBasketCount(); location.hash = "#/"; };
    } else {
      m.innerHTML = '<a href="#/login"><span class="ms">🔑</span>Masuk</a><a href="#/daftar"><span class="ms">➕</span>Daftar</a>';
    }
  }

  // XSS detector (untuk tantangan) - membungkus alert()
  const _alert = window.alert.bind(window);
  window.alert = function (msg) {
    if (location.hash.startsWith("#/cari")) fetch("/api/xss-solved", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ctx: "search" }) });
    return _alert(msg);
  };

  // Notifikasi tantangan terpecahkan
  let known = null;
  async function pollChallenges() {
    try {
      const r = await fetch("/api/challenges/status").then((x) => x.json());
      const keys = new Set(r.map((c) => c.key));
      if (known) {
        r.filter((c) => !known.has(c.key)).forEach((c) => toast("Tantangan terpecahkan: <b>" + esc(c.name) + "</b><br>Flag: <code>" + esc(c.flag) + "</code>", "", 20000));
      }
      known = keys;
    } catch {}
  }
  setInterval(pollChallenges, 2500);

  // ---------------- halaman ----------------
  function productCard(p) {
    return '<div class="card"><div class="prod-img" data-open="' + p.id + '">' + esc(p.image) + "</div>" +
      '<div class="prod-body"><div class="prod-name" data-open="' + p.id + '">' + esc(p.name) + "</div>" +
      '<div class="muted" style="font-size:14px">' + esc(p.description) + "</div>" +
      '<div class="price">' + rupiah(p.price) + "</div>" +
      '<button class="btn" data-add="' + p.id + '"><span class="ms">🛒</span>Tambah ke Keranjang</button></div></div>';
  }

  function bindProducts(root) {
    root.querySelectorAll("[data-open]").forEach((el) => el.onclick = () => openProduct(el.dataset.open));
    root.querySelectorAll("[data-add]").forEach((el) => el.onclick = () => addToBasket(el.dataset.add));
  }

  async function addToBasket(pid) {
    if (!state.user) { toast("Silakan login terlebih dahulu.", "info", 4000); location.hash = "#/login"; return; }
    try {
      await api("/api/basket/items", { method: "POST", body: JSON.stringify({ product_id: Number(pid), qty: 1 }) });
      toast("Ditambahkan ke keranjang.", "info", 2500);
      updateBasketCount();
    } catch (e) { toast(esc(e.message), "info", 4000); }
  }

  async function openProduct(id) {
    try {
      const p = await api("/api/products/" + id);
      const reviews = await api("/api/products/" + id + "/reviews");
      // Ulasan ditampilkan apa adanya ("biar emoji & format tetap tampil")
      const list = reviews.map((r) => '<div class="review"><div class="by">' + esc(r.author) + "</div><div>" + r.message + "</div></div>").join("") || '<p class="muted">Belum ada ulasan.</p>';
      openModal('<div class="prod-img">' + esc(p.image) + '</div><div class="modal-inner"><h2 style="margin:0 0 6px;font-weight:500">' + esc(p.name) + '</h2><p class="muted">' + esc(p.description) + '</p><p class="price">' + rupiah(p.price) + "</p>" +
        "<h3 style=\"font-weight:500\">Ulasan</h3>" + list +
        (state.user ? '<label>Tulis ulasan</label><textarea id="revText" rows="3" maxlength="500"></textarea><div class="row" style="margin-top:10px"><button class="btn" id="revSend">Kirim Ulasan</button><button class="btn ghost" id="mClose">Tutup</button></div>'
          : '<p class="muted"><a href="#/login">Login</a> untuk menulis ulasan.</p><button class="btn ghost" id="mClose">Tutup</button>') + "</div>");
      $("#mClose").onclick = closeModal;
      const send = $("#revSend");
      if (send) send.onclick = async () => {
        try { await api("/api/products/" + id + "/reviews", { method: "POST", body: JSON.stringify({ message: $("#revText").value }) }); openProduct(id); }
        catch (e) { toast(esc(e.message), "info"); }
      };
    } catch (e) { toast(esc(e.message), "info"); }
  }

  async function pageHome() {
    view.innerHTML = '<div class="hero"><div class="big">☕</div><div><h1 style="margin:0">Semua Produk</h1><p>Kopi nusantara terbaik, dikirim dengan keamanan… yang kami usahakan.</p></div></div><div class="grid" id="grid"><p class="muted">Memuat…</p></div>';
    const rows = await api("/api/products");
    $("#grid").innerHTML = rows.map(productCard).join("");
    bindProducts($("#grid"));
  }

  async function pageSearch(params) {
    const q = params.get("q") || "";
    // Menampilkan kata kunci pencarian
    view.innerHTML = '<h1>Hasil pencarian untuk: <span id="term">' + q + '</span></h1><div class="grid" id="grid"><p class="muted">Mencari…</p></div>';
    try {
      const rows = await api("/api/products?q=" + encodeURIComponent(q));
      $("#grid").innerHTML = rows.length ? rows.map(productCard).join("") : '<p class="muted">Tidak ada produk yang cocok.</p>';
      bindProducts($("#grid"));
    } catch (e) {
      $("#grid").innerHTML = '<pre class="err">' + esc(e.message) + "</pre>";
    }
  }

  function pageLogin() {
    view.innerHTML = '<div class="panel"><h1>Masuk</h1><form id="f"><label>Email</label><input id="email" autocomplete="username"><label>Kata Sandi</label><input id="pw" type="password" autocomplete="current-password">' +
      '<div class="row" style="margin-top:18px"><button class="btn"><span class="ms">🔑</span>Masuk</button><a href="#/lupa-sandi">Lupa kata sandi?</a></div><div class="err" id="err"></div></form>' +
      '<p class="muted" style="margin-top:20px">Belum punya akun? <a href="#/daftar">Daftar sekarang</a></p></div>';
    $("#f").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const r = await api("/api/login", { method: "POST", body: JSON.stringify({ email: $("#email").value, password: $("#pw").value }) });
        state.token = r.token;
        sessionStorage.setItem("bid", r.basket_id);
        await refreshUser();
        location.hash = "#/";
      } catch (er) { $("#err").textContent = er.message; }
    };
  }

  function pageRegister() {
    view.innerHTML = '<div class="panel"><h1>Daftar Akun</h1><form id="f"><label>Email</label><input id="email" type="email" required><label>Kata Sandi</label><input id="pw" type="password" required minlength="5">' +
      '<label>Pertanyaan keamanan</label><select id="q"><option>Siapa nama hewan peliharaan pertama Anda?</option><option>Di kota mana Anda lahir?</option></select><label>Jawaban</label><input id="ans" required>' +
      '<div class="row" style="margin-top:18px"><button class="btn">Daftar</button></div><div class="err" id="err"></div></form></div>';
    $("#f").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await api("/api/register", { method: "POST", body: JSON.stringify({ email: $("#email").value, password: $("#pw").value, question: $("#q").value, answer: $("#ans").value }) });
        toast("Registrasi berhasil, silakan login.", "info", 4000);
        location.hash = "#/login";
      } catch (er) { $("#err").textContent = er.message; }
    };
  }

  function pageForgot() {
    view.innerHTML = '<div class="panel"><h1>Lupa Kata Sandi</h1><form id="f"><label>Email</label><input id="email" required><div id="qbox"></div>' +
      '<div class="row" style="margin-top:18px"><button class="btn" id="go">Lanjut</button></div><div class="err" id="err"></div><div class="okmsg" id="ok"></div></form></div>';
    let step = 1;
    $("#f").onsubmit = async (e) => {
      e.preventDefault(); $("#err").textContent = "";
      try {
        if (step === 1) {
          const r = await api("/api/security-question?email=" + encodeURIComponent($("#email").value));
          $("#qbox").innerHTML = "<label>" + esc(r.question) + '</label><input id="ans" required><label>Kata sandi baru</label><input id="npw" type="password" required minlength="5">';
          $("#go").textContent = "Ubah Kata Sandi"; step = 2;
        } else {
          await api("/api/reset-password", { method: "POST", body: JSON.stringify({ email: $("#email").value, answer: $("#ans").value, new_password: $("#npw").value }) });
          $("#ok").textContent = "Kata sandi berhasil diubah. Silakan login.";
        }
      } catch (er) { $("#err").textContent = er.message; }
    };
  }

  async function pageBasket() {
    if (!state.user) { location.hash = "#/login"; return; }
    const bid = sessionStorage.getItem("bid");
    view.innerHTML = '<div class="panel wide"><h1>Keranjang Belanja</h1><div id="b">Memuat…</div></div>';
    let b;
    try { b = await api("/api/basket/" + bid); }
    catch (e) { $("#b").innerHTML = '<p class="err">' + esc(e.message) + "</p>"; return; }
    const rows = b.items.map((i) => "<tr><td>" + esc(i.image) + " " + esc(i.name) + "</td><td>" + i.qty + "</td><td>" + rupiah(i.price) + "</td><td>" + rupiah(i.price * i.qty) +
      '</td><td><button class="btn small danger" data-del="' + i.id + '" aria-label="Hapus"><span class="ms">🗑️</span></button></td></tr>').join("");
    $("#b").innerHTML = '<p class="muted">Keranjang milik: ' + esc(b.owner) + "</p>" +
      (b.items.length ? "<div style=\"overflow-x:auto\"><table><tr><th>Produk</th><th>Jumlah</th><th>Harga</th><th>Subtotal</th><th></th></tr>" + rows + "</table></div>" +
        '<h2 style="font-weight:400">Total: <span class="price">' + rupiah(b.total) + "</span></h2>" +
        '<div style="background:#3e2f22;border-radius:4px;padding:10px 12px;margin:10px 0">🎁 Promo bulan ini: pakai kupon <code>RElTS09OLTEw</code> untuk diskon 10%!</div>' +
        '<h3 style="font-weight:500">Pembayaran</h3><form id="pay"><label>Kupon (opsional)</label><input id="coupon">' +
        '<label>Metode</label><select id="method"><option value="wallet">Dompet Kopi (saldo ' + rupiah(state.user.wallet) + ')</option><option value="card">Kartu Kredit</option></select>' +
        '<div id="cardBox" style="display:none"><label>Nomor kartu</label><input id="card" inputmode="numeric" pattern="[0-9 ]{13,19}" placeholder="4111 1111 1111 1111"><label>Kedaluwarsa (MM/YY)</label><input id="exp" pattern="(0[1-9]|1[0-2])/[0-9]{2}" placeholder="12/28"></div>' +
        '<div class="row" style="margin-top:18px"><button class="btn"><span class="ms">💳</span>Bayar Sekarang</button></div><div class="err" id="err"></div></form>'
        : '<p class="muted">Keranjang masih kosong. <a href="#/">Belanja dulu yuk.</a></p>');
    view.querySelectorAll("[data-del]").forEach((el) => el.onclick = async () => { await api("/api/basket/items/" + el.dataset.del, { method: "DELETE" }); pageBasket(); updateBasketCount(); });
    const pay = $("#pay");
    if (!pay) return;
    $("#method").onchange = () => {
      const card = $("#method").value === "card";
      $("#cardBox").style.display = card ? "" : "none";
      $("#card").required = card; $("#exp").required = card;
    };
    pay.onsubmit = async (e) => {
      e.preventDefault();
      const method = $("#method").value;
      const payment = method === "card" ? { method, card: $("#card").value, expiry: $("#exp").value } : { method };
      try {
        const r = await api("/api/checkout", { method: "POST", body: JSON.stringify({ coupon: $("#coupon").value, payment }) });
        await refreshUser();
        view.innerHTML = '<div class="panel" style="text-align:center"><div style="font-size:64px">✅</div><h1>Terima kasih!</h1><p>Pesanan Anda sedang diproses.</p><p>Total dibayar: <b>' + rupiah(r.total) + '</b></p><a class="btn" href="#/">Lanjut belanja</a></div>';
      } catch (er) { $("#err").textContent = er.message; }
    };
  }

  async function pageProfile() {
    if (!state.user) { location.hash = "#/login"; return; }
    const who = await api("/api/whoami");
    const u = who.user, m = who.membership || {};
    let orders = [];
    try { orders = await api("/api/orders"); } catch {}
    view.innerHTML = '<div class="panel wide"><h1>Profil Saya</h1><div class="row" style="gap:20px;align-items:flex-start">' +
      '<div style="width:120px;height:120px;border-radius:50%;background:#3e2723 center/cover no-repeat;display:flex;align-items:center;justify-content:center;font-size:48px" id="avatar">' + (u.image ? "" : "👤") + "</div>" +
      '<div style="flex:1;min-width:220px"><p><b>' + esc(u.email) + '</b></p><p class="muted">Peran: ' + esc(u.role) + " · Saldo dompet: " + rupiah(u.wallet) + "</p>" +
      '<p>Keanggotaan: <b style="text-transform:uppercase">' + esc(m.tier || "-") + '</b> <button class="btn small ghost" disabled title="Fitur pembayaran upgrade sedang maintenance">Upgrade ke GOLD · Rp 999.999</button></p></div></div>' +
      '<label>Ganti foto profil dari URL gambar</label><div class="row"><input id="imgUrl" placeholder="https://contoh.com/foto.png" style="flex:1;min-width:200px"><button class="btn" id="imgBtn">Simpan</button></div><div class="err" id="imgErr"></div>' +
      '<h3 style="font-weight:500;margin-top:28px">Produk Eksklusif GOLD</h3><div id="gold" class="muted">Memuat…</div>' +
      '<h3 style="font-weight:500;margin-top:28px">Riwayat Pesanan</h3>' +
      (orders.length ? "<table><tr><th>#</th><th>Tanggal</th><th>Total</th></tr>" + orders.map((o) => "<tr><td>" + o.id + "</td><td>" + esc(o.created) + "</td><td>" + rupiah(o.total) + "</td></tr>").join("") + "</table>" : '<p class="muted">Belum ada pesanan.</p>') + "</div>";
    if (u.image) $("#avatar").style.backgroundImage = "url('" + encodeURI(u.image) + "')";
    $("#imgBtn").onclick = async () => {
      $("#imgErr").textContent = "";
      try { await api("/api/profile/image-url", { method: "POST", body: JSON.stringify({ url: $("#imgUrl").value }) }); await refreshUser(); pageProfile(); }
      catch (e) { $("#imgErr").textContent = e.message + (e.data && e.data.preview ? "\n\n" + e.data.preview : ""); }
    };
    try {
      const g = await api("/api/products/gold");
      $("#gold").className = "grid"; $("#gold").innerHTML = g.map(productCard).join(""); bindProducts($("#gold"));
    } catch (e) { $("#gold").textContent = "🔒 " + e.message; }
  }

  function pageContact() {
    view.innerHTML = '<div class="panel"><h1>Kritik &amp; Saran</h1><form id="f"><label>Penulis</label><input disabled value="' + esc(state.user ? state.user.email : "anonim") + '">' +
      '<label>Komentar</label><textarea id="c" rows="4" required maxlength="300"></textarea><label>Rating</label><select id="r"><option>5</option><option>4</option><option>3</option><option>2</option><option>1</option></select>' +
      '<div class="row" style="margin-top:18px"><button class="btn">Kirim</button></div><div class="okmsg" id="ok"></div></form></div>';
    $("#f").onsubmit = async (e) => {
      e.preventDefault();
      await api("/api/feedback", { method: "POST", body: JSON.stringify({ comment: $("#c").value, rating: Number($("#r").value) }) });
      $("#ok").textContent = "Terima kasih atas masukannya!"; $("#c").value = "";
    };
  }

  function pageAbout() {
    view.innerHTML = '<div class="panel wide"><h1>Tentang Kami</h1><p>Kopi Rentan berdiri sejak 2019 di Jakarta dengan misi sederhana: menyajikan kopi nusantara terbaik untuk semua orang. ' +
      'Kami bekerja sama langsung dengan petani di Gayo, Toraja, dan Kintamani.</p>' +
      '<p>Dokumen publik, katalog, dan pengumuman dapat diunduh di <a href="/ftp/pengumuman.md" target="_blank">server berkas kami</a>.</p>' +
      '<h3 style="font-weight:500">Program Bug Bounty: Laporkan Dependensi Berbahaya</h3><p class="muted">Menemukan paket pihak ketiga yang mencurigakan di sistem kami? Laporkan namanya di sini.</p>' +
      '<form id="rep" class="row"><input id="pkg" placeholder="nama-paket" style="flex:1;min-width:200px"><button class="btn">Laporkan</button></form><div id="repMsg" class="muted" style="margin-top:8px"></div></div>';
    $("#rep").onsubmit = async (e) => {
      e.preventDefault();
      try { const r = await api("/api/supply-chain/report", { method: "POST", body: JSON.stringify({ package: $("#pkg").value }) }); $("#repMsg").textContent = r.message; }
      catch (er) { $("#repMsg").textContent = (er.data && er.data.message) || er.message; }
    };
  }

  // Halaman administrasi (tidak ditautkan di menu)
  async function pageAdmin() {
    view.innerHTML = '<div class="panel wide"><h1>Administrasi</h1><div id="a">Memuat…</div></div>';
    try {
      const users = await api("/api/admin/users");
      const fb = await api("/api/admin/feedback");
      $("#a").innerHTML = '<h3 style="font-weight:500">Pengguna Terdaftar</h3><div style="overflow-x:auto"><table><tr><th>ID</th><th>Email</th><th>Peran</th><th>Saldo</th></tr>' +
        users.map((u) => "<tr><td>" + u.id + "</td><td>" + esc(u.email) + "</td><td>" + esc(u.role) + "</td><td>" + rupiah(u.wallet) + "</td></tr>").join("") + "</table></div>" +
        '<h3 style="font-weight:500">Kritik &amp; Saran</h3>' + (fb.length ? "<table><tr><th>Dari</th><th>Komentar</th><th>Rating</th></tr>" + fb.map((f) => "<tr><td>" + esc(f.author) + "</td><td>" + esc(f.comment) + "</td><td>" + f.rating + "</td></tr>").join("") + "</table>" : '<p class="muted">Belum ada.</p>');
    } catch (e) { $("#a").innerHTML = '<p class="err">' + esc(e.message) + "</p>"; }
  }

  // Papan skor (tidak ditautkan di menu)
  let scoreFilter = "Semua";
  async function pageScoreboard() {
    const list = await api("/api/challenges");
    const solved = list.filter((c) => c.solved).length;
    const pct = Math.round((solved / list.length) * 100);
    const cats = ["Semua", ...new Set(list.map((c) => c.category.split(" ")[0].replace(":2025", "")))];
    const shown = list.filter((c) => scoreFilter === "Semua" || c.category.startsWith(scoreFilter));
    const groups = {};
    shown.forEach((c) => (groups[c.category] = groups[c.category] || []).push(c));
    view.innerHTML = '<h1>🏆 Papan Skor</h1><div class="row" style="justify-content:space-between"><span>' + solved + " dari " + list.length + ' tantangan terpecahkan</span><button class="btn small ghost" id="reset"><span class="ms">↺</span>Reset progres</button></div>' +
      '<div class="progress"><div style="width:' + Math.max(pct, 6) + '%">' + pct + "%</div></div>" +
      '<div class="filters">' + cats.map((c) => '<button class="chip' + (c === scoreFilter ? " on" : "") + '" data-cat="' + esc(c) + '">' + esc(c) + "</button>").join("") + "</div>" +
      Object.keys(groups).map((g) => '<div class="cat-title">' + esc(g) + '</div><div class="chgrid">' + groups[g].map((c) =>
        '<div class="ch ' + (c.solved ? "solved" : "unsolved") + '"><div class="head"><span class="name">' + esc(c.name) + '</span><span class="stars" title="Tingkat kesulitan">' + "★".repeat(c.difficulty) + "☆".repeat(5 - c.difficulty) + "</span></div>" +
        "<div>" + esc(c.description) + '</div><div class="status">' + (c.solved ? "✔ TERPECAHKAN" : "✖ BELUM") + "</div>" +
        (c.solved ? "<div>Flag: <code>" + esc(c.flag) + "</code></div>" : "") +
        '<button class="btn small ghost" data-hint style="align-self:flex-start"><span class="ms">💡</span>Petunjuk</button><div class="hint">' + esc(c.hint) + "</div></div>").join("") + "</div>").join("");
    view.querySelectorAll("[data-cat]").forEach((b) => b.onclick = () => { scoreFilter = b.dataset.cat; pageScoreboard(); });
    view.querySelectorAll("[data-hint]").forEach((b) => b.onclick = () => b.nextElementSibling.classList.toggle("show"));
    $("#reset").onclick = async () => {
      if (!confirm("Reset seluruh database dan progres tantangan?")) return;
      await api("/api/challenges/reset", { method: "POST" });
      state.token = null; sessionStorage.clear(); known = null; await refreshUser(); pageScoreboard();
    };
  }

  // ---------------- router ----------------
  const routes = {
    "/": pageHome,
    "/cari": pageSearch,
    "/login": pageLogin,
    "/daftar": pageRegister,
    "/lupa-sandi": pageForgot,
    "/keranjang": pageBasket,
    "/profil": pageProfile,
    "/kontak": pageContact,
    "/tentang": pageAbout,
    "/administrasi": pageAdmin,
    "/papan-skor": pageScoreboard,
  };

  async function router() {
    closeModal();
    const h = location.hash.slice(1) || "/";
    const [path, qs] = h.split("?");
    const page = routes[path] || pageHome;
    window.scrollTo(0, 0);
    try { await page(new URLSearchParams(qs || "")); }
    catch (e) { view.innerHTML = '<div class="panel"><p class="err">' + esc(e.message) + "</p></div>"; }
  }

  $("#searchForm").onsubmit = (e) => {
    e.preventDefault();
    location.hash = "#/cari?q=" + encodeURIComponent($("#searchInput").value);
  };

  window.addEventListener("hashchange", router);
  refreshUser().then(router);
  pollChallenges();
})();
