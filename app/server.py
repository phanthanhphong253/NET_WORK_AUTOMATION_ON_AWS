"""
Standalone zero-dependency Python 3 backend for the Internal IT Asset Management Portal.
Serves REST JSON API endpoints backed by SQLite (WAL mode) and optionally serves static
frontend files from app/static/ for convenient local preview without Apache.
"""

import json
import mimetypes
import os
import re
import sqlite3
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ALLOWED_STATUSES = ("IN_USE", "AVAILABLE", "MAINTENANCE", "RETIRED")
REQUIRED_FIELDS = ("asset_code", "name", "category", "department", "status")
MAX_BODY_BYTES = 32768

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_STATIC_DIR = str(BASE_DIR / "static")
DEFAULT_DB_PATH = (
    str(BASE_DIR / "ops.db") if os.name == "nt" else "/var/lib/ops-portal/ops.db"
)

SEED_DEVICES = [
    ("IT-001", "MacBook Pro 14 M3", "Laptop", "Engineering", "Nguyen Minh Anh", "IN_USE", "Floor 3 - Desk A12", "Primary dev workstation"),
    ("IT-002", "Dell Precision 5680", "Workstation", "Security", "Tran Quoc Bao", "IN_USE", "Floor 4 - SOC", "Hardened endpoint"),
    ("IT-003", "Cisco Catalyst 9200", "Network", "Infrastructure", "Le Hoang Nam", "MAINTENANCE", "Server Rack R2", "Firmware upgrade pending"),
    ("IT-004", "ThinkPad X1 Carbon G11", "Laptop", "Operations", "", "AVAILABLE", "Storage Room B", "Ready for onboarding"),
    ("IT-005", "PowerEdge R650xs", "Server", "Infrastructure", "Pham Gia Huy", "IN_USE", "DC Zone A", "Internal monitoring host"),
    ("IT-006", "Dell UltraSharp U2723QE", "Monitor", "Design", "", "AVAILABLE", "Floor 2 - Cabinet", "Calibrated 4K display"),
    ("IT-007", "YubiKey 5C NFC Pack", "Security", "Security", "Vo Thi Lan", "IN_USE", "Floor 4 - Vault", "FIDO2 MFA hardware keys"),
    ("IT-008", "HP LaserJet Pro M404", "Workstation", "Finance", "", "RETIRED", "Warehouse C", "Scheduled for disposal"),
]

LOCAL_INFRA_FALLBACK = {
    "vpc_name": "Local-Preview",
    "environment": "Local",
    "infra": {
        "vpc_name": "Local-Preview",
        "vpc_id": "vpc-local-preview",
        "public_subnet_name": "local-public-subnet",
        "private_subnet_name": "local-private-subnet",
        "instance_type": "local-python",
        "az": "localhost",
    },
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str) -> None:
    parent = os.path.dirname(os.path.abspath(db_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = _connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                asset_code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                department TEXT NOT NULL,
                assignee TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL CHECK (status IN ('IN_USE', 'AVAILABLE', 'MAINTENANCE', 'RETIRED')),
                location TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            )
            """
        )
        cur = conn.execute("SELECT COUNT(*) FROM devices")
        if cur.fetchone()[0] == 0:
            now = utc_now()
            conn.executemany(
                """
                INSERT INTO devices (
                    asset_code, name, category, department, assignee,
                    status, location, notes, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [row + (now,) for row in SEED_DEVICES],
            )
        conn.commit()
    finally:
        conn.close()


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "asset_code": row["asset_code"],
        "name": row["name"],
        "category": row["category"],
        "department": row["department"],
        "assignee": row["assignee"],
        "status": row["status"],
        "location": row["location"],
        "notes": row["notes"],
        "updated_at": row["updated_at"],
    }


def _fetch_summary(conn: sqlite3.Connection) -> dict:
    summary = {"total": 0, "IN_USE": 0, "AVAILABLE": 0, "MAINTENANCE": 0, "RETIRED": 0}
    for row in conn.execute("SELECT status, COUNT(*) AS cnt FROM devices GROUP BY status"):
        st = row["status"]
        cnt = int(row["cnt"])
        if st in summary:
            summary[st] = cnt
        summary["total"] += cnt
    return summary


def _clean_text(val, max_len: int = 200) -> str:
    if val is None:
        return ""
    if not isinstance(val, str):
        raise ValueError("Field must be a string")
    return val.strip()[:max_len]


def _validate_payload(payload, partial: bool = False) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("JSON body must be an object")
    data = {}
    all_fields = (
        "asset_code",
        "name",
        "category",
        "department",
        "assignee",
        "status",
        "location",
        "notes",
    )
    for field in all_fields:
        if field in payload:
            max_len = 500 if field == "notes" else 160
            data[field] = _clean_text(payload[field], max_len=max_len)
        elif not partial:
            if field in REQUIRED_FIELDS:
                raise ValueError("Missing required field: " + field)
            data[field] = ""
    for req in REQUIRED_FIELDS:
        if req in data and not data[req]:
            raise ValueError("Field cannot be empty: " + req)
    if "status" in data and data["status"] not in ALLOWED_STATUSES:
        raise ValueError("Invalid status value")
    if "asset_code" in data and len(data["asset_code"]) > 64:
        raise ValueError("asset_code is too long")
    return data


def _resolve_static_file(static_root: Path, url_path: str):
    if "\x00" in url_path:
        return None
    rel = unquote(url_path).lstrip("/")
    if not rel:
        rel = "index.html"
    if ".." in Path(rel).parts:
        return None
    resolved_root = static_root.resolve()
    candidate = (resolved_root / rel).resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError:
        return None
    if candidate.is_file():
        return candidate
    return None


def make_handler(db_path: str, static_dir: str = DEFAULT_STATIC_DIR):
    static_root = Path(static_dir)

    class PortalHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def _send_bytes(self, code: int, body: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, code: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send_bytes(code, body, "application/json; charset=utf-8")

        def _read_json(self):
            raw_len = self.headers.get("Content-Length")
            if raw_len is None:
                return {}, None
            try:
                length = int(raw_len)
            except ValueError:
                return None, (400, "Invalid Content-Length")
            if length < 0:
                return None, (400, "Invalid Content-Length")
            if length > MAX_BODY_BYTES:
                return None, (413, "Payload exceeds 32 KB limit")
            if length == 0:
                return {}, None
            raw = self.rfile.read(length)
            try:
                return json.loads(raw.decode("utf-8")), None
            except (UnicodeDecodeError, json.JSONDecodeError):
                return None, (400, "Invalid JSON payload")

        def _parse_device_id(self, path: str):
            m = re.fullmatch(r"/api/devices/(\d+)", path)
            if not m:
                return None
            return int(m.group(1))

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"

            if path == "/api/health":
                conn = None
                try:
                    conn = _connect(db_path)
                    cnt = conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0]
                    self._send_json(200, {
                        "status": "ok",
                        "service": "internal-asset-portal",
                        "port": 443,
                        "db_engine": "sqlite3-wal",
                        "device_count": int(cnt),
                        "server_time_utc": utc_now(),
                    })
                except Exception as exc:
                    self._send_json(500, {"error": str(exc)})
                finally:
                    if conn is not None:
                        conn.close()
                return

            if path == "/api/devices":
                qs = parse_qs(parsed.query)
                q = (qs.get("q", [""])[0] or "").strip()
                category = (qs.get("category", [""])[0] or "").strip()
                status = (qs.get("status", [""])[0] or "").strip()
                if status and status not in ALLOWED_STATUSES:
                    self._send_json(400, {"error": "Invalid status filter"})
                    return
                clauses = []
                params = []
                if q:
                    like = "%" + q + "%"
                    clauses.append(
                        "(asset_code LIKE ? OR name LIKE ? OR department LIKE ? "
                        "OR assignee LIKE ? OR location LIKE ?)"
                    )
                    params.extend([like, like, like, like, like])
                if category:
                    clauses.append("category = ?")
                    params.append(category)
                if status:
                    clauses.append("status = ?")
                    params.append(status)
                sql = "SELECT * FROM devices"
                if clauses:
                    sql += " WHERE " + " AND ".join(clauses)
                sql += " ORDER BY id DESC"
                conn = None
                try:
                    conn = _connect(db_path)
                    rows = conn.execute(sql, params).fetchall()
                    summary = _fetch_summary(conn)
                    self._send_json(200, {
                        "items": [_row_to_dict(r) for r in rows],
                        "summary": summary,
                        "server_time_utc": utc_now(),
                    })
                except Exception as exc:
                    self._send_json(500, {"error": str(exc)})
                finally:
                    if conn is not None:
                        conn.close()
                return

            if path.startswith("/api/"):
                self._send_json(404, {"error": "Not found"})
                return

            if parsed.path == "/infra.json":
                infra_file = _resolve_static_file(static_root, "/infra.json")
                if infra_file is not None:
                    self._send_bytes(200, infra_file.read_bytes(), "application/json; charset=utf-8")
                else:
                    self._send_json(200, LOCAL_INFRA_FALLBACK)
                return

            static_file = _resolve_static_file(static_root, parsed.path)
            if static_file is not None:
                mime, _ = mimetypes.guess_type(str(static_file))
                content_type = mime or "application/octet-stream"
                if content_type.startswith(("text/", "application/javascript", "application/json")):
                    content_type += "; charset=utf-8"
                self._send_bytes(200, static_file.read_bytes(), content_type)
                return

            self._send_json(404, {"error": "Not found"})

        def do_POST(self):
            path = urlparse(self.path).path.rstrip("/") or "/"
            if path != "/api/devices":
                self._send_json(404, {"error": "Not found"})
                return
            payload, err = self._read_json()
            if err:
                self._send_json(err[0], {"error": err[1]})
                return
            try:
                data = _validate_payload(payload, partial=False)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            now = utc_now()
            conn = None
            try:
                conn = _connect(db_path)
                cur = conn.execute(
                    """
                    INSERT INTO devices (
                        asset_code, name, category, department, assignee,
                        status, location, notes, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        data["asset_code"],
                        data["name"],
                        data["category"],
                        data["department"],
                        data["assignee"],
                        data["status"],
                        data["location"],
                        data["notes"],
                        now,
                    ),
                )
                row = conn.execute("SELECT * FROM devices WHERE id = ?", (cur.lastrowid,)).fetchone()
                conn.commit()
                self._send_json(201, _row_to_dict(row))
            except sqlite3.IntegrityError:
                self._send_json(409, {"error": "Asset code already exists"})
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            finally:
                if conn is not None:
                    conn.close()

        def do_PUT(self):
            path = urlparse(self.path).path.rstrip("/") or "/"
            dev_id = self._parse_device_id(path)
            if dev_id is None:
                self._send_json(404, {"error": "Not found"})
                return
            payload, err = self._read_json()
            if err:
                self._send_json(err[0], {"error": err[1]})
                return
            try:
                data = _validate_payload(payload, partial=True)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            if not data:
                self._send_json(400, {"error": "No updatable fields provided"})
                return
            data["updated_at"] = utc_now()
            sets = [k + " = ?" for k in data.keys()]
            params = list(data.values()) + [dev_id]
            conn = None
            try:
                conn = _connect(db_path)
                cur = conn.execute("UPDATE devices SET " + ", ".join(sets) + " WHERE id = ?", params)
                if cur.rowcount == 0:
                    self._send_json(404, {"error": "Device not found"})
                    return
                row = conn.execute("SELECT * FROM devices WHERE id = ?", (dev_id,)).fetchone()
                conn.commit()
                self._send_json(200, _row_to_dict(row))
            except sqlite3.IntegrityError:
                self._send_json(409, {"error": "Asset code already exists"})
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            finally:
                if conn is not None:
                    conn.close()

        def do_DELETE(self):
            path = urlparse(self.path).path.rstrip("/") or "/"
            dev_id = self._parse_device_id(path)
            if dev_id is None:
                self._send_json(404, {"error": "Not found"})
                return
            conn = None
            try:
                conn = _connect(db_path)
                cur = conn.execute("DELETE FROM devices WHERE id = ?", (dev_id,))
                if cur.rowcount == 0:
                    self._send_json(404, {"error": "Device not found"})
                    return
                conn.commit()
                self._send_json(200, {"deleted": True, "id": dev_id})
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            finally:
                if conn is not None:
                    conn.close()

    return PortalHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    db_path: str = DEFAULT_DB_PATH,
    static_dir: str = DEFAULT_STATIC_DIR,
) -> ThreadingHTTPServer:
    init_db(db_path)
    return ThreadingHTTPServer((host, port), make_handler(db_path, static_dir))


if __name__ == "__main__":
    srv_host = os.getenv("OPS_HOST", "127.0.0.1")
    srv_port = int(os.getenv("OPS_PORT", "8000"))
    srv_db = os.getenv("OPS_DB_PATH", DEFAULT_DB_PATH)
    srv_static = os.getenv("OPS_STATIC_DIR", DEFAULT_STATIC_DIR)
    server = create_server(srv_host, srv_port, srv_db, srv_static)
    print(f"Internal IT Asset Portal running at http://{srv_host}:{srv_port} (db={srv_db})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
