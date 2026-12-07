import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.settings import env

DEFAULT_SETTINGS = {
    "pbx_host": env.pbx_host,
    "pbx_port": str(env.pbx_port),
    "ldap_host": env.ldap_host,
    "ldap_port": str(env.ldap_port),
    "ldap_organisation": env.ldap_organisation,
    "ldap_domain": env.ldap_domain,
    "ldap_admin_password": env.ldap_admin_password,
    "ldap_base": env.ldap_base,
    "ldap_bind_dn": env.ldap_bind_dn,
    "ldap_bind_password": env.ldap_bind_password,
    "ldap_title": "LDAP",
    "ldap_username": env.ldap_bind_dn,
    "ldap_password": env.ldap_bind_password,
    "l2tp_server": env.l2tp_server,
    "l2tp_user": env.l2tp_user,
    "l2tp_password": env.l2tp_password,
    "mmi_admin_password": env.mmi_admin_password,
    "menu_password": env.menu_password,
    "provision_base_url": env.provision_base_url,
    "dhcp_interface": env.dhcp_interface,
    "dhcp_range_start": env.dhcp_range_start,
    "dhcp_range_end": env.dhcp_range_end,
    "dhcp_router": env.dhcp_router,
    "dhcp_dns": env.dhcp_dns,
    "lock_after_provision": env.lock_after_provision,
}


def db_path() -> Path:
    path = Path(env.data_dir) / "provision.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS phones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mac TEXT NOT NULL UNIQUE,
                model TEXT NOT NULL,
                sip1_enable INTEGER NOT NULL DEFAULT 1,
                sip1_number TEXT NOT NULL DEFAULT '',
                sip1_display TEXT NOT NULL DEFAULT '',
                sip1_user TEXT NOT NULL DEFAULT '',
                sip1_password TEXT NOT NULL DEFAULT '',
                sip2_enable INTEGER NOT NULL DEFAULT 0,
                sip2_number TEXT NOT NULL DEFAULT '',
                sip2_display TEXT NOT NULL DEFAULT '',
                sip2_user TEXT NOT NULL DEFAULT '',
                sip2_password TEXT NOT NULL DEFAULT '',
                pbx_host TEXT NOT NULL DEFAULT '',
                pbx_port TEXT NOT NULL DEFAULT '',
                ldap_host TEXT NOT NULL DEFAULT '',
                ldap_port TEXT NOT NULL DEFAULT '',
                ldap_base TEXT NOT NULL DEFAULT '',
                ldap_username TEXT NOT NULL DEFAULT '',
                ldap_password TEXT NOT NULL DEFAULT '',
                wan_ip TEXT NOT NULL DEFAULT '',
                wan_mask TEXT NOT NULL DEFAULT '255.255.255.0',
                wan_gw TEXT NOT NULL DEFAULT '',
                wan_dns1 TEXT NOT NULL DEFAULT '',
                wan_dns2 TEXT NOT NULL DEFAULT '',
                vpn_enabled INTEGER NOT NULL DEFAULT 0,
                vpn_server TEXT NOT NULL DEFAULT '',
                vpn_user TEXT NOT NULL DEFAULT '',
                vpn_password TEXT NOT NULL DEFAULT '',
                menu_password TEXT NOT NULL DEFAULT '',
                mmi_admin_password TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                last_generated_at TEXT
            );
            """
        )
        _ensure_column(conn, "phones", "menu_password", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "phones", "mmi_admin_password", "TEXT NOT NULL DEFAULT ''")
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (key, value),
            )


def _ensure_column(
    conn: sqlite3.Connection, table: str, column: str, decl: str
) -> None:
    cols = {
        row[1]
        for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
    }
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def domain_to_base(domain: str) -> str:
    """example.com -> dc=example,dc=com"""
    parts = [p.strip() for p in (domain or "").split(".") if p.strip()]
    if not parts:
        return ""
    return ",".join(f"dc={p}" for p in parts)


def ldap_admin_dn(base: str) -> str:
    base = (base or "").strip()
    return f"cn=admin,{base}" if base else "cn=admin"


def get_settings() -> dict[str, str]:
    with connect() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    data = dict(DEFAULT_SETTINGS)
    data.update({row["key"]: row["value"] for row in rows})
    return data


def save_settings(values: dict[str, str]) -> None:
    with connect() as conn:
        for key, value in values.items():
            conn.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )


def list_phones() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM phones ORDER BY updated_at DESC, id DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def get_phone(phone_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM phones WHERE id = ?", (phone_id,)
        ).fetchone()
    return dict(row) if row else None


def get_phone_by_mac(mac: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM phones WHERE mac = ?", (normalize_mac(mac),)
        ).fetchone()
    return dict(row) if row else None


def normalize_mac(mac: str) -> str:
    cleaned = "".join(ch for ch in mac.upper() if ch.isalnum())
    return cleaned


def upsert_phone(data: dict[str, Any], phone_id: int | None = None) -> int:
    data = dict(data)
    data["mac"] = normalize_mac(str(data.get("mac", "")))
    ts = now_iso()
    fields = [
        "mac",
        "model",
        "sip1_enable",
        "sip1_number",
        "sip1_display",
        "sip1_user",
        "sip1_password",
        "sip2_enable",
        "sip2_number",
        "sip2_display",
        "sip2_user",
        "sip2_password",
        "pbx_host",
        "pbx_port",
        "ldap_host",
        "ldap_port",
        "ldap_base",
        "ldap_username",
        "ldap_password",
        "wan_ip",
        "wan_mask",
        "wan_gw",
        "wan_dns1",
        "wan_dns2",
        "vpn_enabled",
        "vpn_server",
        "vpn_user",
        "vpn_password",
        "menu_password",
        "mmi_admin_password",
        "notes",
    ]
    values = {field: data.get(field, "") for field in fields}
    for flag in ("sip1_enable", "sip2_enable", "vpn_enabled"):
        values[flag] = 1 if str(values.get(flag, 0)) in {"1", "true", "on", "yes"} else 0

    from app.passwords import ensure_phone_passwords

    values = ensure_phone_passwords(values)

    with connect() as conn:
        if phone_id:
            assignments = ", ".join(f"{f} = ?" for f in fields)
            conn.execute(
                f"UPDATE phones SET {assignments}, updated_at = ? WHERE id = ?",
                [values[f] for f in fields] + [ts, phone_id],
            )
            return phone_id

        placeholders = ", ".join("?" for _ in fields)
        cols = ", ".join(fields)
        cur = conn.execute(
            f"""
            INSERT INTO phones ({cols}, created_at, updated_at)
            VALUES ({placeholders}, ?, ?)
            """,
            [values[f] for f in fields] + [ts, ts],
        )
        return int(cur.lastrowid)


def delete_phone(phone_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM phones WHERE id = ?", (phone_id,))


def mark_generated(phone_id: int) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE phones SET last_generated_at = ?, updated_at = ? WHERE id = ?",
            (now_iso(), now_iso(), phone_id),
        )


def backfill_phone_passwords() -> None:
    from app.passwords import (
        generate_menu_password,
        generate_mmi_admin_password,
        generate_sip_password,
    )

    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id, menu_password, mmi_admin_password,
                   sip1_password, sip2_enable, sip2_password
            FROM phones
            WHERE menu_password = ''
               OR mmi_admin_password = ''
               OR sip1_password = ''
               OR (sip2_enable = 1 AND sip2_password = '')
            """
        ).fetchall()
        for row in rows:
            menu = row["menu_password"] or generate_menu_password()
            mmi = row["mmi_admin_password"] or generate_mmi_admin_password()
            sip1 = row["sip1_password"] or generate_sip_password()
            sip2 = row["sip2_password"]
            if row["sip2_enable"] and not sip2:
                sip2 = generate_sip_password()
            conn.execute(
                """
                UPDATE phones
                SET menu_password = ?, mmi_admin_password = ?,
                    sip1_password = ?, sip2_password = ?, updated_at = ?
                WHERE id = ?
                """,
                (menu, mmi, sip1, sip2 or "", now_iso(), row["id"]),
            )
