import time

from .browser import first_page, open_context
from .config import load_settings
from .notifier import notify


def _cookie_expiry(state: dict) -> float | None:
    expires = [
        c["expires"] for c in state.get("cookies", [])
        if c.get("expires") and c["expires"] > 0
    ]
    return min(expires) if expires else None


def check_site(p, site: dict, vault) -> dict:
    site_id = site["id"]
    record = vault.load(site_id)
    if not record:
        return {"status": "expired", "reason": "未采集过 Cookie"}

    settings = load_settings()
    browser_cfg = settings.get("browser", {})
    viewport = browser_cfg.get("viewport")
    timeout = int(site.get("timeout_seconds", 30)) * 1000
    state = record.get("storage_state", {})
    ctx = None
    try:
        ctx = open_context(
            p, site,
            headless=browser_cfg.get("headless", True),
            viewport=viewport,
            user_agent=record.get("user_agent"),
        )
        page = first_page(ctx)
        page.goto(site["check_url"], wait_until="domcontentloaded", timeout=timeout)
        page.wait_for_timeout(2500)

        url = (page.url or "").lower()
        try:
            body = page.locator("body").inner_text(timeout=5000)[:5000].lower()
        except Exception:
            body = ""

        logged_out_url = any(x.lower() in url for x in site.get("logged_out_url_patterns", []))
        logged_out_text = any(x.lower() in body for x in site.get("logged_out_texts", []))
        logged_in_url = any(x.lower() in url for x in site.get("logged_in_url_patterns", []))

        hit = False
        for selector in site.get("logged_in_selectors", []):
            try:
                if page.locator(selector).count() > 0:
                    hit = True
                    break
            except Exception:
                continue

        if logged_out_url:
            status, reason = "expired", "跳转到登录页"
        elif logged_out_text and not (hit or logged_in_url):
            status, reason = "expired", "页面出现登录提示"
        elif hit or logged_in_url:
            status, reason = "valid", "检测到登录态标记"
        else:
            status, reason = "unknown", "无法判定，建议手动检查"

        expiry = _cookie_expiry(state)
        result = {"status": status, "reason": reason}
        if expiry:
            result["cookie_expiry"] = time.strftime("%Y-%m-%d", time.localtime(expiry))
        return result
    except Exception as exc:
        return {"status": "error", "reason": str(exc)[:300]}
    finally:
        if ctx:
            try:
                ctx.close()
            except Exception:
                pass


def run_checks(p, sites: list[dict], vault, active_sessions: set | None = None) -> list[dict]:
    previous = vault.read_status()
    only_on_change = load_settings().get("notification", {}).get("only_on_change", True)
    active_sessions = active_sessions or set()
    results = []
    alerts = []

    for site in sites:
        if site["id"] in active_sessions:
            result = {"status": "skipped", "reason": "登录会话进行中"}
        else:
            result = check_site(p, site, vault)
        vault.update_status(site["id"], result)
        results.append({"site": site["name"], "id": site["id"], **result})

        prev = previous.get(site["id"], {}).get("status")
        changed = prev != result["status"]
        if result["status"] in ("expired", "unknown", "error"):
            if changed or not only_on_change:
                alerts.append(f"{site['name']}：{result['status']} - {result['reason']}")
        elif prev and prev != "valid":
            alerts.append(f"{site['name']}：已恢复登录态")

    if alerts:
        notify("Cookie 巡检结果", alerts)
    return results
