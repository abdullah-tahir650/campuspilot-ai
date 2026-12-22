"""Multi-user entry point. Only the private development API uses standalone MCP."""
from collections import deque
from threading import BoundedSemaphore
import hashlib
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse

from backend import database, storage
from starlette.concurrency import run_in_threadpool
from backend.main import app as api

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("DATA_DIR", Path.home() / ".campuspilot"))
if not storage.URL:
    DATA.mkdir(parents=True, exist_ok=True)
SECURE = os.getenv("COOKIE_SECURE", "1") == "1"
COOKIE = "__Host-campus" if SECURE else "campus"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


# A single service with one persistent volume. Bound expensive password work.
hash_slots = BoundedSemaphore(2)
requests = {}


def too_frequent(key, limit):
    """Sliding one-minute window, updated on the single ASGI event loop."""
    now = time.monotonic()
    if len(requests) > 1024:
        for old in [k for k, times in requests.items() if times[-1] <= now - 60]:
            del requests[old]
    times = requests.setdefault(key, deque())
    while times and times[0] <= now - 60:
        times.popleft()
    if len(times) >= limit:
        return True
    times.append(now)
    return False


def connect():
    return storage.connect(DATA / "accounts.db")


def task_store(uid):
    return uid if storage.URL else DATA / f"tasks-{uid}.db"


identity = "SERIAL PRIMARY KEY" if storage.URL else "INTEGER PRIMARY KEY"
binary = "BYTEA" if storage.URL else "BLOB"
with connect() as db:
    db.execute(f"""CREATE TABLE IF NOT EXISTS users (
        id {identity}, name TEXT UNIQUE, salt {binary}, digest {binary}
    )""")
    db.execute(f"""CREATE TABLE IF NOT EXISTS sessions (
        digest {binary} PRIMARY KEY, uid INTEGER, expires DOUBLE PRECISION
    )""")


def lookup_session(digest):
    with connect() as conn:
        return conn.execute("SELECT uid FROM sessions WHERE digest=? AND expires>?",
                            (digest, time.time())).fetchone()


def session_id(request):
    return hashlib.sha256(request.cookies.get(COOKIE, "").encode()).digest()


@app.middleware("http")
async def protect(request: Request, call_next):
    path = request.url.path
    if request.method not in ("GET", "HEAD"):
        if request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            return JSONResponse({"detail": "Cross-site request blocked"}, 403)
        origin = request.headers.get("origin")
        scheme = "https" if SECURE else request.url.scheme
        if origin and origin != f"{scheme}://{request.url.netloc}":
            return JSONResponse({"detail": "Invalid origin"}, 403)
    if path in {"/login", "/register"} and request.method == "POST":
        if too_frequent(("auth", request.client.host), 30):
            return JSONResponse({"detail": "Try again in a minute."}, 429)
    if path in {"/login", "/register", "/health"}:
        return await call_next(request)
    row = await run_in_threadpool(lookup_session, session_id(request))
    if not row:
        if path in ("/", "/alexa-demo"):
            return RedirectResponse("/login", 303)
        return JSONResponse({"detail": "Sign in again to continue."}, 401)
    if path.rstrip("/") == "/api/chat" and too_frequent(("chat", row[0]), 20):
        return JSONResponse({"detail": "Please wait a minute before chatting again."}, 429)
    token = database.user_db.set(task_store(row[0]))
    try:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
    finally:
        database.user_db.reset(token)


@app.get("/login")
def login():
    return FileResponse(ROOT / "Frontend/login.html")


@app.post("/register")
@app.post("/login")
def authenticate(request: Request, username: str = Form(), password: str = Form()):
    name = username.lower().strip()
    if not re.fullmatch(r"[a-z0-9_-]{3,32}", name) or not 10 <= len(password) <= 128:
        return RedirectResponse("/login?error=rules", 303)
    with connect() as conn:
        row = conn.execute("SELECT id,salt,digest FROM users WHERE name=?", (name,)).fetchone()
        salt = row[1] if row else secrets.token_bytes(16)
        with hash_slots:
            digest = hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=67108864)
        if request.url.path == "/register":
            try:
                uid = conn.execute("INSERT INTO users(name,salt,digest) VALUES(?,?,?) RETURNING id",
                                   (name, salt, digest)).fetchone()[0]
            except (sqlite3.IntegrityError, storage.psycopg.errors.UniqueViolation):
                return RedirectResponse("/login?error=taken", 303)
        elif row and secrets.compare_digest(row[2], digest):
            uid = row[0]
        else:
            return RedirectResponse("/login?error=invalid", 303)
        secret = secrets.token_urlsafe(32)
        conn.execute("DELETE FROM sessions WHERE expires<=? OR digest=?", (time.time(), session_id(request)))
        conn.execute("INSERT INTO sessions VALUES(?,?,?)",
                     (hashlib.sha256(secret.encode()).digest(), uid, time.time()+604800))
    token = database.user_db.set(task_store(uid))
    try:
        database.initialize_tasks()
    finally:
        database.user_db.reset(token)
    response = RedirectResponse("/", 303)
    response.set_cookie(COOKIE, secret, httponly=True, secure=SECURE, samesite="lax", max_age=604800)
    return response


@app.post("/logout")
def logout(request: Request):
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE digest=?", (session_id(request),))
    response = RedirectResponse("/login", 303)
    response.delete_cookie(COOKIE, secure=SECURE)
    return response


@app.get("/")
def dashboard():
    return FileResponse(ROOT / "Frontend/index.html")


@app.get("/app.js")
def javascript():
    return FileResponse(ROOT / "Frontend/app.js")


app.mount("/", api)
