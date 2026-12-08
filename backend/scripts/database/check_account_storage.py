"""Read-only account-storage readiness check used by the Windows launcher.

Prints a credential-free JSON status. Exit code 0 means ready, 1 means the
database needs attention. Does not import the API or load inference models.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend/src"))

from persistence.database import DatabaseUnavailable, database_url, get_engine


def account_storage_status() -> dict:
    status = {"ready": False, "uses_compose_mysql": False}
    try:
        url = make_url(database_url())
        status["uses_compose_mysql"] = (
            url.drivername.startswith("mysql")
            and url.host in {"localhost", "127.0.0.1", "::1"}
            and url.port == 3307
        )
        with get_engine().connect() as connection:
            # LIMIT 0 checks required columns and read access without returning
            # account records, password hashes or session tokens.
            for query in (
                "SELECT user_id,email,display_name,password_hash,is_active FROM app_users LIMIT 0",
                "SELECT token_hash,user_id,expires_at FROM auth_sessions LIMIT 0",
                "SELECT bucket_key,attempts,window_started FROM auth_rate_limits LIMIT 0",
            ):
                connection.execute(text(query))
        return {**status, "ready": True, "state": "ready", "message": "Account storage is ready."}
    except SQLAlchemyError as exc:
        args = getattr(getattr(exc, "orig", None), "args", ())
        code = args[0] if args else None
        if code in {2002, 2003, 2005}:
            state, message = "unreachable", "Cannot reach MySQL. Start the configured database server."
        elif code == 1045:
            state, message = "credentials", "MySQL rejected the configured credentials. Check MYSQL_USER and MYSQL_PASSWORD in .env."
        elif code in {1049, 1054, 1146}:
            state, message = "schema", "Account database/schema is missing or incomplete. Complete database setup and run backend/scripts/database/migrate_auth.py."
        else:
            state, message = "database_error", "Account storage is unavailable. Check database access and account-table permissions."
        return {**status, "state": state, "message": message}
    except (DatabaseUnavailable, ValueError, TypeError):
        return {**status, "state": "configuration", "message": "Configure MYSQL_PASSWORD or DATABASE_URL in .env before starting the app."}


def main() -> int:
    load_dotenv(ROOT / ".env")
    status = account_storage_status()
    print(json.dumps(status))
    return 0 if status["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
