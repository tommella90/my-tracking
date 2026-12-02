#!/usr/bin/env python3
"""Download new Polar AccessLink API v4 data into data/rawPolarData/.

One-time setup:
  1. Create an API client at https://admin.polaraccesslink.com
     (set a redirect URL, e.g. http://localhost:8080/callback).
  2. Put the credentials in a `.env` file at the repo root (see .env.example):
         POLAR_CLIENT_ID=...
         POLAR_CLIENT_SECRET=...
  3. Run once interactively to grant access and store the refresh token:
         python scripts/download_polar_data.py --login
     (starts a local callback server on the redirect URL, opens the browser,
      captures the authorization code automatically and exchanges it for tokens;
      POLAR_REDIRECT_URI must match the "Authorization redirect URL" registered
      in the client, default http://localhost:8080/callback)
     Manual alternative:
         python scripts/download_polar_data.py --print-authorize-url
         # open the printed URL, approve, copy `code` from the redirect URL
         python scripts/download_polar_data.py --exchange-code <CODE>
  4. From then on the script refreshes access tokens automatically
     (access tokens live 12 h; the refresh token is persisted back to .env).

Usage:
  python scripts/download_polar_data.py                 # incremental sync
  python scripts/download_polar_data.py --from 2026-10-01 --to 2026-11-08
  python scripts/download_polar_data.py --dry-run       # show plan, no writes
  python scripts/download_polar_data.py --unify         # regenerate data/unified after sync

Scheduling (macOS): see scripts/launchd/com.tommella90.my-tracking.polar-download.plist

Notes:
  * Only stdlib is used (no new requirements).
  * Sync state (access token, refresh token, last sync date) is kept in
    data/rawPolarData/.sync_state.json (gitignored with the raw data).
  * Downloaded v4 payloads are stored verbatim as
    `v4_<endpoint>_<from>-<uuid>.json`. They do NOT collide with the
    existing Flow-export files, so scripts/unify_polar_data.py is unaffected.
  * The v4 API only serves the last 90 days of data, and some endpoints cap
    the from/to range (sleep-wake-vectors: 7 d, nightly-recharge: 28 d,
    sleeps: 30 d) — those requests are chunked automatically.
    TODO: once real v4 response shapes are confirmed, add per-endpoint
    adapters (ADAPTERS below) mapping them onto the existing file naming,
    then extend unify_polar_data.py to read them.
  * Env overrides for testing: POLAR_AUTH_BASE, POLAR_API_BASE,
    POLAR_RAW_DIR, POLAR_STATE_FILE, POLAR_ENV_FILE.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RAW_DIR = Path(os.environ.get("POLAR_RAW_DIR", REPO / "data" / "rawPolarData"))
STATE_FILE = Path(os.environ.get("POLAR_STATE_FILE", RAW_DIR / ".sync_state.json"))
ENV_FILE = Path(os.environ.get("POLAR_ENV_FILE", REPO / ".env"))

AUTH_BASE = os.environ.get("POLAR_AUTH_BASE", "https://auth.polar.com").rstrip("/")
API_BASE = os.environ.get("POLAR_API_BASE", "https://www.polaraccesslink.com/v4/data").rstrip("/")

TOKEN_URL = f"{AUTH_BASE}/oauth/token"
AUTHORIZE_URL = f"{AUTH_BASE}/oauth/authorize"

# Rate limits (per docs): 3000 req / 15 min, 100000 req / 24 h.
REQUEST_SLEEP_S = 0.25
MAX_PAGES = 200
OVERLAP_DAYS = 1  # re-fetch this many days before last sync to catch late-arriving samples

# Endpoints to sync. "range" endpoints take ?from=&to= (YYYY-MM-DD).
# Paths per https://www.polar.com/polar-api-v4/ — verify against the
# swagger.yaml linked there when running against the live API.
ENDPOINTS = [
    {"name": "continuous-samples", "path": "/continuous-samples", "params": "range"},  # 24/7 HR
    {"name": "ppi-samples", "path": "/ppi-samples", "params": "range"},                # HRV beats
    {"name": "activity-list", "path": "/activity/list", "params": "range"},            # daily activity
    {"name": "sleeps", "path": "/sleeps", "params": "range", "max_days": 30},
    {"name": "sleep-wake-vectors", "path": "/sleep-wake-vectors", "params": "range", "max_days": 7},
    {"name": "nightly-recharge-results", "path": "/nightly-recharge-results", "params": "range", "max_days": 28},
    {"name": "temperature-measurements", "path": "/temperature-measurements", "params": "range"},
    {"name": "skin-contacts", "path": "/skin-contacts", "params": "range"},
]


def date_windows(frm: str, to: str, max_days: int | None) -> list[tuple[str, str]]:
    """Split the inclusive [frm, to] range into windows of at most max_days days
    (some v4 endpoints reject larger ranges, e.g. sleep-wake-vectors: 7 days)."""
    if not max_days:
        return [(frm, to)]
    start, end = date.fromisoformat(frm), date.fromisoformat(to)
    windows = []
    w_start = start
    while w_start <= end:
        w_end = min(w_start + timedelta(days=max_days - 1), end)
        windows.append((w_start.isoformat(), w_end.isoformat()))
        w_start = w_end + timedelta(days=1)
    return windows


class FetchError(Exception):
    """One endpoint failed; other endpoints can still proceed."""

# Optional per-endpoint response adapters (v4 payload -> Flow-export shape).
# Identity by default; fill in after inspecting real v4 responses.
ADAPTERS: dict = {}


# --------------------------------------------------------------------- env
def load_env(path: Path) -> dict:
    env = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip()
    return env


def save_env_value(path: Path, key: str, value: str) -> None:
    """Set KEY=value in the .env file (create if missing)."""
    lines = path.read_text().splitlines() if path.exists() else []
    prefix = f"{key}="
    for i, line in enumerate(lines):
        if line.startswith(prefix):
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n")


def config() -> dict:
    env = {**load_env(ENV_FILE), **os.environ}  # real env wins over .env

    def norm(s: str) -> str:
        return s.replace(" ", "").replace("_", "").lower()

    def pick(*keys):
        targets = {norm(k) for k in keys}
        for k, v in env.items():
            if norm(k) in targets and v:
                return v
        return ""

    # Accept POLAR_CLIENT_ID, Client_ID, "Client ID", etc. (normalized match)
    return {
        "client_id": pick("POLAR_CLIENT_ID", "CLIENTID"),
        "client_secret": pick("POLAR_CLIENT_SECRET", "CLIENTSECRET"),
        "refresh_token": pick("POLAR_REFRESH_TOKEN", "REFRESHTOKEN"),
    }


# ------------------------------------------------------------------- state
def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except json.JSONDecodeError:
            pass
    return {}


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))


# ------------------------------------------------------------------- http
def _make_opener():
    """HTTPS opener using certifi's CA bundle when available — framework
    Pythons on macOS often ship without system CA certs, which otherwise
    causes SSLCertVerificationError."""
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = ssl.create_default_context()
    return urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx))


_OPENER = _make_opener()


def http_json(method: str, url: str, token: str | None = None,
              data: dict | None = None, basic: tuple[str, str] | None = None):
    body = None
    headers = {"Accept": "application/json"}
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if basic:
        cred = base64.b64encode(f"{basic[0]}:{basic[1]}".encode()).decode()
        headers["Authorization"] = f"Basic {cred}"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with _OPENER.open(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode() or "null")
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        return e.code, {"error": detail}
    except urllib.error.URLError as e:
        raise SystemExit(
            f"Network/SSL error calling {url}: {e.reason}\n"
            "If this is CERTIFICATE_VERIFY_FAILED, install CA certs for your Python "
            "(e.g. `pip install certifi` in the venv, or run 'Install Certificates.command' "
            "from the Python.org installer) or set SSL_CERT_FILE to a cacert.pem."
        )


# ------------------------------------------------------------------- auth
def authorize_url(cfg: dict) -> str:
    # Exact v4 scope names (per https://www.polar.com/polar-api-v4/#scopes).
    # Declare these on the client at admin.polaraccesslink.com as well.
    scope = (
        "activity:read continuous_samples:read ppi_data:read sleep:read "
        "nightly_recharge:read temperature_measurement:read skin_contact:read "
        "profile:read devices:read"
    )
    q = urllib.parse.urlencode({
        "client_id": cfg["client_id"],
        "response_type": "code",
        "scope": scope,
        "redirect_uri": os.environ.get("POLAR_REDIRECT_URI", "http://localhost:8080/callback"),
    })
    return f"{AUTHORIZE_URL}?{q}"


def print_authorize_url(cfg: dict) -> None:
    print(f"Open this URL in a browser, approve access, then copy the "
          f"`code` parameter from the redirect URL:\n\n{authorize_url(cfg)}\n")


def login_interactive(cfg: dict) -> dict:
    """Full local OAuth2 flow: serve the redirect URL on localhost, open the
    browser, wait for the callback, exchange the code for tokens."""
    redirect = os.environ.get("POLAR_REDIRECT_URI", "http://localhost:8080/callback")
    parsed = urllib.parse.urlparse(redirect)
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    result: dict = {}

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" in q:
                result["code"] = q["code"][0]
            if "error" in q:
                result["error"] = q["error"][0]
            body = (b"<html><body><h2>Authorization received.</h2>"
                    b"<p>Close this tab and return to the terminal.</p></body></html>")
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", port), CallbackHandler)
    url = authorize_url(cfg)
    print(f"Opening browser for Polar consent...\nIf it does not open, use:\n\n{url}\n")
    print(f"Waiting for the redirect to {redirect} (timeout 5 min) ...")
    webbrowser.open(url)
    server.timeout = 300
    while "code" not in result and "error" not in result:
        server.handle_request()
    server.server_close()
    if "error" in result:
        raise SystemExit(f"Authorization failed: {result['error']}")
    return exchange_code(cfg, result["code"])


def store_tokens(resp: dict) -> None:
    state = load_state()
    state["access_token"] = resp["access_token"]
    state["expires_at"] = time.time() + int(resp.get("expires_in", 43199))
    if resp.get("refresh_token"):
        state["refresh_token"] = resp["refresh_token"]
        save_env_value(ENV_FILE, "POLAR_REFRESH_TOKEN", resp["refresh_token"])
    save_state(state)


def check(cfg: dict, state: dict) -> None:
    """Verify config, refresh token and API reachability (no data downloaded)."""
    print(f"client_id:     {'OK (' + cfg['client_id'][:8] + '...)' if cfg['client_id'] else 'MISSING'}")
    print(f"client_secret: {'OK' if cfg['client_secret'] else 'MISSING'}")
    rt = state.get("refresh_token") or cfg["refresh_token"]
    if not rt:
        print("refresh_token: none yet -> run: python scripts/download_polar_data.py --login")
        print(f"consent URL: {authorize_url(cfg)}")
        return
    print("refresh_token: OK -> refreshing access token ...")
    resp = refresh_access_token(cfg, rt)
    state["access_token"] = resp["access_token"]
    state["expires_at"] = time.time() + int(resp.get("expires_in", 43199))
    if resp.get("refresh_token"):
        state["refresh_token"] = resp["refresh_token"]
        save_env_value(ENV_FILE, "POLAR_REFRESH_TOKEN", resp["refresh_token"])
    save_state(state)
    print("access token:  OK")
    status, me = http_json("GET", f"{API_BASE}/users/me", token=state["access_token"])
    if status == 401:
        print("API check:      FAIL (HTTP 401 — token rejected)")
        raise SystemExit(1)
    print(f"API check:      OK (GET /users/me -> HTTP {status}: {json.dumps(me)[:160]})")


def exchange_code(cfg: dict, code: str) -> dict:
    status, resp = http_json("POST", TOKEN_URL, basic=(cfg["client_id"], cfg["client_secret"]),
                             data={"grant_type": "authorization_code", "code": code,
                                   "redirect_uri": os.environ.get("POLAR_REDIRECT_URI", "http://localhost:8080/callback")})
    if status != 200 or "access_token" not in resp:
        raise SystemExit(f"Code exchange failed (HTTP {status}): {resp}")
    return resp


def refresh_access_token(cfg: dict, refresh_token: str) -> dict:
    status, resp = http_json("POST", TOKEN_URL, basic=(cfg["client_id"], cfg["client_secret"]),
                             data={"grant_type": "refresh_token", "refresh_token": refresh_token})
    if status != 200 or "access_token" not in resp:
        raise SystemExit(f"Token refresh failed (HTTP {status}): {resp}\n"
                         "Re-run --exchange-code with a fresh authorization code.")
    return resp


def get_access_token(cfg: dict, state: dict) -> str:
    """Return a valid access token, refreshing via the refresh token if needed."""
    expires_at = state.get("expires_at", 0)
    if state.get("access_token") and time.time() < expires_at - 60:
        return state["access_token"]
    token_resp = refresh_access_token(cfg, state.get("refresh_token") or cfg["refresh_token"])
    state["access_token"] = token_resp["access_token"]
    state["expires_at"] = time.time() + int(token_resp.get("expires_in", 43199))
    if token_resp.get("refresh_token"):
        state["refresh_token"] = token_resp["refresh_token"]
        save_env_value(ENV_FILE, "POLAR_REFRESH_TOKEN", token_resp["refresh_token"])
    return state["access_token"]


# ------------------------------------------------------------------- sync
def fetch_endpoint(token: str, ep: dict, frm: str, to: str, dry_run: bool) -> list[tuple[str, object]]:
    """GET one endpoint (following `next` pagination). Returns [(filename, payload)]."""
    query = {"from": frm, "to": to} if ep["params"] == "range" else {}
    url = f"{API_BASE}{ep['path']}"
    if query:
        url += "?" + urllib.parse.urlencode(query)
    out = []
    page = 0
    while url and page < MAX_PAGES:
        if dry_run:
            print(f"  [dry-run] GET {url}")
            return [(f"v4_{ep['name']}_{frm}-{uuid.uuid4().hex}.json", {"dry_run": True})]
        for attempt in range(4):
            status, payload = http_json("GET", url, token=token)
            if status == 429:
                wait = REQUEST_SLEEP_S * (2 ** attempt)
                print(f"  rate limited on {ep['name']}, waiting {wait:.1f}s")
                time.sleep(wait)
                continue
            if status != 200:
                raise FetchError(f"GET {url} failed (HTTP {status}): {payload}")
            break
        else:
            raise FetchError(f"GET {url} kept getting rate limited")
        adapt = ADAPTERS.get(ep["name"])
        if adapt:
            payload = adapt(payload)
        out.append((f"v4_{ep['name']}_{frm}-{uuid.uuid4().hex}.json", payload))
        page += 1
        url = payload.get("next") if isinstance(payload, dict) else None
        time.sleep(REQUEST_SLEEP_S)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--login", action="store_true", help="interactive local OAuth2 login: opens browser, captures code, stores tokens, exits")
    ap.add_argument("--check", action="store_true", help="verify credentials, refresh token and API access; exit")
    ap.add_argument("--print-authorize-url", action="store_true", help="print the OAuth2 consent URL and exit")
    ap.add_argument("--exchange-code", metavar="CODE", help="exchange a one-time authorization code for tokens and exit")
    ap.add_argument("--from", dest="frm", help="start date YYYY-MM-DD (default: last sync - overlap)")
    ap.add_argument("--to", help="end date YYYY-MM-DD (default: today)")
    ap.add_argument("--dry-run", action="store_true", help="print planned requests, write nothing")
    ap.add_argument("--unify", action="store_true", help="run scripts/unify_polar_data.py after a successful sync")
    args = ap.parse_args()

    cfg = config()
    if not cfg["client_id"] or not cfg["client_secret"]:
        raise SystemExit("POLAR_CLIENT_ID / POLAR_CLIENT_SECRET missing — create a client at "
                         "https://admin.polaraccesslink.com and put them in .env (see .env.example)")
    if args.login:
        store_tokens(login_interactive(cfg))
        print("Tokens stored. Future runs will refresh automatically.")
        return
    if args.check:
        check(cfg, load_state())
        return
    if args.print_authorize_url:
        print_authorize_url(cfg)
        return
    if args.exchange_code:
        store_tokens(exchange_code(cfg, args.exchange_code))
        print("Tokens stored. Future runs will refresh automatically.")
        return

    to = args.to or date.today().isoformat()
    state = load_state()
    if args.frm:
        frm = args.frm
    elif state.get("last_sync"):
        frm = (date.fromisoformat(state["last_sync"]) - timedelta(days=OVERLAP_DAYS)).isoformat()
    else:
        frm = (date.today() - timedelta(days=30)).isoformat()  # first run: last 30 days
    if frm > to:
        print(f"Nothing to do: from={frm} > to={to}")
        return

    if not args.dry_run:
        rt = state.get("refresh_token") or cfg["refresh_token"]
        has_token = state.get("access_token") and time.time() < state.get("expires_at", 0) - 60
        if not rt and not has_token:
            raise SystemExit("No refresh token yet — run the one-time login first:\n"
                             "  python scripts/download_polar_data.py --login")
    token = None if args.dry_run else get_access_token(cfg, state)
    print(f"Syncing {frm} -> {to} ({len(ENDPOINTS)} endpoints)")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    written = 0
    failed = []
    for ep in ENDPOINTS:
        try:
            pages = []
            for w_frm, w_to in date_windows(frm, to, ep.get("max_days")):
                pages.extend(fetch_endpoint(token, ep, w_frm, w_to, args.dry_run))
                time.sleep(REQUEST_SLEEP_S)
        except FetchError as e:
            print(f"  WARNING: {ep['name']} failed: {e}")
            failed.append(ep["name"])
            continue
        for filename, payload in pages:
            if args.dry_run:
                continue
            (RAW_DIR / filename).write_text(json.dumps(payload, indent=2))
            written += 1
            n = ""
            if isinstance(payload, dict):
                for v in payload.values():
                    if isinstance(v, list):
                        n = f" ({len(v)} entries)"
                        break
            print(f"  saved {filename}{n}")

    if not args.dry_run:
        if failed:
            # keep last_sync unchanged so the next run retries the failed range
            print(f"Done with errors: {written} file(s) written; failed endpoints: "
                  f"{', '.join(failed)} (last_sync NOT advanced, will retry next run)")
            save_state(state)
            raise SystemExit(1)
        state["last_sync"] = to
        save_state(state)
        print(f"Done: {written} file(s) written, last_sync={to}")
        if args.unify:
            import subprocess
            print("Regenerating data/unified ...")
            subprocess.run([sys.executable, str(REPO / "scripts" / "unify_polar_data.py")], check=True)
    else:
        print("Dry run complete — no files written.")


if __name__ == "__main__":
    main()
