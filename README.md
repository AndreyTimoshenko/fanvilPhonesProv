# Fanvil Provision Stand

Стенд автопровижининга телефонов **Fanvil X7C / X7V2 / X210** в Docker:

- веб-UI + SQLite (пароли открытым текстом; **Menu/MMI и SIP secret генерируются на каждый аппарат** для ручного занесения в Asterisk);
- генерация `{MAC}.cfg` по шаблону модели;
- HTTP provision на порту **80** (`/provision/{MAC}.cfg`);
- DHCP (dnsmasq) с **option 66** на выбранном интерфейсе (включается вручную);
- LDAP **не поднимается здесь** — только параметры подключения (host/bind/…) в cfg; сервер LDAP на Asterisk.

## Быстрый старт

```bash
cd fanvil-provision
cp .env.example .env   # при необходимости поправьте секреты
docker compose up -d --build
```

UI: [http://127.0.0.1/](http://127.0.0.1/) (контейнер `app` в `network_mode: host`).

Вход: логин/пароль из `.env` (`ADMIN_USER` / `ADMIN_PASSWORD`). Без сессии UI закрыт; **`/provision/{MAC}.cfg` для телефонов открыт**.

Сервисы:

| Сервис | Назначение |
|--------|------------|
| `app` | UI, API, раздача cfg, управление флагом DHCP |
| `dhcp` | dnsmasq (host network), стартует только если есть `data/dnsmasq/enabled` |

## Сценарий оператора

1. **Настройки** — PBX/LDAP defaults (`X.X.X.X`), L2TP `X.X.X.X`, пул DHCP и NIC стенда.
2. **Новый аппарат** — модель, MAC, SIP, static IP, LDAP override при необходимости, VPN да/нет.
3. **Сохранить и сгенерировать cfg**.
4. Страница **DHCP** → **DHCP ON** (только на стендовом линке!).
5. Подключить телефон к стенду → option 66 → загрузка cfg → reboot.
6. **DHCP OFF**.


## Данные и бэкап

- SQLite: `data/provision.db`
- Готовые cfg: `data/provision/*.cfg`
- DHCP: `data/dnsmasq/`

Бэкап стенда = копия каталога `data/`.

## Безопасность

Стенд только в доверенной сети. DHCP не поднимать в общей LAN. Пароли в UI/БД намеренно plaintext.
