from .config import PROFILE_DIR


def proxy_config(proxy: str | None) -> dict | None:
    if not proxy:
        return None
    return {"server": proxy}


def open_context(p, site: dict, headless: bool = True, viewport: dict | None = None,
                 user_agent: str | None = None):
    profile = PROFILE_DIR / site["id"]
    profile.mkdir(parents=True, exist_ok=True)
    kwargs = {
        "headless": headless,
        "viewport": viewport or {"width": 1440, "height": 900},
        "args": ["--disable-blink-features=AutomationControlled", "--no-sandbox"],
    }
    proxy = proxy_config(site.get("proxy"))
    if proxy:
        kwargs["proxy"] = proxy
    if user_agent:
        kwargs["user_agent"] = user_agent
    return p.chromium.launch_persistent_context(str(profile), **kwargs)


def first_page(ctx):
    return ctx.pages[0] if ctx.pages else ctx.new_page()
