"""Aplikasi CRUD buku - Praktikum Pertemuan 15 (Flask + SQLite)."""
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)

BASE_DIR = Path(__file__).resolve().parent
MAX_LEN = 100

app = Flask(__name__)
app.config.update(
    DATABASE=os.environ.get("DATABASE", str(BASE_DIR / "books.db")),
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=16 * 1024,
)


# ---------- Database ----------
def connectdb():
    conn = sqlite3.connect(app.config["DATABASE"], timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def get_db():
    """Satu koneksi per request."""
    if "db" not in g:
        g.db = connectdb()
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with closing(connectdb()) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                judul VARCHAR(100) NOT NULL
                    CHECK (length(trim(judul)) BETWEEN 1 AND 100),
                penulis VARCHAR(100) NOT NULL
                    CHECK (length(trim(penulis)) BETWEEN 1 AND 100)
            )
        """)


# ---------- Security ----------
def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def verify_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
            abort(400, "Sesi formulir tidak valid. Muat ulang halaman, lalu coba lagi.")


@app.after_request
def security_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; form-action 'self'; "
        "frame-ancestors 'none'; base-uri 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


# ---------- Helpers ----------
def read_form():
    data = {name: request.form.get(name, "").strip() for name in ("judul", "penulis")}
    errors = [
        f"{name.title()} wajib diisi (maksimal {MAX_LEN} karakter)."
        for name, value in data.items()
        if not 0 < len(value) <= MAX_LEN
    ]
    return data, errors


def get_book_or_404(book_id):
    book = get_db().execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
    if book is None:
        abort(404, "Buku tidak ditemukan.")
    return book


# ---------- Routes ----------
@app.route("/")
def index():
    books = get_db().execute("SELECT * FROM books ORDER BY id").fetchall()
    return render_template("index.html", books=books)


@app.route("/add", methods=["GET", "POST"])
def add():
    book, errors = {"judul": "", "penulis": ""}, []
    if request.method == "POST":
        book, errors = read_form()
        if not errors:
            with get_db() as db:
                db.execute("INSERT INTO books (judul, penulis) VALUES (?, ?)",
                           (book["judul"], book["penulis"]))
            flash("Buku berhasil ditambahkan.")
            return redirect(url_for("index"))
    return render_template("add.html", book=book, errors=errors), 400 if errors else 200


@app.route("/edit/<int:id>", methods=["GET", "POST"])
def edit(id):
    book, errors = get_book_or_404(id), []
    if request.method == "POST":
        book, errors = read_form()
        if not errors:
            with get_db() as db:
                db.execute("UPDATE books SET judul = ?, penulis = ? WHERE id = ?",
                           (book["judul"], book["penulis"], id))
            flash("Buku berhasil diperbarui.")
            return redirect(url_for("index"))
    return render_template("edit.html", book=book, errors=errors), 400 if errors else 200


@app.post("/delete/<int:id>")
def delete(id):
    get_book_or_404(id)
    with get_db() as db:
        db.execute("DELETE FROM books WHERE id = ?", (id,))
    flash("Buku berhasil dihapus.")
    return redirect(url_for("index"))


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0",
            port=int(os.environ.get("PORT", "6001")),
            debug=os.environ.get("FLASK_DEBUG") == "1")
