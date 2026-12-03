import sys

from .config import PROFILE_DIR

# Chromium 用这些文件标记「该 profile 已被某个浏览器实例占用」。
# 容器被强制停止/重启后，这些锁会残留，导致下次 launch_persistent_context
# 启动的进程立刻退出，报 "Target page, context or browser has been closed"。
STALE_LOCKS = ("SingletonLock", "SingletonCookie", "SingletonSocket")


def _clean_stale_locks(profile) -> None:
    for name in STALE_LOCKS:
        target = profile / name
        try:
            # SingletonLock 通常是符号链接，exists() 对断链返回 False，
            # 所以优先用 is_symlink() 判断，再统一 unlink。
            if target.exists() or target.is_symlink():
                target.unlink()
                print(f"已清理残留浏览器锁：{target}", file=sys.stderr)
        except OSError as exc:
            print(f"清理锁文件失败 {target}：{exc}", file=sys.stderr)


def proxy_config(proxy: str | None) -> dict | None:
    if not proxy:
        return None
    return {"server": proxy}


def open_context(p, site: dict, headless: bool = True, viewport: dict | None = None,
                 user_agent: str | None = None):
    profile = PROFILE_DIR / site["id"]
    profile.mkdir(parents=True, exist_ok=True)
    _clean_stale_locks(profile)
    kwargs = {
        "headless": headless,
        "viewport": viewport or {"width": 1440, "height": 900},
        "args": [
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            # 容器内 /dev/shm 往往只有 64MB，Chromium 会崩溃；
            # 改用 /tmp 规避（compose 里已设 shm_size，这里再兜一层）。
            "--disable-dev-shm-usage",
        ],
        "timeout": 60000,
    }
    proxy = proxy_config(site.get("proxy"))
    if proxy:
        kwargs["proxy"] = proxy
    if user_agent:
        kwargs["user_agent"] = user_agent
    return p.chromium.launch_persistent_context(str(profile), **kwargs)


def first_page(ctx):
    return ctx.pages[0] if ctx.pages else ctx.new_page()
