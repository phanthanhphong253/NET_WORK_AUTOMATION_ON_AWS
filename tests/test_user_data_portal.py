"""
Unit tests for the decoupled Internal IT Asset Management Portal (app/) and
the thin EC2 bootstrap template (templates/user_data.tftpl).
"""

import base64
import gzip
import json
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
APP_DIR = ROOT_DIR / "app"
STATIC_DIR = APP_DIR / "static"
TEMPLATE_PATH = ROOT_DIR / "templates" / "user_data.tftpl"

if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import server as portal_server  # noqa: E402

ALLOWED_TEMPLATE_TOKENS = {"vpc_name", "environment", "infra_info"}
MAX_BOOTSTRAP_B64GZ_BYTES = 4096


def _read_template() -> str:
    return TEMPLATE_PATH.read_bytes().decode("utf-8")


def _render_sample_template(template_text: str) -> str:
    sample_infra = json.dumps({
        "vpc_name": "My-Automation-Network",
        "vpc_id": "vpc-0123456789abcdef0",
        "public_subnet_name": "My-Automation-Network-public-subnet",
        "public_subnet_id": "subnet-0123456789abcdef0",
        "private_subnet_name": "My-Automation-Network-private-subnet",
        "private_subnet_id": "subnet-0fedcba9876543210",
        "instance_type": "t3.micro",
        "az": "ap-southeast-1a",
    })
    return (
        template_text
        .replace("${vpc_name}", "My-Automation-Network")
        .replace("${environment}", "Dev")
        .replace("${infra_info}", sample_infra)
    )


def _http_request(url: str, method: str = "GET", payload=None):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers.items()), err.read()


def _http_json(url: str, method: str = "GET", payload=None):
    status, headers, raw = _http_request(url, method=method, payload=payload)
    body = json.loads(raw.decode("utf-8")) if raw else {}
    return status, headers, body


class TestUserDataPortal(unittest.TestCase):
    """Verifies thin bootstrap invariants, static assets, and app/server.py CRUD API."""

    def test_template_interpolation_tokens_and_lf_endings(self):
        raw_bytes = TEMPLATE_PATH.read_bytes()
        self.assertNotIn(b"\r\n", raw_bytes, "user_data.tftpl must use LF line endings for AL2023 bash")
        tokens = set(re.findall(r"\$\{([^}]+)\}", raw_bytes.decode("utf-8")))
        self.assertEqual(tokens, ALLOWED_TEMPLATE_TOKENS)

    def test_thin_bootstrap_base64gzip_well_under_ec2_limit(self):
        rendered = _render_sample_template(_read_template()).encode("utf-8")
        b64gz = base64.b64encode(gzip.compress(rendered, compresslevel=9))
        self.assertLessEqual(
            len(b64gz),
            MAX_BOOTSTRAP_B64GZ_BYTES,
            f"Thin bootstrap base64gzip size {len(b64gz)} exceeds {MAX_BOOTSTRAP_B64GZ_BYTES}-byte target",
        )

    def test_apache_ssl_vhost_proxy_github_pull_and_loopback(self):
        text = _read_template()
        vhost_match = re.search(
            r"<VirtualHost _default_:443>(.*?)</VirtualHost>",
            text,
            re.DOTALL,
        )
        self.assertIsNotNone(vhost_match, "Missing <VirtualHost _default_:443> block")
        vhost = vhost_match.group(1)
        self.assertIn("ProxyPass /api/ http://127.0.0.1:8000/api/", vhost)
        self.assertIn("ProxyPassReverse /api/ http://127.0.0.1:8000/api/", vhost)
        self.assertIn("no-store", vhost)
        self.assertIn("httpd_can_network_connect", text)
        self.assertIn("OPS_HOST=127.0.0.1", text)
        self.assertNotIn("0.0.0.0", text)
        self.assertIn("phanthanhphong253/NET_WORK_AUTOMATION_ON_AWS", text)
        self.assertIn("/opt/ops-portal/server.py", text)
        self.assertIn("/var/www/html/infra.json", text)

    def test_static_assets_exist_and_zero_terraform_tokens(self):
        for filename in ("index.html", "style.css", "app.js"):
            asset_path = STATIC_DIR / filename
            self.assertTrue(asset_path.is_file(), f"Missing static asset: {asset_path}")
            content = asset_path.read_text(encoding="utf-8")
            self.assertNotIn("${", content, f"Unexpected interpolation token in {filename}")

    def test_portal_api_health_static_and_full_crud(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "ops.db")
            portal_server.init_db(db_path)
            portal_server.init_db(db_path)

            srv = portal_server.create_server("127.0.0.1", 0, db_path, static_dir=str(STATIC_DIR))
            port = srv.server_address[1]
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{port}"
            try:
                status, headers, raw_html = _http_request(f"{base}/")
                self.assertEqual(status, 200)
                self.assertIn("text/html", headers.get("Content-Type", ""))
                self.assertIn(b"IT Asset Portal", raw_html)

                status, _, infra_payload = _http_json(f"{base}/infra.json")
                self.assertEqual(status, 200)
                self.assertIn("vpc_name", infra_payload)

                status, _, _ = _http_request(f"{base}/../server.py")
                self.assertIn(status, (403, 404))

                status, headers, health = _http_json(f"{base}/api/health")
                self.assertEqual(status, 200)
                self.assertIn("no-store", headers.get("Cache-Control", ""))
                self.assertEqual(health["status"], "ok")
                self.assertEqual(health["device_count"], 8)
                self.assertEqual(health["db_engine"], "sqlite3-wal")

                status, _, listed = _http_json(f"{base}/api/devices")
                self.assertEqual(status, 200)
                self.assertEqual(len(listed["items"]), 8)
                self.assertEqual(listed["summary"]["total"], 8)

                status, _, maint = _http_json(f"{base}/api/devices?status=MAINTENANCE")
                self.assertEqual(status, 200)
                self.assertTrue(all(item["status"] == "MAINTENANCE" for item in maint["items"]))
                self.assertEqual(maint["summary"]["total"], 8)

                status, _, cisco = _http_json(f"{base}/api/devices?q=Cisco")
                self.assertEqual(status, 200)
                self.assertEqual(len(cisco["items"]), 1)
                self.assertEqual(cisco["items"][0]["asset_code"], "IT-003")

                status, _, bad_filter = _http_json(f"{base}/api/devices?status=INVALID")
                self.assertEqual(status, 400)
                self.assertIn("error", bad_filter)

                new_device = {
                    "asset_code": "IT-099",
                    "name": "FortiGate 60F",
                    "category": "Security",
                    "department": "SecOps",
                    "assignee": "Test User",
                    "status": "IN_USE",
                    "location": "Lab Rack 1",
                    "notes": "Unit test firewall",
                }
                status, _, created = _http_json(f"{base}/api/devices", method="POST", payload=new_device)
                self.assertEqual(status, 201)
                self.assertEqual(created["asset_code"], "IT-099")
                dev_id = created["id"]

                status, _, dup = _http_json(f"{base}/api/devices", method="POST", payload=new_device)
                self.assertEqual(status, 409)
                self.assertIn("error", dup)

                status, _, bad_status = _http_json(
                    f"{base}/api/devices",
                    method="POST",
                    payload={**new_device, "asset_code": "IT-100", "status": "BROKEN"},
                )
                self.assertEqual(status, 400)
                self.assertIn("error", bad_status)

                status, _, missing = _http_json(
                    f"{base}/api/devices",
                    method="POST",
                    payload={"asset_code": "IT-101"},
                )
                self.assertEqual(status, 400)
                self.assertIn("error", missing)

                status, _, updated = _http_json(
                    f"{base}/api/devices/{dev_id}",
                    method="PUT",
                    payload={"status": "AVAILABLE", "location": "Storage A"},
                )
                self.assertEqual(status, 200)
                self.assertEqual(updated["status"], "AVAILABLE")
                self.assertEqual(updated["location"], "Storage A")

                status, _, not_found = _http_json(
                    f"{base}/api/devices/99999",
                    method="PUT",
                    payload={"status": "RETIRED"},
                )
                self.assertEqual(status, 404)
                self.assertIn("error", not_found)

                status, _, deleted = _http_json(f"{base}/api/devices/{dev_id}", method="DELETE")
                self.assertEqual(status, 200)
                self.assertTrue(deleted["deleted"])

                status, _, del_again = _http_json(f"{base}/api/devices/{dev_id}", method="DELETE")
                self.assertEqual(status, 404)
                self.assertIn("error", del_again)
            finally:
                srv.shutdown()
                srv.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
