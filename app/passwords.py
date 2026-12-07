import secrets
import string


def generate_menu_password() -> str:
    """Fanvil menu password: 6 digits."""
    return f"{secrets.randbelow(1_000_000):06d}"


def generate_mmi_admin_password(length: int = 12) -> str:
    """Web MMI admin password: mixed alnum."""
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def generate_sip_password(length: int = 16) -> str:
    """SIP secret for Asterisk: alnum only (easy to paste into PJSIP/sip.conf)."""
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def ensure_phone_passwords(data: dict) -> dict:
    """Fill empty MMI/menu/SIP passwords with freshly generated values."""
    out = dict(data)
    if not str(out.get("menu_password") or "").strip():
        out["menu_password"] = generate_menu_password()
    if not str(out.get("mmi_admin_password") or "").strip():
        out["mmi_admin_password"] = generate_mmi_admin_password()
    if not str(out.get("sip1_password") or "").strip():
        out["sip1_password"] = generate_sip_password()
    sip2_on = str(out.get("sip2_enable", 0)) in {"1", "true", "on", "yes"}
    if sip2_on and not str(out.get("sip2_password") or "").strip():
        out["sip2_password"] = generate_sip_password()
    return out
