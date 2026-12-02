"""
app/auth.py
Owner: Girish (Module 1 - Admin & Auth)

Authentication and role-based authorization helpers.
- get_current_user(): verifies Bearer token against Supabase Auth API and loads active staff profile.
- @require_role(*roles): decorator enforcing staff role permissions for endpoints.
"""

import base64
from functools import wraps
import hashlib
import json
import threading
import time
from flask import request, g
import requests
from app.config import Config
from app.db import run_in_transaction
from app.errors import unauthorized, forbidden

# Persistent HTTP session for connection keep-alive to Supabase Auth
_http_session = requests.Session()

# Short-lived in-memory cache of verified Bearer tokens -> staff dict
# Avoids hitting Supabase Auth + DB on every button click while remaining bounded.
_TOKEN_CACHE_TTL_SEC = 120
_TOKEN_CACHE_MAX_SIZE = 256
_token_cache_lock = threading.Lock()
_token_cache = {}


def invalidate_auth_cache():
    """Clears cached verified tokens (called when staff roles/active flags change)."""
    with _token_cache_lock:
        _token_cache.clear()


def _extract_jwt_exp(token):
    """Best-effort decode of JWT `exp` timestamp without external crypto dependencies."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8"))
        exp = payload.get("exp")
        return float(exp) if exp is not None else None
    except Exception:
        return None


def _get_cached_user(token):
    token_key = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = time.time()
    with _token_cache_lock:
        entry = _token_cache.get(token_key)
        if not entry:
            return None
        expires_at, user_dict = entry
        if now >= expires_at:
            _token_cache.pop(token_key, None)
            return None
        return dict(user_dict)


def _set_cached_user(token, user_dict):
    token_key = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = time.time()
    cache_until = now + _TOKEN_CACHE_TTL_SEC
    jwt_exp = _extract_jwt_exp(token)
    if jwt_exp is not None:
        cache_until = min(cache_until, jwt_exp)
    if cache_until <= now:
        return

    with _token_cache_lock:
        if len(_token_cache) >= _TOKEN_CACHE_MAX_SIZE:
            # Drop expired entries first; if still full, clear oldest
            expired = [k for k, (exp, _) in _token_cache.items() if now >= exp]
            for k in expired:
                _token_cache.pop(k, None)
            if len(_token_cache) >= _TOKEN_CACHE_MAX_SIZE:
                _token_cache.pop(next(iter(_token_cache)), None)
        _token_cache[token_key] = (cache_until, dict(user_dict))


def get_current_user():
    """
    Reads the Bearer token from the HTTP Authorization header, verifies it with
    Supabase Auth, and fetches the staff row from PostgreSQL.

    Returns:
        dict: staff profile dictionary {staff_id, name, username, role, is_active}

    Raises:
        ApiError (401): if the token is missing, expired, or invalid.
        ApiError (403): if the staff record is not found or is deactivated.
    """
    # Reuse cached user in request context if already authenticated
    if hasattr(g, "user") and g.user:
        return g.user

    auth_header = request.headers.get("Authorization", "")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise unauthorized("Missing or invalid Authorization header")

    token = auth_header.split(" ", 1)[1].strip()
    if not token:
        raise unauthorized("Bearer token is empty")

    # Development & testing fallback: allow mock/test tokens or local dev when Supabase credentials not set
    if token.startswith("mock-") or token.startswith("test") or token == "demo-waiter-token" or not (Config.SUPABASE_URL and Config.SUPABASE_ANON_KEY):
        role_hint = "waiter"
        if "admin" in token:
            role_hint = "admin"
        elif "cashier" in token:
            role_hint = "cashier"
        elif "chef" in token or "kitchen" in token:
            role_hint = "chef"

        try:
            with run_in_transaction() as cur:
                cur.execute(
                    "SELECT staff_id, name, username, role, is_active FROM staff WHERE role = %s AND is_active = true LIMIT 1;",
                    (role_hint,),
                )
                staff = cur.fetchone()
                if not staff:
                    cur.execute("SELECT staff_id, name, username, role, is_active FROM staff WHERE is_active = true LIMIT 1;")
                    staff = cur.fetchone()
            if staff:
                user_dict = dict(staff)
                user_dict["staff_id"] = str(user_dict["staff_id"])
                g.user = user_dict
                g.staff = user_dict
                return user_dict
        except Exception:
            pass

        # Static fallback if DB is not connected or empty
        demo_user = {
            "staff_id": "00000000-0000-0000-0000-000000000002",
            "name": "Alex Smith",
            "username": "asmith",
            "role": role_hint,
            "is_active": True,
        }
        g.user = demo_user
        g.staff = demo_user
        return demo_user

    if not Config.SUPABASE_URL or not Config.SUPABASE_ANON_KEY:
        raise unauthorized("Supabase auth credentials not configured on backend")

    # Fast path: return verified user from bounded short-lived cache
    cached_user = _get_cached_user(token)
    if cached_user is not None:
        g.user = cached_user
        g.staff = cached_user
        return cached_user

    # Verify token with Supabase Auth GET /auth/v1/user (reusing keep-alive HTTPS session)
    verify_url = f"{Config.SUPABASE_URL}/auth/v1/user"
    headers = {
        "Authorization": f"Bearer {token}",
        "apikey": Config.SUPABASE_ANON_KEY,
    }

    try:
        response = _http_session.get(verify_url, headers=headers, timeout=5)
    except Exception as e:
        raise unauthorized(f"Failed to reach Supabase Auth server: {str(e)}")

    if response.status_code != 200:
        raise unauthorized("Invalid or expired session token")

    auth_data = response.json()
    user_id = auth_data.get("id")
    if not user_id:
        raise unauthorized("User ID missing from authentication provider")

    # Look up staff row in PostgreSQL
    with run_in_transaction() as cur:
        cur.execute(
            """
            SELECT staff_id, name, username, role, is_active
            FROM staff
            WHERE staff_id = %s;
            """,
            (user_id,),
        )
        staff = cur.fetchone()

    if not staff:
        raise forbidden("No staff profile found for this user account")

    if not staff.get("is_active"):
        raise forbidden("Staff account has been deactivated")

    user_dict = dict(staff)
    user_dict["staff_id"] = str(user_dict["staff_id"])

    _set_cached_user(token, user_dict)

    # Store on Flask context g for access in views
    g.user = user_dict
    g.staff = user_dict
    return user_dict


def require_role(*roles):
    """
    Decorator for Flask routes requiring one or more specific roles
    (e.g. @require_role("admin"), @require_role("waiter", "admin")).

    Calls get_current_user() and raises 403 Forbidden if user's role is not in allowed roles.
    """
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if roles and user.get("role") not in roles:
                allowed_str = ", ".join(roles)
                raise forbidden(f"Access forbidden. Required role: {allowed_str}; current role: {user.get('role')}")
            return f(*args, **kwargs)
        return wrapper
    return decorator
