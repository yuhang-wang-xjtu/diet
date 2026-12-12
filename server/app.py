#!/usr/bin/env python3
"""Private Qingheng food API. Python standard library, SQLite, loopback HTTP."""
import argparse
import base64
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import sqlite3
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

DATA = Path(os.environ.get("QINGHENG_DATA_DIR", "/var/lib/qingheng"))
PREFIX = "/qingheng/api/v1"


def database():
    DATA.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATA / "foods.sqlite3", timeout=30)
    connection.row_factory = sqlite3.Row
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, account TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS pairing(hash TEXT PRIMARY KEY, account TEXT NOT NULL, expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS revision(id INTEGER PRIMARY KEY CHECK(id=1), value INTEGER NOT NULL);
        INSERT OR IGNORE INTO revision VALUES(1,0);
        CREATE TABLE IF NOT EXISTS foods(account TEXT NOT NULL, id TEXT NOT NULL, revision INTEGER NOT NULL,
          deleted INTEGER NOT NULL DEFAULT 0, data TEXT NOT NULL, PRIMARY KEY(account,id));
        CREATE INDEX IF NOT EXISTS food_changes ON foods(account,revision);
    """)
    return connection


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def issue_token(db, account):
    token = secrets.token_urlsafe(40)
    db.execute("INSERT INTO tokens VALUES(?,?)", (digest(token), account))
    return token


def put_photo(account, image):
    if not (image.startswith(b"\xff\xd8") or image.startswith(b"\x89PNG\r\n\x1a\n")):
        raise ValueError("照片必须是JPEG或PNG")
    name = hashlib.sha256(image).hexdigest() + ".jpg"
    directory = DATA / "photos" / account
    directory.mkdir(parents=True, exist_ok=True)
    (directory / name).write_bytes(image)
    return name


def validate(data):
    dt.date.fromisoformat(data["date"])
    if not isinstance(data.get("name"), str) or not 1 <= len(data["name"]) <= 80:
        raise ValueError("食物名称需为1至80字")
    if data.get("meal", "unspecified") not in ("breakfast", "lunch", "dinner", "snack", "unspecified"):
        raise ValueError("餐次无效")
    for key in ("kcal", "protein", "fat", "carbs", "sodium"):
        value = data.get(key)
        if value is None and key != "kcal":
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{key}需为有限数值，未知营养可为null")
    data.setdefault("meal", "unspecified")
    data.setdefault("details", "")
    data.setdefault("portion", "")
    data.setdefault("photo", "")
    if not isinstance(data["portion"], str):
        data["portion"] = json.dumps(data["portion"], ensure_ascii=False) if data["portion"] else ""
    photo = data["photo"]
    if photo and (len(photo) != 68 or not photo.endswith(".jpg") or any(c not in "0123456789abcdef" for c in photo[:-4])):
        raise ValueError("照片标识无效")
    return {key: data.get(key) for key in ("date", "name", "meal", "kcal", "protein", "fat", "carbs", "sodium", "details", "portion", "photo")}


def write_food(db, account, identifier, data, deleted=False):
    uuid.UUID(identifier)
    if not deleted:
        data = validate(data)
        if data["photo"] and not (DATA / "photos" / account / data["photo"]).is_file():
            raise ValueError("请先上传照片")
    db.execute("UPDATE revision SET value=value+1 WHERE id=1")
    revision = db.execute("SELECT value FROM revision WHERE id=1").fetchone()[0]
    db.execute("INSERT OR REPLACE INTO foods VALUES(?,?,?,?,?)",
               (account, identifier, revision, int(deleted), json.dumps(data, ensure_ascii=False, allow_nan=False)))
    return revision


def record(row):
    data = json.loads(row["data"])
    return dict(data, id=row["id"], revision=row["revision"], deleted=bool(row["deleted"]),
                photo_url=f'{PREFIX}/photos/{data["photo"]}' if data.get("photo") else None)


class Handler(BaseHTTPRequestHandler):
    server_version = "Qingheng"

    def log_message(self, *_):
        pass  # Never write food, tokens or photo URLs into request logs.

    def reply(self, status, data):
        body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def handle_api(self):
        parsed = urlsplit(self.path)
        path = parsed.path.removeprefix(PREFIX)
        if not parsed.path.startswith(PREFIX + "/"):
            self.reply(404, {"error": "not found"}); return
        if self.command == "GET" and path == "/health":
            self.reply(200, {"service": "qingheng", "version": 1}); return
        size = int(self.headers.get("Content-Length", "0"))
        if size > 32 * 1024 * 1024:
            self.reply(413, {"error": "单次请求最多32MB"}); return
        body = self.rfile.read(size) if size else b""
        with database() as db:
            if path == "/pair" and self.command == "POST":
                code = json.loads(body)["code"].replace("-", "").strip().upper()
                pair = db.execute("SELECT * FROM pairing WHERE hash=? AND expires>?", (digest(code), int(time.time()))).fetchone()
                if pair is None:
                    self.reply(403, {"error": "连接码无效或已使用"}); return
                token = issue_token(db, pair["account"])
                db.execute("DELETE FROM pairing WHERE hash=?", (digest(code),))
                self.reply(200, {"token": token}); return
            auth = self.headers.get("Authorization", "")
            account_row = db.execute("SELECT account FROM tokens WHERE hash=?", (digest(auth.removeprefix("Bearer ")),)).fetchone() if auth.startswith("Bearer ") else None
            if account_row is None:
                self.reply(401, {"error": "需要访问凭证"}); return
            account = account_row["account"]
            if path.startswith("/photos/") and self.command == "GET":
                name = path.split("/")[-1]
                if len(name) != 68 or not name.endswith(".jpg") or any(c not in "0123456789abcdef" for c in name[:-4]):
                    self.reply(404, {"error": "照片不存在"}); return
                file = DATA / "photos" / account / name
                if not file.is_file():
                    self.reply(404, {"error": "照片不存在"}); return
                image = file.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/png" if image.startswith(b"\x89PNG") else "image/jpeg")
                self.send_header("Content-Length", str(len(image)))
                self.send_header("Cache-Control", "private, no-store")
                self.end_headers(); self.wfile.write(image); return
            if path == "/photos" and self.command == "POST":
                name = put_photo(account, body)
                self.reply(201, {"photo": name, "photo_url": f"{PREFIX}/photos/{name}"}); return
            if path == "/sync" and self.command == "POST":
                request = json.loads(body)
                db.execute("BEGIN IMMEDIATE")
                # Per-record last-write wins. Unmodified local records are never pushed.
                for change in request.get("changes", []):
                    data = change.get("entry", {})
                    if change.get("photo_base64"):
                        data["photo"] = put_photo(account, base64.b64decode(change["photo_base64"], validate=True))
                    write_food(db, account, change["id"], data, change.get("deleted", False))
                rows = db.execute("SELECT * FROM foods WHERE account=? AND revision>? ORDER BY revision", (account, int(request.get("cursor", 0)))).fetchall()
                cursor = db.execute("SELECT value FROM revision WHERE id=1").fetchone()[0]
                self.reply(200, {"cursor": cursor, "changes": [record(row) for row in rows]}); return
            if path == "/foods" and self.command == "GET":
                query = parse_qs(parsed.query)
                rows = db.execute("SELECT * FROM foods WHERE account=? AND deleted=0 ORDER BY revision", (account,)).fetchall()
                foods = [record(row) for row in rows]
                if "date" in query:
                    foods = [food for food in foods if food["date"] == query["date"][0]]
                self.reply(200, {"foods": foods}); return
            if path == "/foods" and self.command == "POST":
                data = json.loads(body)
                identifier = data.pop("id", str(uuid.uuid4()))
                write_food(db, account, identifier, data)
                self.reply(201, record(db.execute("SELECT * FROM foods WHERE account=? AND id=?", (account, identifier)).fetchone())); return
            if path.startswith("/foods/"):
                identifier = path.split("/")[-1]; uuid.UUID(identifier)
                old = db.execute("SELECT * FROM foods WHERE account=? AND id=? AND deleted=0", (account, identifier)).fetchone()
                if old is None:
                    self.reply(404, {"error": "食物记录不存在"}); return
                if self.command == "GET":
                    self.reply(200, record(old)); return
                if self.command in ("PATCH", "PUT"):
                    patch = json.loads(body); data = json.loads(old["data"])
                    if "portion" not in patch and any(key in patch for key in ("kcal", "protein", "fat", "carbs", "sodium")):
                        data["portion"] = ""  # Avoid reopening an obsolete nutrition reference after an AI correction.
                    data.update(patch); write_food(db, account, identifier, data)
                    self.reply(200, record(db.execute("SELECT * FROM foods WHERE account=? AND id=?", (account, identifier)).fetchone())); return
                if self.command == "DELETE":
                    write_food(db, account, identifier, {}, True)
                    self.reply(200, {"id": identifier, "deleted": True}); return
            self.reply(404, {"error": "not found"})

    def dispatch(self):
        try:
            self.handle_api()
        except (ValueError, KeyError, TypeError) as error:
            self.reply(400, {"error": str(error)})
        except (BrokenPipeError, ConnectionResetError):
            pass

    do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = dispatch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["serve", "create-access"])
    parser.add_argument("--port", type=int, default=18766)
    parser.add_argument("--account", default="owner")
    args = parser.parse_args()
    if args.command == "create-access":
        with database() as db:
            token = issue_token(db, args.account)
            code = secrets.token_hex(6).upper()
            db.execute("INSERT INTO pairing VALUES(?,?,?)", (digest(code), args.account, int(time.time()) + 14 * 86400))
        print(json.dumps({"url": "https://whalestuff.site" + PREFIX, "token": token, "pairing_code": code}))
    else:
        with database():
            pass
        ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
