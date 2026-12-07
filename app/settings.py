from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path("/data")
    cfg_templates_dir: Path = Path("/app/cfg_templates")
    html_templates_dir: Path = Path("/app/app/templates")
    dnsmasq_data_dir: Path = Path("/data/dnsmasq")

    admin_user: str = "admin"
    admin_password: str = ""
    session_secret: str = ""

    # Defaults come from .env / UI / SQLite — never hardcode real secrets here.
    mmi_admin_password: str = ""
    menu_password: str = ""

    l2tp_server: str = ""
    l2tp_user: str = ""
    l2tp_password: str = ""

    pbx_host: str = ""
    pbx_port: int = 5060
    ldap_host: str = ""
    ldap_port: int = 389
    ldap_organisation: str = ""
    ldap_domain: str = ""
    ldap_admin_password: str = ""
    ldap_base: str = ""
    ldap_bind_dn: str = ""
    ldap_bind_password: str = ""

    provision_base_url: str = ""
    dhcp_interface: str = ""
    dhcp_range_start: str = ""
    dhcp_range_end: str = ""
    dhcp_router: str = ""
    dhcp_dns: str = ""
    lock_after_provision: str = "1"


env = EnvSettings()

MODELS = ("x7c", "x7v2", "x210")
MODEL_LABELS = {
    "x7c": "Fanvil X7C",
    "x7v2": "Fanvil X7V2",
    "x210": "Fanvil X210",
}
