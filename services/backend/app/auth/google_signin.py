from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Callable

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from google.auth import exceptions as google_auth_exceptions
from google.auth import jwt as google_jwt

from app.core.cred_store import delete_secret, read_secret, store_secret
from app.core.events import EventBus
from app.db.database import Database, utc_now_iso

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
SIGNIN_SCOPES = "openid email profile"
CALLBACK_TIMEOUT_SEC = 120

_REDACT_PATTERNS = (
    (re.compile(r"GOCSPX-[A-Za-z0-9_-]+"), "[REDACTED_SECRET]"),
    (re.compile(r"(code|client_secret|access_token|id_token|refresh_token|code_verifier)=([^&\s]+)"), r"\1=[REDACTED]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "[REDACTED_JWT]"),
)


def _redact_text(text: str) -> str:
    out = str(text or "")
    for rx, repl in _REDACT_PATTERNS:
        out = rx.sub(repl, out)
    return out


def generate_pkce_pair() -> tuple[str, str]:
    """Generate RFC 7636 PKCE verifier and S256 challenge."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def _b64uint(val: str) -> int:
    padded = val + "=" * (-len(val) % 4)
    return int.from_bytes(base64.urlsafe_b64decode(padded.encode("ascii")), "big")


def jwks_to_pem_map(jwks_payload: dict[str, Any]) -> dict[str, bytes]:
    """Convert a JWK Set (`{"keys": [...]}`) into {kid: PEM bytes} via cryptography."""
    pem_map: dict[str, bytes] = {}
    for idx, key in enumerate(jwks_payload.get("keys") or []):
        if not isinstance(key, dict) or key.get("kty") != "RSA":
            continue
        n_b64 = key.get("n")
        e_b64 = key.get("e")
        if not n_b64 or not e_b64:
            continue
        kid = str(key.get("kid") or f"k{idx}")
        pub = rsa.RSAPublicNumbers(_b64uint(str(e_b64)), _b64uint(str(n_b64))).public_key()
        pem = pub.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        pem_map[kid] = pem
    return pem_map


def classify_google_error(raw_code: str, detail: str = "") -> tuple[str, str]:
    """Translate OAuth/JWT/network failure codes into clear user-facing English messages."""
    low = f"{raw_code} {detail}".lower()
    if "access_denied" in low:
        return "access_denied", "Google sign-in was cancelled because access was denied."
    if "org_internal" in low or "access_not_configured" in low or "disallowed_useragent" in low or "test user" in low:
        return "not_test_user", "This Google account is not allowed for MONDAY yet. Add it under Test users in Google Cloud OAuth consent screen."
    if "email_not_verified" in low or "unverified" in low:
        return "unverified_email", "This Google account's email address is not verified. Use a verified Google account."
    if "invalid_client" in low or "unauthorized_client" in low or "client_secret" in low:
        return "bad_client", "The Google OAuth Client ID or Client Secret is invalid. Check your Desktop app credentials."
    if "expired" in low or "too early" in low or "clock" in low or "iat" in low:
        if "clock" in low or "too early" in low or "future" in low:
            return "clock_skew", "Your computer's clock appears out of sync with Google's servers. Sync Windows time and try again."
        return "token_validation_failed", "The Google sign-in token expired or failed validation. Please try again."
    if "nonce" in low or "signature" in low or "issuer" in low or "audience" in low or "malformed" in low or "wrong segment" in low:
        return "token_validation_failed", "Google ID token verification failed security checks. Please try signing in again."
    if "port" in low or "address already in use" in low or "10048" in low:
        return "port_in_use", "Could not start the local sign-in callback listener because the port was busy. Try again."
    if "timeout" in low or "timed out" in low or "closed" in low:
        return "browser_closed", "Sign-in was not completed (browser closed or 2-minute timeout reached). Try again when ready."
    if "connect" in low or "network" in low or "dns" in low or "name or service not known" in low or "getaddrinfo" in low:
        return "no_internet", "No internet connection or unable to reach Google servers. Check your network and try again."
    return "auth_error", _redact_text(detail) or "Google sign-in could not be completed. Please try again."


class GoogleSignInService:
    """
    Real OAuth 2.0 Authorization Code + PKCE (`S256`) + OIDC (`nonce` + `state` + JWKS verification)
    sign-in flow for the MONDAY desktop account.

    Client ID -> `connectors/connectors.config.json` (git-ignored)
    Client Secret -> Windows Credential Manager (`MONDAY/google_signin/client_secret`)
    Tokens are validated in-memory only and discarded immediately after profile creation.
    """

    def __init__(
        self,
        *,
        db: Database,
        event_bus: EventBus,
        repo_root: Path,
        avatar_dir: Path | None = None,
        timeout_seconds: int = CALLBACK_TIMEOUT_SEC,
        jwks_fetcher: Callable[[], dict[str, Any]] | None = None,
        token_exchanger: Callable[[dict[str, str]], dict[str, Any]] | None = None,
    ) -> None:
        self.db = db
        self.event_bus = event_bus
        self.repo_root = Path(repo_root)
        self.avatar_dir = Path(avatar_dir) if avatar_dir else (db.db_path.parent / "avatars")
        self.avatar_dir.mkdir(parents=True, exist_ok=True)
        self.timeout_seconds = max(1, int(timeout_seconds))
        self._jwks_fetcher = jwks_fetcher
        self._token_exchanger = token_exchanger

        self._lock = threading.Lock()
        self._server: http.server.HTTPServer | None = None
        self._server_thread: threading.Thread | None = None
        self._timeout_timer: threading.Timer | None = None
        self._active_auth_url: str = ""
        self._status: dict[str, Any] = {"state": "ready", "error": "", "code": ""}
        self._logs: list[dict[str, str]] = []
        self._jwks_cache: tuple[dict[str, bytes], float] = ({}, 0.0)
        self._last_test_pkce: dict[str, str] = {}
        self._loop: Any = None

    def set_event_loop(self, loop: Any) -> None:
        self._loop = loop

    def _emit_status(self) -> None:
        if self._loop and not self._loop.is_closed():
            import asyncio
            try:
                asyncio.run_coroutine_threadsafe(
                    self.event_bus.emit("google_signin_updated", self.get_status()),
                    self._loop,
                )
            except Exception:
                pass

    def _config_path(self) -> Path:
        env_path = os.getenv("MONDAY_CONNECTORS_CONFIG")
        if env_path:
            return Path(env_path)
        return self.repo_root / "connectors" / "connectors.config.json"

    def _read_config(self) -> dict[str, Any]:
        p = self._config_path()
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return {}

    def _write_config(self, data: dict[str, Any]) -> None:
        p = self._config_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def get_client_config(self) -> dict[str, Any]:
        cfg = self._read_config()
        gs = cfg.get("google_signin") if isinstance(cfg.get("google_signin"), dict) else {}
        cid = str(gs.get("client_id") or os.getenv("MONDAY_GOOGLE_DESKTOP_CLIENT_ID") or "").strip()
        has_secret = bool((read_secret("google_signin/client_secret") or "").strip())
        return {
            "client_id": cid,
            "has_client_secret": has_secret,
            "configured": bool(cid),
            "config_file": str(self._config_path()),
        }

    def save_client_config(self, *, client_id: str | None = None, client_secret: str | None = None) -> dict[str, Any]:
        if client_id is not None:
            cfg = self._read_config()
            gs = cfg.get("google_signin") if isinstance(cfg.get("google_signin"), dict) else {}
            gs["client_id"] = client_id.strip()
            # Explicitly forbid storing client_secret in JSON config
            gs.pop("client_secret", None)
            cfg["google_signin"] = gs
            self._write_config(cfg)
            self._log("info", "Saved Google sign-in Client ID to connectors.config.json.")
        if client_secret is not None:
            sec = client_secret.strip()
            if sec:
                store_secret("google_signin/client_secret", sec, username="google_signin_client")
                self._log("info", "Saved Google sign-in Client Secret to Windows Credential Manager.")
            else:
                delete_secret("google_signin/client_secret")
                self._log("info", "Cleared Google sign-in Client Secret from Windows Credential Manager.")
        return self.get_client_config()

    def _log(self, level: str, message: str) -> None:
        entry = {
            "ts": utc_now_iso(),
            "level": level,
            "message": _redact_text(message)[:400],
        }
        self._logs.append(entry)
        if len(self._logs) > 80:
            self._logs = self._logs[-80:]

    def get_status(self) -> dict[str, Any]:
        cfg = self.get_client_config()
        profile = self.db.get_active_account()
        state = self._status.get("state", "ready")
        if state == "ready" and not cfg["configured"]:
            state = "missing_setup"
        return {
            "state": state,
            "code": self._status.get("code", ""),
            "error": self._status.get("error", ""),
            "configured": cfg["configured"],
            "client_id": cfg["client_id"],
            "has_client_secret": cfg["has_client_secret"],
            "signed_in": bool(profile),
            "profile": {
                "sub": profile["sub"],
                "name": profile["name"],
                "email": profile["email"],
                "has_avatar": bool(profile.get("avatar_path") and Path(str(profile["avatar_path"])).exists()),
                "signed_in_at": profile["signed_in_at"],
            } if profile else None,
            "logs": list(self._logs[-25:]),
        }

    def get_avatar_path(self) -> Path | None:
        prof = self.db.get_active_account()
        if not prof:
            return None
        raw = str(prof.get("avatar_path") or "").strip()
        if not raw:
            return None
        p = Path(raw)
        return p if p.exists() and p.is_file() else None

    def _fetch_and_cache_jwks(self, force_refresh: bool = False) -> dict[str, bytes]:
        cached_map, expires_at = self._jwks_cache
        now = time.monotonic()
        if not force_refresh and cached_map and now < expires_at:
            return cached_map

        ttl = 3600.0
        if self._jwks_fetcher is not None:
            jwks_data = self._jwks_fetcher()
        else:
            resp = httpx.get(GOOGLE_JWKS_URL, timeout=8.0)
            resp.raise_for_status()
            jwks_data = resp.json()
            cc = str(resp.headers.get("Cache-Control") or "")
            m = re.search(r"max-age=(\d+)", cc)
            if m:
                ttl = max(60.0, float(m.group(1)))

        pem_map = jwks_to_pem_map(jwks_data)
        if not pem_map:
            raise ValueError("No valid RSA public keys found in Google JWKS.")
        self._jwks_cache = (pem_map, now + ttl)
        return pem_map

    def validate_id_token(
        self,
        raw_id_token: str,
        *,
        client_id: str,
        expected_nonce: str,
        clock_skew_seconds: int = 15,
    ) -> dict[str, Any]:
        """
        Validate OIDC ID token using Google's JWKS + `google.auth.jwt.decode`.
        Checks RSA signature, `iss`, `aud`, `exp`, `nonce`, and `email_verified`.
        """
        header = google_jwt.decode_header(raw_id_token)
        kid = str(header.get("kid") or "")
        pem_map = self._fetch_and_cache_jwks(force_refresh=False)
        if kid and kid not in pem_map:
            pem_map = self._fetch_and_cache_jwks(force_refresh=True)

        certs = pem_map
        try:
            claims = dict(
                google_jwt.decode(
                    raw_id_token,
                    certs=certs,
                    audience=client_id,
                    clock_skew_in_seconds=clock_skew_seconds,
                )
            )
        except google_auth_exceptions.MalformedError as exc:
            msg = str(exc)
            if "expired" in msg.lower():
                raise ValueError("Token expired") from exc
            if "too early" in msg.lower():
                raise ValueError("Token used too early (clock skew)") from exc
            raise ValueError(f"Token validation failed: {msg}") from exc
        except Exception as exc:
            raise ValueError(f"Token signature or claim verification failed: {exc}") from exc

        iss = str(claims.get("iss") or "")
        if iss not in GOOGLE_ISSUERS:
            raise ValueError("Invalid token issuer")

        aud = claims.get("aud")
        if aud != client_id:
            raise ValueError("Wrong token audience")

        tok_nonce = str(claims.get("nonce") or "")
        if not tok_nonce or not secrets.compare_digest(tok_nonce.encode("utf-8"), expected_nonce.encode("utf-8")):
            raise ValueError("Invalid token nonce")

        if claims.get("email_verified") is not True:
            raise ValueError("unverified account email_verified is not true")

        sub = str(claims.get("sub") or "").strip()
        email = str(claims.get("email") or "").strip()
        if not sub or not email:
            raise ValueError("ID token missing sub or email")

        return claims

    def _download_avatar(self, sub: str, picture_url: str) -> str:
        url = (picture_url or "").strip()
        if not url.startswith("https://") or os.getenv("PYTEST_CURRENT_TEST"):
            return ""
        try:
            resp = httpx.get(url, timeout=6.0, follow_redirects=True)
            if resp.status_code == 200 and 32 < len(resp.content) < 2_000_000:
                ct = str(resp.headers.get("Content-Type") or "").lower()
                ext = ".png" if "png" in ct else ".jpg"
                sub_hash = hashlib.sha256(sub.encode("utf-8")).hexdigest()[:16]
                target = self.avatar_dir / f"avatar_{sub_hash}{ext}"
                target.write_bytes(resp.content)
                return str(target)
        except Exception:
            pass
        return ""

    def _stop_server_and_timer(self) -> None:
        if self._timeout_timer:
            self._timeout_timer.cancel()
            self._timeout_timer = None
        srv = self._server
        self._server = None
        if srv is not None:
            threading.Thread(target=self._shutdown_http_server, args=(srv,), daemon=True).start()

    @staticmethod
    def _shutdown_http_server(srv: http.server.HTTPServer) -> None:
        try:
            srv.shutdown()
        except Exception:
            pass
        try:
            srv.server_close()
        except Exception:
            pass

    def _exchange_code_sync(
        self,
        *,
        code: str,
        verifier: str,
        redirect_uri: str,
        client_id: str,
        client_secret: str,
        expected_nonce: str,
    ) -> None:
        try:
            payload: dict[str, str] = {
                "code": code,
                "client_id": client_id,
                "code_verifier": verifier,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            }
            if client_secret:
                payload["client_secret"] = client_secret

            self._log("info", "Exchanging authorization code for OIDC ID token...")
            if self._token_exchanger is not None:
                data = self._token_exchanger(payload)
            else:
                resp = httpx.post(GOOGLE_TOKEN_URL, data=payload, timeout=12.0)
                data = resp.json() if resp.content else {}
                if resp.status_code != 200:
                    err_code = str(data.get("error") or f"http_{resp.status_code}")
                    err_desc = str(data.get("error_description") or f"HTTP {resp.status_code}")
                    c, msg = classify_google_error(err_code, err_desc)
                    self._status = {"state": "error", "code": c, "error": msg}
                    self._log("error", f"Token exchange rejected ({c}): {msg}")
                    return

            raw_id_token = str(data.get("id_token") or "").strip()
            if not raw_id_token:
                self._status = {
                    "state": "error",
                    "code": "token_validation_failed",
                    "error": "Google did not return an ID token.",
                }
                self._log("error", "Token exchange response did not include an id_token.")
                return

            self._log("info", "Verifying ID token signature (JWKS), issuer, audience, expiry, and nonce...")
            claims = self.validate_id_token(
                raw_id_token,
                client_id=client_id,
                expected_nonce=expected_nonce,
            )
            # Token strings intentionally not stored after validation
            del raw_id_token
            data.pop("id_token", None)
            data.pop("access_token", None)

            sub = str(claims["sub"])
            email = str(claims["email"])
            name = str(claims.get("name") or email.split("@")[0])
            picture_url = str(claims.get("picture") or "")
            avatar_path = self._download_avatar(sub, picture_url)

            # Migrate legacy random composio/user id to stable Google sub
            old_composio_user = (read_secret("composio/user") or "").strip()
            if old_composio_user and old_composio_user != sub:
                self.db.record_connector_identity_migration(old_composio_user, sub)
            store_secret("composio/user", sub, username=email)

            self.db.switch_to_google_profile(
                sub=sub,
                name=name,
                email=email,
                picture_url=picture_url,
                avatar_path=avatar_path,
            )
            self._status = {"state": "success", "code": "", "error": ""}
            self._log("info", "Google sign-in verified and profile saved locally (no tokens stored).")
            self._emit_status()
        except httpx.RequestError as exc:
            c, msg = classify_google_error("network", str(exc))
            self._status = {"state": "error", "code": c, "error": msg}
            self._log("error", f"Network failure during token exchange: {msg}")
            self._emit_status()
        except Exception as exc:
            c, msg = classify_google_error(str(exc), str(exc))
            self._status = {"state": "error", "code": c, "error": msg}
            self._log("error", f"Sign-in validation failed ({c}): {msg}")
            self._emit_status()

    def start_pkce_flow(self, *, bind_port: int = 0) -> dict[str, Any]:
        """Start OAuth 2.0 Authorization Code + PKCE (S256) flow via system browser and loopback redirect."""
        with self._lock:
            cfg = self.get_client_config()
            client_id = cfg["client_id"]
            if not client_id:
                self._status = {
                    "state": "missing_setup",
                    "code": "missing_client_id",
                    "error": "Google sign-in is not configured. Add a Desktop OAuth Client ID first.",
                }
                self._log("warn", "Start requested without Google Desktop Client ID configured.")
                return {"started": False, "missing_setup": True, "reason": self._status["error"]}

            if self._server is not None:
                self._log("info", "Previous browser sign-in still waiting; reopening active window.")
                if self._active_auth_url and not os.getenv("PYTEST_CURRENT_TEST") and os.getenv("MONDAY_DISABLE_BROWSER_OPEN") != "1":
                    webbrowser.open(self._active_auth_url)
                return {"started": True, "already_waiting": True, "auth_url": self._active_auth_url}

            verifier, challenge = generate_pkce_pair()
            state = secrets.token_urlsafe(24)
            nonce = secrets.token_urlsafe(24)
            client_secret = (read_secret("google_signin/client_secret") or "").strip()
            service_ref = self

            class _SignInCallbackHandler(http.server.BaseHTTPRequestHandler):
                def do_GET(self) -> None:
                    parsed = urllib.parse.urlparse(self.path)
                    qs = urllib.parse.parse_qs(parsed.query)
                    recv_state = (qs.get("state") or [""])[0]
                    if parsed.path != "/callback" or not recv_state or not secrets.compare_digest(
                        recv_state.encode("utf-8"), state.encode("utf-8")
                    ):
                        service_ref._status = {
                            "state": "error",
                            "code": "invalid_state",
                            "error": "Rejected OAuth callback due to mismatched security state.",
                        }
                        service_ref._log("error", "Rejected callback due to missing/mismatched state parameter.")
                        service_ref._emit_status()
                        self.send_response(400)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.end_headers()
                        self.wfile.write(b"<html><body><h3>Sign-in state mismatch</h3><p>Return to MONDAY and try again.</p></body></html>")
                        service_ref._stop_server_and_timer()
                        return

                    if "error" in qs:
                        raw_err = str((qs.get("error") or [""])[0])
                        raw_desc = str((qs.get("error_description") or [""])[0])
                        c, msg = classify_google_error(raw_err, raw_desc)
                        service_ref._status = {"state": "error", "code": c, "error": msg}
                        service_ref._log("error", f"Google callback returned error ({c}): {msg}")
                        service_ref._emit_status()
                        self.send_response(400)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.end_headers()
                        self.wfile.write(b"<html><body><h3>Google sign-in was not completed</h3><p>Return to MONDAY to try again.</p></body></html>")
                        service_ref._stop_server_and_timer()
                        return

                    code = str((qs.get("code") or [""])[0])
                    if not code:
                        service_ref._status = {
                            "state": "error",
                            "code": "missing_code",
                            "error": "Google did not return an authorization code.",
                        }
                        service_ref._log("error", "Callback arrived without authorization code.")
                        service_ref._emit_status()
                        self.send_response(400)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.end_headers()
                        self.wfile.write(b"<html><body><h3>Sign-in failed</h3><p>Return to MONDAY.</p></body></html>")
                        service_ref._stop_server_and_timer()
                        return

                    redirect_uri_cb = f"http://127.0.0.1:{self.server.server_port}/callback"
                    service_ref._exchange_code_sync(
                        code=code,
                        verifier=verifier,
                        redirect_uri=redirect_uri_cb,
                        client_id=client_id,
                        client_secret=client_secret,
                        expected_nonce=nonce,
                    )
                    ok = service_ref._status.get("state") == "success"
                    self.send_response(200 if ok else 400)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    if ok:
                        self.wfile.write(
                            b"<html><body style='font-family:system-ui;padding:32px;text-align:center'>"
                            b"<h2>You're signed in, return to MONDAY</h2>"
                            b"<p>You can close this browser tab now.</p>"
                            b"</body></html>"
                        )
                    else:
                        self.wfile.write(
                            b"<html><body style='font-family:system-ui;padding:32px;text-align:center'>"
                            b"<h2>Sign-in could not be verified</h2>"
                            b"<p>Return to MONDAY to see details and try again.</p>"
                            b"</body></html>"
                        )
                    service_ref._stop_server_and_timer()

                def log_message(self, format: str, *args: Any) -> None:
                    return

            try:
                server = http.server.HTTPServer(("127.0.0.1", bind_port), _SignInCallbackHandler)
            except OSError as exc:
                c, msg = classify_google_error("port_in_use", str(exc))
                self._status = {"state": "error", "code": c, "error": msg}
                self._log("error", msg)
                return {"started": False, "code": c, "reason": msg}

            redirect_uri = f"http://127.0.0.1:{server.server_port}/callback"
            params = {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": SIGNIN_SCOPES,
                "state": state,
                "nonce": nonce,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "prompt": "select_account",
            }
            auth_url = f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}"
            self._server = server
            self._active_auth_url = auth_url
            self._status = {"state": "waiting", "code": "", "error": ""}
            self._last_test_pkce = {
                "state": state,
                "nonce": nonce,
                "code_challenge": challenge,
                "code_verifier": verifier,
            } if os.getenv("PYTEST_CURRENT_TEST") else {}
            self._log("info", f"Started loopback callback listener on 127.0.0.1:{server.server_port}/callback (PKCE S256).")
            self._emit_status()

            def _on_timeout() -> None:
                with self._lock:
                    if self._status.get("state") == "waiting":
                        c, msg = classify_google_error("timeout", "2-minute sign-in timeout")
                        self._status = {"state": "error", "code": c, "error": msg}
                        self._log("warn", msg)
                        self._stop_server_and_timer()
                        self._emit_status()

            timer = threading.Timer(self.timeout_seconds, _on_timeout)
            timer.daemon = True
            self._timeout_timer = timer
            timer.start()

            def _serve() -> None:
                try:
                    server.serve_forever(poll_interval=0.05)
                finally:
                    try:
                        server.server_close()
                    except Exception:
                        pass

            self._server_thread = threading.Thread(target=_serve, daemon=True)
            self._server_thread.start()

            if not os.getenv("PYTEST_CURRENT_TEST") and os.getenv("MONDAY_DISABLE_BROWSER_OPEN") != "1":
                webbrowser.open(auth_url)
                self._log("info", "Opened system browser for Google account chooser.")

            return {
                "started": True,
                "redirect_uri": redirect_uri,
                "auth_url": auth_url,
            }

    def reopen_browser(self) -> dict[str, Any]:
        if self._status.get("state") != "waiting" or not self._active_auth_url:
            return {"ok": False, "reason": "No Google sign-in attempt is currently waiting."}
        if not os.getenv("PYTEST_CURRENT_TEST") and os.getenv("MONDAY_DISABLE_BROWSER_OPEN") != "1":
            webbrowser.open(self._active_auth_url)
        self._log("info", "Reopened browser at Google account chooser.")
        return {"ok": True}

    def cancel_flow(self) -> dict[str, Any]:
        with self._lock:
            was_waiting = self._server is not None
            self._stop_server_and_timer()
            self._active_auth_url = ""
            cfg = self.get_client_config()
            self._status = {
                "state": "ready" if cfg["configured"] else "missing_setup",
                "code": "",
                "error": "",
            }
            if was_waiting:
                self._log("info", "Google sign-in cancelled by user; loopback listener shut down.")
            self._emit_status()
        return self.get_status()

    def sign_out(self, *, disconnect_apps: bool = True) -> dict[str, Any]:
        self._stop_server_and_timer()
        self.db.sign_out_profile(disconnect_apps=disconnect_apps)
        if disconnect_apps:
            for key in ("google_oauth", "gmail_oauth", "outlook_oauth", "account_session", "composio/user"):
                delete_secret(key)
        cfg = self.get_client_config()
        self._status = {
            "state": "ready" if cfg["configured"] else "missing_setup",
            "code": "",
            "error": "",
        }
        self._log("info", f"Signed out cleanly ({'disconnected apps' if disconnect_apps else 'kept app connections'}).")
        self._emit_status()
        return {"signed_out": True, "disconnected_apps": disconnect_apps}

    def delete_account(self) -> dict[str, Any]:
        self._stop_server_and_timer()
        avatar = self.db.delete_active_account_data()
        if avatar:
            try:
                Path(avatar).unlink(missing_ok=True)
            except Exception:
                pass
        for key in ("google_oauth", "gmail_oauth", "outlook_oauth", "cloud_api_key", "account_session", "composio/user"):
            delete_secret(key)
        cfg = self.get_client_config()
        self._status = {
            "state": "ready" if cfg["configured"] else "missing_setup",
            "code": "",
            "error": "",
        }
        self._log("info", "Deleted active account local data and session tokens.")
        self._emit_status()
        return {"deleted": True}
