from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.db import normalize_mac
from app.settings import MODELS, env


def provision_dir() -> Path:
    path = Path(env.data_dir) / "provision"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cfg_filename(mac: str) -> str:
    return f"{normalize_mac(mac)}.cfg"


def template_name(model: str) -> str:
    if model not in MODELS:
        raise ValueError(f"Unsupported model: {model}")
    return f"fanvil_{model}.cfg.j2"


def _pick(phone_value: str, default_value: str) -> str:
    value = (phone_value or "").strip()
    return value if value else default_value


def build_context(phone: dict[str, Any], settings: dict[str, str]) -> dict[str, Any]:
    pbx_host = _pick(phone.get("pbx_host", ""), settings["pbx_host"])
    pbx_port = _pick(phone.get("pbx_port", ""), settings["pbx_port"])
    ldap_host = _pick(phone.get("ldap_host", ""), settings["ldap_host"])
    ldap_port = _pick(phone.get("ldap_port", ""), settings["ldap_port"])
    ldap_base = _pick(phone.get("ldap_base", ""), settings["ldap_base"])
    ldap_username = _pick(phone.get("ldap_username", ""), settings["ldap_username"])
    ldap_password = _pick(phone.get("ldap_password", ""), settings["ldap_password"])

    vpn_enabled = bool(phone.get("vpn_enabled"))
    vpn_server = _pick(phone.get("vpn_server", ""), settings["l2tp_server"])
    vpn_user = _pick(phone.get("vpn_user", ""), settings["l2tp_user"])
    vpn_password = _pick(phone.get("vpn_password", ""), settings["l2tp_password"])

    provision_base = (settings.get("provision_base_url") or "").strip()
    if provision_base and not provision_base.endswith("/"):
        provision_base += "/"
    lock = settings.get("lock_after_provision", "1") == "1"

    wan_ip = (phone.get("wan_ip") or "").strip()
    wan_mask = (phone.get("wan_mask") or "").strip() or "255.255.255.0"
    wan_gw = (phone.get("wan_gw") or "").strip()
    wan_dns1 = (phone.get("wan_dns1") or "").strip()
    wan_dns2 = (phone.get("wan_dns2") or "").strip()
    # Static mode only when IP + mask + gateway are set
    wan_configured = bool(wan_ip and wan_mask and wan_gw)
    if wan_configured and not wan_dns1:
        wan_dns1 = wan_gw

    return {
        "mac": normalize_mac(phone["mac"]),
        "model": phone["model"],
        "provision_url": provision_base,
        "download_mode": "0" if lock else "1",
        "download_interval": "0" if lock else "1",
        "menu_password": _pick(
            phone.get("menu_password", ""), settings.get("menu_password", "")
        ),
        "mmi_admin_password": _pick(
            phone.get("mmi_admin_password", ""),
            settings.get("mmi_admin_password", ""),
        ),
        "ldap_title": settings.get("ldap_title", "LDAP"),
        "ldap_host": ldap_host,
        "ldap_port": ldap_port,
        "ldap_base": ldap_base,
        "ldap_username": ldap_username,
        "ldap_password": ldap_password,
        "pbx_host": pbx_host,
        "pbx_port": pbx_port,
        "sip1_enable": 1 if phone.get("sip1_enable", 1) else 0,
        "sip1_number": phone.get("sip1_number") or "",
        "sip1_display": phone.get("sip1_display") or phone.get("sip1_number") or "",
        "sip1_user": phone.get("sip1_user") or phone.get("sip1_number") or "",
        "sip1_password": phone.get("sip1_password") or "",
        "sip2_enable": 1 if phone.get("sip2_enable") else 0,
        "sip2_number": phone.get("sip2_number") or "",
        "sip2_display": phone.get("sip2_display") or phone.get("sip2_number") or "",
        "sip2_user": phone.get("sip2_user") or phone.get("sip2_number") or "",
        "sip2_password": phone.get("sip2_password") or "",
        "wan_configured": wan_configured,
        "wan_mode": "STATIC" if wan_configured else "DHCP",
        "wan_type": "1" if wan_configured else "0",
        "enable_dhcp": "0" if wan_configured else "1",
        "dhcp_auto_dns": "0" if wan_configured else "1",
        "wan_ip": wan_ip,
        "wan_mask": wan_mask,
        "wan_gw": wan_gw,
        "wan_dns1": wan_dns1,
        "wan_dns2": wan_dns2,
        "vpn_enabled": vpn_enabled,
        "vpn_mode": "2" if vpn_enabled else "-1",
        "vpn_tunnel": "1" if vpn_enabled else "0",
        "vpn_server": vpn_server if vpn_enabled else "",
        "vpn_user": vpn_user if vpn_enabled else "",
        "vpn_password": vpn_password if vpn_enabled else "",
    }


def render_cfg(phone: dict[str, Any], settings: dict[str, str]) -> str:
    env_j2 = Environment(
        loader=FileSystemLoader(str(env.cfg_templates_dir)),
        autoescape=select_autoescape(enabled_extensions=()),
        keep_trailing_newline=True,
    )
    template = env_j2.get_template(template_name(phone["model"]))
    return template.render(**build_context(phone, settings))


def write_cfg(phone: dict[str, Any], settings: dict[str, str]) -> Path:
    content = render_cfg(phone, settings)
    out = provision_dir() / cfg_filename(phone["mac"])
    out.write_text(content, encoding="utf-8")
    return out
