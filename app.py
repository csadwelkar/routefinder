#!/usr/bin/env python3
"""RouteFinder — propose Ride with GPS routes from club and/or personal library."""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PORT = int(os.environ.get("PORT", 8766))
HTML = open("index.html", encoding="utf-8").read()


def rwgps_get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 RouteFinder/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def extract_slug(url: str):
    m = re.search(r"ridewithgps\.com/clubs/([\w-]+)", url)
    return m.group(1) if m else None


def extract_user_id(url: str):
    m = re.search(r"ridewithgps\.com/users/(\d+)", url)
    return m.group(1) if m else None


def normalise_page(data) -> dict:
    if isinstance(data, list):
        return {"results": data, "results_count": len(data)}
    return data


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        p = urlparse(self.path)
        if p.path == "/":
            self._send(200, "text/html; charset=utf-8", HTML.encode())
        elif p.path == "/api/club-info":
            self._club_info(p.query)
        elif p.path == "/api/club-page":
            self._club_page(p.query)
        elif p.path == "/api/my-info":
            self._my_info(p.query)
        elif p.path == "/api/my-page":
            self._my_page(p.query)
        else:
            self._send(404, "text/plain", b"Not found")

    # ── Club info ─────────────────────────────────────────────────────────────
    def _club_info(self, qs):
        club_url = parse_qs(qs).get("club", [None])[0]
        if not club_url:
            return self._err(400, "Missing club parameter")
        slug = extract_slug(club_url)
        if not slug:
            return self._err(400, "Invalid Ride with GPS club URL")
        try:
            data  = normalise_page(rwgps_get(
                f"https://ridewithgps.com/clubs/{slug}/routes.json?page=1"))
            total = data.get("results_count") or len(data["results"])
            pages = max(1, -(-total // 100))
            self._json({"slug": slug, "total_routes": total, "total_pages": pages})
        except urllib.error.HTTPError as e:
            self._err(e.code, f"Club not found or private (HTTP {e.code})")
        except Exception as e:
            self._err(500, str(e))

    # ── Club page ─────────────────────────────────────────────────────────────
    def _club_page(self, qs):
        params = parse_qs(qs)
        slug   = params.get("slug", [None])[0]
        page   = params.get("page", ["1"])[0]
        if not slug or not re.match(r"^[\w-]+$", slug):
            return self._err(400, "Invalid slug")
        try:
            offset = (int(page) - 1) * 100
            data = normalise_page(rwgps_get(
                f"https://ridewithgps.com/clubs/{slug}/routes.json?offset={offset}&limit=100"))
            self._json(data)
        except urllib.error.HTTPError as e:
            self._err(e.code, f"Page fetch failed (HTTP {e.code})")
        except Exception as e:
            self._err(500, str(e))

    # ── My routes info ────────────────────────────────────────────────────────
    def _my_info(self, qs):
        params  = parse_qs(qs)
        user_id = params.get("user_id", [None])[0]
        if not user_id or not re.match(r"^\d+$", user_id):
            return self._err(400, "Invalid user_id")
        try:
            data  = normalise_page(rwgps_get(
                f"https://ridewithgps.com/users/{user_id}/routes.json?page=1"))
            total = data.get("results_count") or len(data["results"])
            pages = max(1, -(-total // 100))
            self._json({"total_routes": total, "total_pages": pages})
        except urllib.error.HTTPError as e:
            self._err(e.code, f"Could not fetch your routes (HTTP {e.code})")
        except Exception as e:
            self._err(500, str(e))

    # ── My routes page ────────────────────────────────────────────────────────
    def _my_page(self, qs):
        params  = parse_qs(qs)
        user_id = params.get("user_id", [None])[0]
        page    = params.get("page",    ["1"])[0]
        if not user_id or not re.match(r"^\d+$", user_id):
            return self._err(400, "Invalid user_id")
        try:
            data = normalise_page(rwgps_get(
                f"https://ridewithgps.com/users/{user_id}/routes.json?page={page}"))
            self._json(data)
        except urllib.error.HTTPError as e:
            self._err(e.code, f"Page fetch failed (HTTP {e.code})")
        except Exception as e:
            self._err(500, str(e))

    # ── Helpers ───────────────────────────────────────────────────────────────
    def _json(self, obj):
        self._send(200, "application/json", json.dumps(obj).encode())

    def _send(self, code, ctype, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _err(self, code, msg):
        self._send(code, "application/json", json.dumps({"error": msg}).encode())

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"🗺  RouteFinder  →  http://localhost:{PORT}")
    server.serve_forever()
