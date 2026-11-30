import os

import requests

WEBHOOK = os.getenv("WECOM_WEBHOOK", "").strip()


def notify(title: str, lines: list[str]) -> bool:
    if not WEBHOOK:
        return False
    content = f"{title}\n" + "\n".join(f"> {line}" for line in lines)
    payload = {"msgtype": "text", "text": {"content": content[:2000]}}
    try:
        response = requests.post(WEBHOOK, json=payload, timeout=10)
        response.raise_for_status()
        return True
    except Exception:
        return False
