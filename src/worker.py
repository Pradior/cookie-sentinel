import queue
import threading
from datetime import datetime


class AsyncResult:
    def __init__(self):
        self._event = threading.Event()
        self._value = None
        self._error = None

    def set(self, value):
        self._value = value
        self._event.set()

    def fail(self, error):
        self._error = error
        self._event.set()

    def get(self, timeout: float | None = None):
        if not self._event.wait(timeout):
            raise TimeoutError("浏览器任务超时")
        if self._error:
            raise self._error
        return self._value


class BrowserWorker:
    def __init__(self, vault, settings):
        self.vault = vault
        self.settings = settings
        self.queue = queue.Queue()
        self.sessions: dict[str, object] = {}
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._loop, daemon=True, name="browser-worker")
        self._thread.start()

    def submit(self, fn, timeout: float = 240):
        result = AsyncResult()
        self.queue.put((fn, result))
        return result.get(timeout)

    def _loop(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            self.p = p
            while True:
                fn, result = self.queue.get()
                try:
                    result.set(fn(p))
                except BaseException as exc:
                    result.fail(exc)


def start_login(p, site: dict, worker: BrowserWorker, vault) -> str:
    from .browser import first_page, open_context

    site_id = site["id"]
    existing = worker.sessions.get(site_id)
    if existing:
        try:
            existing.close()
        except Exception:
            pass

    settings = worker.settings
    viewport = settings.get("browser", {}).get("viewport")
    record = vault.load(site_id) or {}
    ctx = open_context(
        p, site,
        headless=False,
        viewport=viewport,
        user_agent=record.get("user_agent"),
    )
    page = first_page(ctx)
    page.goto(site["home_url"], wait_until="domcontentloaded", timeout=60000)
    worker.sessions[site_id] = ctx
    return f"已在 VNC 中打开 {site['name']}，请登录完成后点击「保存并退出」"


def save_login(p, site: dict, worker: BrowserWorker, vault) -> str:
    from .browser import first_page

    site_id = site["id"]
    ctx = worker.sessions.get(site_id)
    if not ctx:
        raise RuntimeError("没有进行中的登录会话")
    page = first_page(ctx)
    ua = page.evaluate("navigator.userAgent")
    state = ctx.storage_state()
    payload = {
        "site_id": site_id,
        "user_agent": ua,
        "storage_state": state,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
    }
    vault.save(site_id, payload)
    ctx.close()
    worker.sessions.pop(site_id, None)
    return f"{site['name']} 的 Cookie 与 UA 已保存"


def close_login(site_id: str, worker: BrowserWorker) -> str:
    ctx = worker.sessions.pop(site_id, None)
    if ctx:
        try:
            ctx.close()
        except Exception:
            pass
    return "会话已关闭，未保存"
