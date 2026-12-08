"""Authentication, session verification, workspace membership, and invite services."""

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from backend.app.db.connection import connect

ROLE_HIERARCHY = {"viewer": 1, "analyst": 2, "admin": 3}
SESSION_TTL_HOURS = 24


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt, expected = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
        return hmac.compare_digest(dk.hex(), expected)
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def ensure_default_admin() -> dict | None:
    """Seeds the default admin user and binds admin membership to default-workspace."""
    if not os.environ.get("DATABASE_URL"):
        return None
    admin_email = os.environ.get("SOCIALSCOPE_ADMIN_EMAIL", "admin@socialscope.local").lower()
    admin_password = os.environ.get("SOCIALSCOPE_ADMIN_PASSWORD", "socialscope-dev")
    admin_id = "usr_admin_default"

    with connect() as conn:
        existing_by_id = conn.execute(
            "SELECT user_id, email, password_hash FROM users WHERE user_id = %s",
            (admin_id,),
        ).fetchone()
        existing_by_email = conn.execute(
            "SELECT user_id, email, display_name FROM users WHERE email = %s",
            (admin_email,),
        ).fetchone()

        if existing_by_id and not existing_by_email:
            conn.execute(
                "UPDATE users SET email = %s, password_hash = %s WHERE user_id = %s",
                (admin_email, hash_password(admin_password), admin_id),
            )
            uid = admin_id
        elif existing_by_email:
            uid = existing_by_email["user_id"]
            if not verify_password(admin_password, existing_by_email.get("password_hash", "") if "password_hash" in existing_by_email else ""):
                conn.execute(
                    "UPDATE users SET password_hash = %s WHERE user_id = %s",
                    (hash_password(admin_password), uid),
                )
        else:
            conn.execute(
                """INSERT INTO users (user_id, email, display_name, password_hash)
                   VALUES (%s, %s, %s, %s) ON CONFLICT (email) DO NOTHING""",
                (admin_id, admin_email, "Workspace Admin", hash_password(admin_password)),
            )
            uid = admin_id

        conn.execute(
            """INSERT INTO workspaces (workspace_id, name, created_by)
               VALUES ('default-workspace', 'Default Workspace', %s)
               ON CONFLICT (workspace_id) DO NOTHING""",
            (uid,),
        )
        conn.execute(
            """INSERT INTO workspace_memberships (workspace_id, user_id, role)
               VALUES ('default-workspace', %s, 'admin')
               ON CONFLICT (workspace_id, user_id) DO NOTHING""",
            (uid,),
        )
        return {"user_id": uid, "email": admin_email, "display_name": "Workspace Admin"}


def register_user(email: str, display_name: str, password: str) -> dict:
    clean_email = email.strip().lower()
    user_id = f"usr_{uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)
    with connect() as conn:
        existing = conn.execute("SELECT user_id FROM users WHERE email = %s", (clean_email,)).fetchone()
        if existing:
            raise ValueError(f"User with email '{clean_email}' already exists")
        conn.execute(
            """INSERT INTO users (user_id, email, display_name, password_hash, created_at)
               VALUES (%s, %s, %s, %s, %s)""",
            (user_id, clean_email, display_name.strip(), hash_password(password), now),
        )
    return {"user_id": user_id, "email": clean_email, "display_name": display_name.strip()}


def create_session_for_user(user_id: str, ttl_hours: int = SESSION_TTL_HOURS) -> dict:
    raw_token = f"ss_tok_{secrets.token_urlsafe(32)}"
    session_id = uuid4()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=ttl_hours)

    with connect() as conn:
        conn.execute(
            """INSERT INTO user_sessions (session_id, token_hash, user_id, expires_at, created_at)
               VALUES (%s, %s, %s, %s, %s)""",
            (session_id, hash_token(raw_token), user_id, expires_at, now),
        )
    return {
        "session_id": str(session_id),
        "token": raw_token,
        "expires_at": expires_at.isoformat(),
    }


def authenticate_user(email: str, password: str) -> dict | None:
    ensure_default_admin()
    clean_email = email.strip().lower()
    with connect() as conn:
        user = conn.execute(
            "SELECT user_id, email, display_name, password_hash FROM users WHERE email = %s",
            (clean_email,),
        ).fetchone()
    if not user or not verify_password(password, user["password_hash"]):
        return None
    sess = create_session_for_user(user["user_id"])
    return {
        **sess,
        "user": {
            "user_id": user["user_id"],
            "email": user["email"],
            "display_name": user["display_name"],
        },
    }


def resolve_session(raw_token: str) -> dict | None:
    if not raw_token:
        return None
    now = datetime.now(timezone.utc)
    with connect() as conn:
        row = conn.execute(
            """SELECT s.session_id, s.expires_at, s.revoked_at,
                      u.user_id, u.email, u.display_name
               FROM user_sessions s
               JOIN users u ON u.user_id = s.user_id
               WHERE s.token_hash = %s""",
            (hash_token(raw_token),),
        ).fetchone()
    if not row:
        return None
    if row["revoked_at"] is not None or row["expires_at"] <= now:
        return None
    return {
        "session_id": str(row["session_id"]),
        "user_id": row["user_id"],
        "email": row["email"],
        "display_name": row["display_name"],
        "expires_at": row["expires_at"].isoformat(),
    }


def revoke_session(raw_token: str) -> bool:
    if not raw_token:
        return False
    now = datetime.now(timezone.utc)
    with connect() as conn:
        res = conn.execute(
            "UPDATE user_sessions SET revoked_at = %s WHERE token_hash = %s AND revoked_at IS NULL RETURNING session_id",
            (now, hash_token(raw_token)),
        ).fetchone()
    return bool(res)


def list_user_workspaces(user_id: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            """SELECT w.workspace_id, w.name, m.role, w.created_at
               FROM workspace_memberships m
               JOIN workspaces w ON w.workspace_id = m.workspace_id
               WHERE m.user_id = %s
               ORDER BY w.created_at ASC""",
            (user_id,),
        ).fetchall()
    return [
        {
            "workspace_id": r["workspace_id"],
            "name": r["name"],
            "role": r["role"],
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


def create_workspace(name: str, user_id: str, workspace_id: str | None = None) -> dict:
    wid = workspace_id or f"ws_{uuid4().hex[:10]}"
    now = datetime.now(timezone.utc)
    with connect() as conn:
        existing = conn.execute("SELECT workspace_id FROM workspaces WHERE workspace_id = %s", (wid,)).fetchone()
        if existing:
            raise ValueError(f"Workspace '{wid}' already exists")
        conn.execute(
            "INSERT INTO workspaces (workspace_id, name, created_by, created_at) VALUES (%s, %s, %s, %s)",
            (wid, name.strip(), user_id, now),
        )
        conn.execute(
            "INSERT INTO workspace_memberships (workspace_id, user_id, role, created_at) VALUES (%s, %s, 'admin', %s)",
            (wid, user_id, now),
        )
    return {"workspace_id": wid, "name": name.strip(), "role": "admin", "created_at": now.isoformat()}


def get_membership(workspace_id: str, user_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            """SELECT m.workspace_id, m.user_id, m.role, w.name AS workspace_name
               FROM workspace_memberships m
               JOIN workspaces w ON w.workspace_id = m.workspace_id
               WHERE m.workspace_id = %s AND m.user_id = %s""",
            (workspace_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def has_role(membership: dict, minimum_role: str) -> bool:
    return ROLE_HIERARCHY.get(membership.get("role", ""), 0) >= ROLE_HIERARCHY.get(minimum_role, 99)


def create_invite(workspace_id: str, email: str, role: str, created_by: str) -> dict:
    if role not in ROLE_HIERARCHY:
        raise ValueError("Invalid role; must be viewer, analyst, or admin")
    raw_token = f"ss_inv_{secrets.token_urlsafe(24)}"
    invite_id = uuid4()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=7)
    clean_email = email.strip().lower()

    with connect() as conn:
        conn.execute(
            """INSERT INTO workspace_invites
               (invite_id, workspace_id, email, role, token_hash, expires_at, created_by, created_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (invite_id, workspace_id, clean_email, role, hash_token(raw_token), expires_at, created_by, now),
        )
    return {
        "invite_id": str(invite_id),
        "workspace_id": workspace_id,
        "email": clean_email,
        "role": role,
        "invite_token": raw_token,
        "expires_at": expires_at.isoformat(),
    }


def accept_invite(raw_token: str, user_id: str, user_email: str) -> dict:
    now = datetime.now(timezone.utc)
    with connect() as conn:
        inv = conn.execute(
            """SELECT invite_id, workspace_id, email, role, expires_at, accepted_at
               FROM workspace_invites WHERE token_hash = %s FOR UPDATE""",
            (hash_token(raw_token),),
        ).fetchone()
        if not inv:
            raise KeyError("Invite token not found")
        if inv["accepted_at"] is not None:
            raise ValueError("Invite token has already been accepted")
        if inv["expires_at"] <= now:
            raise ValueError("Invite token has expired")
        if inv["email"].lower() != user_email.lower():
            raise PermissionError("Invite email does not match signed-in account")

        conn.execute(
            """INSERT INTO workspace_memberships (workspace_id, user_id, role, created_at)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (workspace_id, user_id) DO UPDATE SET role = EXCLUDED.role""",
            (inv["workspace_id"], user_id, inv["role"], now),
        )
        conn.execute(
            "UPDATE workspace_invites SET accepted_at = %s WHERE invite_id = %s",
            (now, inv["invite_id"]),
        )
    return {"workspace_id": inv["workspace_id"], "role": inv["role"], "status": "accepted"}
