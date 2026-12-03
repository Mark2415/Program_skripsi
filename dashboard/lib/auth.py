"""Akun, daftar (sign up), dan login dengan dua peran: admin dan user.

Akun disimpan di cafe.db pada tabel tersendiri yang TIDAK berelasi dengan data penjualan:
    Dim_User            : akun (nama pengguna, hash kata sandi PBKDF2, peran, status)
    Fact_User_Activity  : log daftar/masuk/keluar (waktu berupa teks; tanpa date_key dan tanpa kunci ke tabel penjualan)
Tidak ada FOREIGN KEY, JOIN, atau view yang menghubungkan kedua tabel ini dengan Fact_Sales dan dimensinya.

Catatan penting: ETL membangun cafe.db dari nol. Untuk menjaga akun, setiap perubahan akun ditulis juga ke
runtime/akun_cadangan.json (hanya hash, tanpa kata sandi asli) dan dipulihkan otomatis bila tabel kosong.

Master account: pengguna "admin" dibuat otomatis bila belum ada admin aktif, memakai hash dan salt dari
secret.env (CAFE_ADMIN_HASH, CAFE_ADMIN_SALT; buat dengan skrip/buat_admin.py). Tidak ada kata sandi, hash,
atau email di kode. Akun ini tidak dapat dihapus, dinonaktifkan, atau diturunkan perannya.
Pendaftaran mandiri selalu berperan "user"; hanya admin yang dapat mengubah peran (halaman Kelola Data).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets as _secrets
import sqlite3
import time
from contextlib import closing

import streamlit as st

from . import config
from .paths import BASE_DIR

def _rahasia(kunci: str) -> str:
    """Nilai dari variabel lingkungan atau secret.env di folder proyek; kosong bila tidak ada."""
    if os.environ.get(kunci):
        return os.environ[kunci].strip()
    berkas = BASE_DIR / "secret.env"
    if berkas.exists():
        for baris in berkas.read_text(encoding="utf-8-sig").splitlines():
            k, pisah, v = baris.strip().partition("=")
            if pisah and k.strip() == kunci:
                return v.strip()
    return ""


ROLES = {"admin": "Admin", "user": "User"}
ITER = 200_000
MAX_TRIES, LOCK_SECONDS = 5, 30
USER_RE = re.compile(r"^[a-z0-9_.]{3,30}$")
MIN_PW = 8
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
CONTACT = _rahasia("CAFE_CONTACT_EMAIL") or "pengelola aplikasi"
MASTER_USER = "admin"
RESERVED = {"admin", "administrator", "root"}
MASTER_SALT = _rahasia("CAFE_ADMIN_SALT")
MASTER_HASH = _rahasia("CAFE_ADMIN_HASH")
BACKUP = config.RUNTIME_DIR / "akun_cadangan.json"

DDL = """
CREATE TABLE IF NOT EXISTS Dim_User (
    user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    email         TEXT,
    full_name     TEXT,
    password_hash TEXT NOT NULL,
    salt          TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('admin','user')),
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL,
    last_login_at TEXT
);
CREATE TABLE IF NOT EXISTS Fact_User_Activity (
    activity_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER,
    username    TEXT,
    event       TEXT NOT NULL,
    success     INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL
);
"""


# ── database ────────────────────────────────────────────────
def _con() -> sqlite3.Connection:
    """Koneksi tulis ke cafe.db (terpisah dari koneksi baca-saja milik lapisan data)."""
    if not config.DB_PATH.exists():
        raise FileNotFoundError(f"Database tidak ditemukan: {config.DB_PATH}")
    con = sqlite3.connect(str(config.DB_PATH), timeout=15)
    con.row_factory = sqlite3.Row
    con.executescript(DDL)                      # tabel dibuat ulang otomatis bila ETL membangun ulang cafe.db
    if "email" not in {r[1] for r in con.execute("PRAGMA table_info(Dim_User)")}:      # migrasi dari versi tanpa email
        con.execute("ALTER TABLE Dim_User ADD COLUMN email TEXT")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_dim_user_email ON Dim_User(email)")
    if con.execute("SELECT COUNT(*) FROM Dim_User WHERE role='admin' AND is_active=1").fetchone()[0] == 0:
        _seed(con)
    return con


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _hash(pw: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), ITER).hex()


def _write_backup(con: sqlite3.Connection) -> None:
    try:
        rows = [dict(r) for r in con.execute("SELECT username, email, full_name, password_hash, salt, role, is_active, created_at FROM Dim_User")]
        config.RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        BACKUP.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _seed(con: sqlite3.Connection) -> None:
    """Buat tabel; pulihkan dari cadangan bila kosong; pastikan ada admin."""
    if BACKUP.exists():
        try:
            for r in json.loads(BACKUP.read_text(encoding="utf-8")):
                con.execute("INSERT OR IGNORE INTO Dim_User(username, email, full_name, password_hash, salt, role, is_active, created_at) VALUES (?,?,?,?,?,?,?,?)",
                            (r["username"], r.get("email"), r.get("full_name"), r["password_hash"], r["salt"], r["role"], r.get("is_active", 1), r["created_at"]))
            con.commit()
        except Exception:
            pass
    if MASTER_HASH and MASTER_SALT and con.execute("SELECT COUNT(*) FROM Dim_User WHERE role='admin' AND is_active=1").fetchone()[0] == 0:
        con.execute("INSERT OR IGNORE INTO Dim_User(username, full_name, password_hash, salt, role, created_at) VALUES (?,?,?,?, 'admin', ?)",
                    (MASTER_USER, "Master account", MASTER_HASH, MASTER_SALT, _now()))
        con.commit()
    _write_backup(con)


def _log(con: sqlite3.Connection, user_id, username, event: str, ok: bool = True) -> None:
    con.execute("INSERT INTO Fact_User_Activity(user_id, username, event, success, created_at) VALUES (?,?,?,?,?)",
                (user_id, username, event, int(ok), _now()))


# ── operasi akun ────────────────────────────────────────────
def authenticate(username: str, password: str) -> dict | None:
    u = (username or "").strip().lower()                           # boleh email atau nama pengguna
    with closing(_con()) as con:
        r = con.execute("SELECT * FROM Dim_User WHERE username=? OR email=? ORDER BY (username=?) DESC", (u, u, u)).fetchone()
        ok = bool(r) and r["is_active"] == 1 and hmac.compare_digest(_hash(password or "", r["salt"]), r["password_hash"])
        if not r:                                                  # samakan waktu proses
            _hash(password or "", "00" * 16)
        _log(con, r["user_id"] if r else None, u, "login", ok)
        if ok:
            con.execute("UPDATE Dim_User SET last_login_at=? WHERE user_id=?", (_now(), r["user_id"]))
        con.commit()
        return {"user_id": r["user_id"], "username": r["username"], "full_name": r["full_name"], "role": r["role"]} if ok else None


def signup(email: str, username: str, full_name: str, password: str, confirm: str) -> tuple[bool, str]:
    """Daftar akun user. Email wajib; nama pengguna opsional (bila kosong, email dipakai sebagai nama akun)."""
    em = (email or "").strip().lower()
    u = (username or "").strip().lower()
    if not EMAIL_RE.match(em) or len(em) > 120:
        return False, "Email tidak valid."
    if u:
        if u in RESERVED:
            return False, "Nama pengguna itu dicadangkan."
        if not USER_RE.match(u):
            return False, "Nama pengguna 3-30 karakter: huruf kecil, angka, titik, atau garis bawah."
    else:
        u = em
    if len(password or "") < MIN_PW:
        return False, f"Kata sandi minimal {MIN_PW} karakter."
    if password != confirm:
        return False, "Konfirmasi kata sandi tidak sama."
    salt = _secrets.token_hex(16)
    with closing(_con()) as con:
        if con.execute("SELECT 1 FROM Dim_User WHERE email=? OR username=? OR username=?", (em, em, u)).fetchone():
            return False, "Email atau nama pengguna sudah terdaftar."
        try:
            cur = con.execute("INSERT INTO Dim_User(username, email, full_name, password_hash, salt, role, created_at) VALUES (?,?,?,?,?, 'user', ?)",
                              (u, em, (full_name or "").strip() or None, _hash(password, salt), salt, _now()))
        except sqlite3.IntegrityError:
            return False, "Email atau nama pengguna sudah terdaftar."
        _log(con, cur.lastrowid, u, "signup")
        con.commit(); _write_backup(con)
    return True, "Akun dibuat. Silakan masuk dengan email atau nama pengguna."


def list_users() -> list[dict]:
    with closing(_con()) as con:
        return [dict(r) for r in con.execute(
            "SELECT user_id, username, email, full_name, role, is_active, created_at, last_login_at FROM Dim_User ORDER BY user_id")]


def admin_update(user_id: int, *, role: str | None = None, active: bool | None = None, new_password: str | None = None,
                 delete: bool = False, actor: str = "") -> tuple[bool, str]:
    """Ubah akun. Menolak tindakan yang menyisakan nol admin aktif."""
    with closing(_con()) as con:
        t = con.execute("SELECT * FROM Dim_User WHERE user_id=?", (user_id,)).fetchone()
        if not t:
            return False, "Akun tidak ditemukan."
        if t["username"] == MASTER_USER and (delete or active is False or role == "user"):
            return False, "Master account tidak dapat dihapus, dinonaktifkan, atau diturunkan perannya."
        loses_admin = t["role"] == "admin" and t["is_active"] == 1 and (delete or active is False or role == "user")
        if loses_admin and con.execute("SELECT COUNT(*) FROM Dim_User WHERE role='admin' AND is_active=1").fetchone()[0] <= 1:
            return False, "Tidak boleh: harus tersisa minimal satu admin aktif."
        if new_password is not None:
            if len(new_password) < MIN_PW:
                return False, f"Kata sandi minimal {MIN_PW} karakter."
            salt = _secrets.token_hex(16)
            con.execute("UPDATE Dim_User SET password_hash=?, salt=? WHERE user_id=?", (_hash(new_password, salt), salt, user_id))
            _log(con, user_id, t["username"], f"reset_password oleh {actor}")
        if role in ROLES:
            con.execute("UPDATE Dim_User SET role=? WHERE user_id=?", (role, user_id)); _log(con, user_id, t["username"], f"ubah_peran {role} oleh {actor}")
        if active is not None:
            con.execute("UPDATE Dim_User SET is_active=? WHERE user_id=?", (int(active), user_id)); _log(con, user_id, t["username"], f"aktif={int(active)} oleh {actor}")
        if delete:
            con.execute("DELETE FROM Dim_User WHERE user_id=?", (user_id,)); _log(con, user_id, t["username"], f"hapus_akun oleh {actor}")
        con.commit(); _write_backup(con)
    return True, "Tersimpan."


def recent_activity(n: int = 50) -> list[dict]:
    with closing(_con()) as con:
        return [dict(r) for r in con.execute("SELECT created_at, username, event, success FROM Fact_User_Activity ORDER BY activity_id DESC LIMIT ?", (n,))]


# ── sesi dan tampilan ───────────────────────────────────────
def role() -> str | None:
    return st.session_state.get("auth_role")


def is_admin() -> bool:
    return role() == "admin"


def login_gate() -> bool:
    """Formulir Masuk / Daftar. True bila sudah masuk."""
    if st.session_state.get("auth_role"):
        return True
    try:
        _con().close()
    except Exception as e:
        st.error(f"Akun tidak dapat dibaca dari database: {e}. Periksa jalur cafe.db dan izin tulis berkasnya.")
        return False
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        st.markdown("<div style='font-size:1.35rem;font-weight:650;margin:1.2rem 0 .2rem'>Cafe Forecast DSS</div>", unsafe_allow_html=True)
        st.caption("Masuk, atau buat akun baru.")
        tab_in, tab_up, tab_forgot = st.tabs(["Masuk", "Daftar akun", "Lupa kata sandi"])
        with tab_in:
            locked = time.time() < st.session_state.get("auth_lock_until", 0)
            with st.form("login"):
                u = st.text_input("Email atau nama pengguna")
                p = st.text_input("Kata sandi", type="password")
                go = st.form_submit_button("Masuk", disabled=locked, type="primary")
            if go:
                acc = authenticate(u, p)
                if acc:
                    st.session_state.update(auth_role=acc["role"], auth_user=acc["username"], auth_uid=acc["user_id"], auth_tries=0)
                    st.rerun()
                tries = st.session_state.get("auth_tries", 0) + 1
                st.session_state["auth_tries"] = tries
                if tries >= MAX_TRIES:
                    st.session_state.update(auth_lock_until=time.time() + LOCK_SECONDS, auth_tries=0)
                    st.error(f"Terlalu banyak percobaan. Coba lagi dalam {LOCK_SECONDS} detik.")
                else:
                    st.error("Email/nama pengguna atau kata sandi salah, atau akun dinonaktifkan.")
            elif locked:
                st.error("Terlalu banyak percobaan. Tunggu sebentar lalu coba lagi.")
        with tab_up:
            with st.form("signup", clear_on_submit=False):
                em = st.text_input("Email (wajib)", key="su_email")
                un = st.text_input("Nama pengguna (opsional)", help="3-30 karakter: huruf kecil, angka, titik, garis bawah. Bila kosong, email dipakai untuk masuk.", key="su_user")
                fn = st.text_input("Nama lengkap (opsional)", key="su_name")
                p1 = st.text_input(f"Kata sandi (minimal {MIN_PW} karakter)", type="password", key="su_p1")
                p2 = st.text_input("Ulangi kata sandi", type="password", key="su_p2")
                sub = st.form_submit_button("Buat akun")
            if sub:
                ok, msg = signup(em, un, fn, p1, p2)
                (st.success if ok else st.error)(msg)
        with tab_forgot:
            st.markdown("**Lupa kata sandi?**")
            st.write(f"Silakan hubungi email **{CONTACT}**.")
            st.write("Sertakan **email** akun Anda dan **nama akun** (opsional) bila lupa.")
    return False


def user_bar() -> None:
    """Baris kecil di kanan atas: nama, peran, tombol keluar."""
    _, c1, c2 = st.columns([6, 2.2, 1.0])
    c1.markdown(f"<div style='text-align:right;padding-top:.35rem;font-size:.85rem'>"
                f"<b>{st.session_state.get('auth_user', '')}</b> · {ROLES.get(role(), '')}</div>", unsafe_allow_html=True)
    if c2.button("Keluar", key="logout"):
        try:
            with closing(_con()) as con:
                _log(con, st.session_state.get("auth_uid"), st.session_state.get("auth_user"), "logout"); con.commit()
        except Exception:
            pass
        for k in ("auth_role", "auth_user", "auth_uid", "auth_tries", "last_run"):
            st.session_state.pop(k, None)
        st.rerun()


def require_admin() -> None:
    """Dipakai di halaman khusus admin sebagai pengaman tambahan."""
    if not is_admin():
        st.error("Halaman ini hanya untuk Admin. Masuk dengan akun admin.")
        st.stop()
