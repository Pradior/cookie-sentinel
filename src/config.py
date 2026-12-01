import os
from pathlib import Path

import yaml

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = Path(os.getenv("CONFIG_DIR", BASE_DIR / "config"))
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
VAULT_DIR = DATA_DIR / "vault"
PROFILE_DIR = DATA_DIR / "profiles"
LOG_DIR = DATA_DIR / "logs"
STATUS_FILE = DATA_DIR / "status.json"

for directory in (VAULT_DIR, PROFILE_DIR, LOG_DIR):
    directory.mkdir(parents=True, exist_ok=True)


def _load_yaml(name: str) -> dict:
    path = CONFIG_DIR / name
    if not path.exists():
        print(f"警告：配置文件缺失 {path}，使用默认配置", file=__import__("sys").stderr)
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        print(f"警告：读取配置 {path} 失败：{exc}", file=__import__("sys").stderr)
        return {}


def load_sites() -> list[dict]:
    raw = _load_yaml("sites.yaml")
    defaults = raw.get("defaults", {})
    sites = []
    for site in raw.get("sites", []):
        merged = dict(defaults)
        merged.update(site)
        merged.setdefault("timeout_seconds", 30)
        merged.setdefault("proxy", None)
        sites.append(merged)
    return sites


def get_site(site_id: str) -> dict | None:
    for site in load_sites():
        if site["id"] == site_id:
            return site
    return None


def load_settings() -> dict:
    settings = {
        "schedule": {"cron": "0 9 * * *"},
        "notification": {"channels": ["wecom"], "only_on_change": True},
        "browser": {"headless": True, "viewport": {"width": 1440, "height": 900}},
    }
    user = _load_yaml("settings.yaml")
    for key, value in user.items():
        if isinstance(value, dict) and isinstance(settings.get(key), dict):
            settings[key].update(value)
        else:
            settings[key] = value
    return settings
