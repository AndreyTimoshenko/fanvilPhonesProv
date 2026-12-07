import secrets
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app import config_gen, db, dhcp
from app.settings import MODEL_LABELS, env

app = FastAPI(title="Fanvil Provision Stand")
templates = Jinja2Templates(directory=str(env.html_templates_dir))


@app.on_event("startup")
def on_startup() -> None:
    Path(env.data_dir).mkdir(parents=True, exist_ok=True)
    Path(env.dnsmasq_data_dir).mkdir(parents=True, exist_ok=True)
    (Path(env.data_dir) / "provision").mkdir(parents=True, exist_ok=True)
    db.init_db()
    db.backfill_phone_passwords()
    if env.admin_password in {"", "changeme", "change-me-strong-password"}:
        print(
            "WARNING: set a strong ADMIN_PASSWORD in .env "
            "(current value is empty or default placeholder)"
        )


@app.middleware("http")
async def require_login(request: Request, call_next):
    path = request.url.path
    if (
        path in {"/login", "/logout", "/health"}
        or path.startswith("/provision/")
        or path.startswith("/static/")
    ):
        return await call_next(request)
    if request.session.get("user") == env.admin_user:
        return await call_next(request)
    next_url = path
    if request.url.query:
        next_url = f"{path}?{request.url.query}"
    return RedirectResponse(
        f"/login?next={quote(next_url)}",
        status_code=303,
    )


# Must be added after @app.middleware so SessionMiddleware is outermost.
app.add_middleware(
    SessionMiddleware,
    secret_key=env.session_secret or secrets.token_hex(32),
    session_cookie="fanvil_provision_session",
    same_site="lax",
    https_only=False,
)


def _redirect(path: str, msg: str | None = None, error: str | None = None) -> RedirectResponse:
    params = []
    if msg:
        params.append(f"msg={quote(msg)}")
    if error:
        params.append(f"error={quote(error)}")
    url = path if not params else f"{path}?{'&'.join(params)}"
    return RedirectResponse(url, status_code=303)


def _safe_next(value: str | None) -> str:
    if not value or not value.startswith("/") or value.startswith("//"):
        return "/"
    return value


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> HTMLResponse:
    if request.session.get("user") == env.admin_user:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "error": request.query_params.get("error"),
            "next": request.query_params.get("next") or "/",
        },
    )


@app.post("/login")
async def login_submit(request: Request) -> RedirectResponse:
    form = dict(await request.form())
    username = str(form.get("username", ""))
    password = str(form.get("password", ""))
    next_url = _safe_next(str(form.get("next") or "/"))
    user_ok = (
        len(username) == len(env.admin_user)
        and secrets.compare_digest(username, env.admin_user)
    )
    pass_ok = (
        len(password) == len(env.admin_password)
        and secrets.compare_digest(password, env.admin_password)
    )
    if user_ok and pass_ok:
        request.session["user"] = env.admin_user
        return RedirectResponse(next_url, status_code=303)
    return RedirectResponse(
        f"/login?error={quote('Неверный логин или пароль')}&next={quote(next_url)}",
        status_code=303,
    )


@app.get("/logout")
def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


def _form_bool(value: str | None) -> int:
    return 1 if value in {"1", "on", "true", "yes"} else 0


def _phone_from_form(form: dict[str, Any]) -> dict[str, Any]:
    return {
        "mac": form.get("mac", ""),
        "model": form.get("model", "x7c"),
        "notes": form.get("notes", ""),
        "sip1_enable": _form_bool(form.get("sip1_enable")),
        "sip1_number": form.get("sip1_number", ""),
        "sip1_display": form.get("sip1_display", ""),
        "sip1_user": form.get("sip1_user", ""),
        "sip1_password": form.get("sip1_password", ""),
        "sip2_enable": _form_bool(form.get("sip2_enable")),
        "sip2_number": form.get("sip2_number", ""),
        "sip2_display": form.get("sip2_display", ""),
        "sip2_user": form.get("sip2_user", ""),
        "sip2_password": form.get("sip2_password", ""),
        "pbx_host": form.get("pbx_host", ""),
        "pbx_port": form.get("pbx_port", ""),
        "ldap_host": form.get("ldap_host", ""),
        "ldap_port": form.get("ldap_port", ""),
        "ldap_base": form.get("ldap_base", ""),
        "ldap_username": form.get("ldap_username", ""),
        "ldap_password": form.get("ldap_password", ""),
        "wan_ip": form.get("wan_ip", ""),
        "wan_mask": form.get("wan_mask", "255.255.255.0"),
        "wan_gw": form.get("wan_gw", ""),
        "wan_dns1": form.get("wan_dns1", ""),
        "wan_dns2": form.get("wan_dns2", ""),
        "vpn_enabled": _form_bool(form.get("vpn_enabled")),
        "vpn_server": form.get("vpn_server", ""),
        "vpn_user": form.get("vpn_user", ""),
        "vpn_password": form.get("vpn_password", ""),
        "menu_password": form.get("menu_password", ""),
        "mmi_admin_password": form.get("mmi_admin_password", ""),
    }


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    settings = db.get_settings()
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "phones": db.list_phones(),
            "model_labels": MODEL_LABELS,
            "dhcp_enabled": dhcp.is_dhcp_enabled(),
            "dhcp_iface": settings.get("dhcp_interface"),
            "provision_url": settings.get("provision_base_url"),
        },
    )


@app.get("/phones/new", response_class=HTMLResponse)
def phone_new(request: Request) -> HTMLResponse:
    from app.passwords import (
        generate_menu_password,
        generate_mmi_admin_password,
        generate_sip_password,
    )

    return templates.TemplateResponse(
        request,
        "phone_form.html",
        {
            "phone": {
                "model": "x7c",
                "menu_password": generate_menu_password(),
                "mmi_admin_password": generate_mmi_admin_password(),
                "sip1_enable": 1,
                "sip1_password": generate_sip_password(),
                "sip2_password": generate_sip_password(),
                "wan_mask": "255.255.255.0",
            },
            "settings": db.get_settings(),
            "model_labels": MODEL_LABELS,
            "form_action": "/phones/new",
            "is_new": True,
        },
    )


@app.post("/phones/new")
async def phone_create(request: Request) -> RedirectResponse:
    form = dict(await request.form())
    data = _phone_from_form(form)
    if data["model"] not in MODEL_LABELS:
        return _redirect("/phones/new", error="Неизвестная модель")
    if not db.normalize_mac(data["mac"]):
        return _redirect("/phones/new", error="MAC обязателен")
    try:
        phone_id = db.upsert_phone(data)
    except sqlite3.IntegrityError:
        return _redirect("/phones/new", error="MAC уже существует")
    return _redirect(f"/phones/{phone_id}", msg="Аппарат сохранён")


@app.get("/phones/{phone_id}", response_class=HTMLResponse)
def phone_edit(request: Request, phone_id: int) -> HTMLResponse:
    phone = db.get_phone(phone_id)
    if not phone:
        raise HTTPException(status_code=404, detail="Phone not found")
    return templates.TemplateResponse(
        request,
        "phone_form.html",
        {
            "phone": phone,
            "settings": db.get_settings(),
            "model_labels": MODEL_LABELS,
            "form_action": f"/phones/{phone_id}",
            "is_new": False,
        },
    )


@app.post("/phones/{phone_id}")
async def phone_update(request: Request, phone_id: int) -> RedirectResponse:
    if not db.get_phone(phone_id):
        raise HTTPException(status_code=404, detail="Phone not found")
    form = dict(await request.form())
    data = _phone_from_form(form)
    if data["model"] not in MODEL_LABELS:
        return _redirect(f"/phones/{phone_id}", error="Неизвестная модель")
    try:
        db.upsert_phone(data, phone_id=phone_id)
    except sqlite3.IntegrityError:
        return _redirect(f"/phones/{phone_id}", error="MAC уже используется другой карточкой")
    return _redirect(f"/phones/{phone_id}", msg="Сохранено")


@app.post("/phones/{phone_id}/generate")
async def phone_generate(request: Request, phone_id: int) -> RedirectResponse:
    form = dict(await request.form())
    data = _phone_from_form(form)
    db.upsert_phone(data, phone_id=phone_id)
    phone = db.get_phone(phone_id)
    assert phone is not None
    try:
        path = config_gen.write_cfg(phone, db.get_settings())
    except Exception as exc:  # noqa: BLE001
        return _redirect(f"/phones/{phone_id}", error=str(exc))
    db.mark_generated(phone_id)
    return _redirect(
        f"/phones/{phone_id}",
        msg=f"Сгенерирован {path.name}",
    )


@app.post("/phones/{phone_id}/regen-passwords")
def phone_regen_passwords(phone_id: int) -> RedirectResponse:
    from app.passwords import generate_menu_password, generate_mmi_admin_password

    phone = db.get_phone(phone_id)
    if not phone:
        raise HTTPException(status_code=404, detail="Phone not found")
    phone["menu_password"] = generate_menu_password()
    phone["mmi_admin_password"] = generate_mmi_admin_password()
    db.upsert_phone(phone, phone_id=phone_id)
    return _redirect(
        f"/phones/{phone_id}",
        msg="MMI/Menu пароли перегенерированы",
    )


@app.post("/phones/{phone_id}/regen-sip-passwords")
def phone_regen_sip_passwords(phone_id: int) -> RedirectResponse:
    from app.passwords import generate_sip_password

    phone = db.get_phone(phone_id)
    if not phone:
        raise HTTPException(status_code=404, detail="Phone not found")
    phone["sip1_password"] = generate_sip_password()
    if phone.get("sip2_enable"):
        phone["sip2_password"] = generate_sip_password()
    db.upsert_phone(phone, phone_id=phone_id)
    return _redirect(
        f"/phones/{phone_id}",
        msg="SIP-пароли перегенерированы — обновите секреты в Asterisk",
    )


@app.post("/phones/{phone_id}/delete")
def phone_delete(phone_id: int) -> RedirectResponse:
    phone = db.get_phone(phone_id)
    if phone:
        cfg = config_gen.provision_dir() / config_gen.cfg_filename(phone["mac"])
        if cfg.exists():
            cfg.unlink()
        db.delete_phone(phone_id)
    return _redirect("/", msg="Аппарат удалён")


@app.get("/phones/{phone_id}/preview", response_class=HTMLResponse)
def phone_preview(request: Request, phone_id: int) -> HTMLResponse:
    phone = db.get_phone(phone_id)
    if not phone:
        raise HTTPException(status_code=404, detail="Phone not found")
    content = config_gen.render_cfg(phone, db.get_settings())
    return templates.TemplateResponse(
        request,
        "preview.html",
        {
            "phone": phone,
            "filename": config_gen.cfg_filename(phone["mac"]),
            "content": content,
        },
    )


@app.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request) -> HTMLResponse:
    settings = db.get_settings()
    return templates.TemplateResponse(
        request,
        "settings.html",
        {
            "settings": settings,
            "interfaces": dhcp.list_interfaces(),
            "ldap_admin_dn": db.ldap_admin_dn(settings.get("ldap_base", "")),
            "ldap_base_from_domain": db.domain_to_base(
                settings.get("ldap_domain", "")
            ),
        },
    )


@app.post("/settings")
async def settings_save(request: Request) -> RedirectResponse:
    form = dict(await request.form())
    keys = [
        "pbx_host",
        "pbx_port",
        "ldap_host",
        "ldap_port",
        "ldap_organisation",
        "ldap_domain",
        "ldap_admin_password",
        "ldap_base",
        "ldap_title",
        "ldap_username",
        "ldap_password",
        "l2tp_server",
        "l2tp_user",
        "l2tp_password",
        "provision_base_url",
        "lock_after_provision",
        "dhcp_interface",
        "dhcp_range_start",
        "dhcp_range_end",
        "dhcp_router",
        "dhcp_dns",
    ]
    values = {key: str(form.get(key, "")) for key in keys}
    derived_base = db.domain_to_base(values.get("ldap_domain", ""))
    if form.get("sync_ldap_from_domain") or not values.get("ldap_base", "").strip():
        if derived_base:
            values["ldap_base"] = derived_base
    # keep ldap_bind_* aliases in sync for older defaults
    values["ldap_bind_dn"] = values["ldap_username"]
    values["ldap_bind_password"] = values["ldap_password"]
    db.save_settings(values)
    return _redirect("/settings", msg="Настройки сохранены")


@app.get("/dhcp", response_class=HTMLResponse)
def dhcp_page(request: Request) -> HTMLResponse:
    settings = db.get_settings()
    conf = ""
    if dhcp.conf_path().exists():
        conf = dhcp.conf_path().read_text(encoding="utf-8")
    provision_url = settings.get("provision_base_url")
    if not provision_url and settings.get("dhcp_interface"):
        ip_addr = dhcp.iface_ipv4(settings["dhcp_interface"])
        if ip_addr:
            provision_url = f"http://{ip_addr}/provision/"
    return templates.TemplateResponse(
        request,
        "dhcp.html",
        {
            "settings": settings,
            "enabled": dhcp.is_dhcp_enabled(),
            "conf_preview": conf,
            "provision_url": provision_url,
        },
    )


@app.post("/dhcp/enable")
def dhcp_enable() -> RedirectResponse:
    settings = db.get_settings()
    try:
        info = dhcp.enable_dhcp(settings)
    except ValueError as exc:
        return _redirect("/dhcp", error=str(exc))
    if not settings.get("provision_base_url"):
        db.save_settings({"provision_base_url": info["provision_url"]})
    return _redirect("/dhcp", msg=f"DHCP включён на {info['interface']}")


@app.post("/dhcp/disable")
def dhcp_disable() -> RedirectResponse:
    dhcp.disable_dhcp()
    return _redirect("/dhcp", msg="DHCP выключен")


@app.get("/provision/{filename}")
def provision_file(filename: str) -> Response:
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not filename.lower().endswith(".cfg"):
        raise HTTPException(status_code=404, detail="Not found")

    path = config_gen.provision_dir() / filename
    if path.exists():
        return FileResponse(
            path,
            media_type="text/plain; charset=utf-8",
            filename=filename,
        )

    # fallback: generate on the fly from DB by MAC
    mac = filename[:-4]
    phone = db.get_phone_by_mac(mac)
    if not phone:
        raise HTTPException(status_code=404, detail="Config not found")
    content = config_gen.render_cfg(phone, db.get_settings())
    return Response(content, media_type="text/plain; charset=utf-8")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
