import json
import os
import secrets
import sys
import traceback
from pathlib import Path

from flask import (
    Flask, Response, flash, jsonify, redirect, render_template, request, url_for,
)

from .checker import run_checks
from .config import DATA_DIR, get_site, load_sites
from .worker import close_login, save_login, start_login


def _resolve_secret_key() -> str:
    """优先用 .env 的值；留空则生成并持久化一个随机 key，避免 flash() 报 500。"""
    key = os.getenv("FLASK_SECRET", "").strip()
    if key:
        return key
    key_file = DATA_DIR / "flask_secret.key"
    if key_file.exists():
        cached = key_file.read_text(encoding="ascii").strip()
        if cached:
            return cached
    key = secrets.token_hex(32)
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.write_text(key, encoding="ascii")
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    print(f"已生成 Flask secret key 并保存到 {key_file}", file=sys.stderr)
    return key


NOVNC_CONFIG_FILE = DATA_DIR / "settings.json"


def _load_novnc_url() -> str:
    """页面上保存的地址优先；其次兼容 .env 的 NOVNC_PUBLIC_URL。"""
    try:
        if NOVNC_CONFIG_FILE.exists():
            data = json.loads(NOVNC_CONFIG_FILE.read_text(encoding="utf-8"))
            url = str(data.get("novnc_url", "")).strip()
            if url:
                return url
    except Exception:
        pass
    return os.getenv("NOVNC_PUBLIC_URL", "").strip()


def _save_novnc_url(url: str) -> None:
    try:
        data = {}
        if NOVNC_CONFIG_FILE.exists():
            data = json.loads(NOVNC_CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    data["novnc_url"] = url.strip()
    NOVNC_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    NOVNC_CONFIG_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def create_app(vault, worker, settings) -> Flask:
    template_dir = Path(__file__).resolve().parent.parent / "templates"
    app = Flask(__name__, template_folder=str(template_dir))
    app.secret_key = _resolve_secret_key()

    @app.errorhandler(500)
    def internal_error(error):
        # 把真实异常打到容器日志，方便在绿联日志页定位
        print(f"[500] {request.method} {request.path}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        return (
            "<h2>500 内部错误</h2>"
            "<p>请在绿联容器日志页查看 <code>app.log</code> 中的 traceback。</p>"
            "<p><a href='/'>返回首页</a></p>",
            500,
        )

    @app.route("/")
    def index():
        status = vault.read_status()
        rows = []
        for site in load_sites():
            rows.append({
                "id": site["id"],
                "name": site["name"],
                "cached": vault.has(site["id"]),
                "status": status.get(site["id"], {}).get("status", "未检测"),
                "reason": status.get(site["id"], {}).get("reason", ""),
                "checked_at": status.get(site["id"], {}).get("checked_at", ""),
                "note": site.get("note", ""),
            })
        return render_template(
            "index.html",
            rows=rows,
            sessions=list(worker.sessions),
            novnc_url=_load_novnc_url(),
        )

    @app.route("/check", methods=["POST"])
    def check_all():
        try:
            results = worker.submit(
                lambda p: run_checks(p, load_sites(), vault, set(worker.sessions)),
                timeout=600,
            )
            expired = sum(1 for r in results if r["status"] != "valid")
            flash(f"巡检完成：{len(results)} 个站点，{expired} 个需要处理")
        except Exception as exc:
            flash(f"巡检失败：{exc}")
        return redirect(url_for("index"))

    def _is_ajax() -> bool:
        return request.headers.get("X-Requested-With") == "XMLHttpRequest"

    @app.route("/login/<site_id>", methods=["POST"])
    def login(site_id):
        try:
            site = get_site(site_id)
            if not site:
                msg = "站点不存在，请检查 config/sites.yaml 是否已上传"
                flash(msg)
                return jsonify({"ok": False, "message": msg}) if _is_ajax() else redirect(url_for("index"))
            message = worker.submit(lambda p: start_login(p, site, worker, vault))
            flash(message)
            if _is_ajax():
                return jsonify({"ok": True, "message": message, "site_name": site["name"]})
        except Exception as exc:
            msg = f"打开登录页失败：{exc}"
            flash(msg)
            if _is_ajax():
                return jsonify({"ok": False, "message": msg})
        return redirect(url_for("index"))

    @app.route("/save/<site_id>", methods=["POST"])
    def save(site_id):
        try:
            site = get_site(site_id)
            if not site:
                msg = "站点不存在，请检查 config/sites.yaml 是否已上传"
                flash(msg)
                return jsonify({"ok": False, "message": msg}) if _is_ajax() else redirect(url_for("index"))
            message = worker.submit(lambda p: save_login(p, site, worker, vault))
            status = vault.read_status()
            status[site_id] = {"status": "valid", "reason": "手动刷新", "checked_at": ""}
            vault.write_status(status)
            flash(message)
            if _is_ajax():
                return jsonify({"ok": True, "message": message})
        except Exception as exc:
            msg = f"保存失败：{exc}"
            flash(msg)
            if _is_ajax():
                return jsonify({"ok": False, "message": msg})
        return redirect(url_for("index"))

    @app.route("/discard/<site_id>", methods=["POST"])
    def discard(site_id):
        message = close_login(site_id, worker)
        flash(message)
        if _is_ajax():
            return jsonify({"ok": True, "message": message})
        return redirect(url_for("index"))

    @app.route("/api/status")
    def api_status():
        return jsonify(vault.read_status())

    @app.route("/api/config/novnc", methods=["GET", "POST"])
    def api_novnc_config():
        if request.method == "POST":
            url = (request.get_json(silent=True) or {}).get("url", "")
            url = str(url).strip()
            if url and not (url.startswith("http://") or url.startswith("https://")):
                return jsonify({"ok": False, "message": "地址需以 http:// 或 https:// 开头"})
            try:
                _save_novnc_url(url)
                return jsonify({"ok": True, "url": url, "message": "已保存 noVNC 地址"})
            except Exception as exc:
                return jsonify({"ok": False, "message": f"保存失败：{exc}"})
        return jsonify({"url": _load_novnc_url()})

    @app.route("/api/export/<site_id>")
    def export(site_id):
        record = vault.load(site_id)
        if not record:
            return jsonify({"error": "not found"}), 404
        body = json.dumps(record, ensure_ascii=False, indent=2)
        return Response(
            body,
            mimetype="application/json",
            headers={"Content-Disposition": f'attachment; filename="{site_id}.json"'},
        )

    @app.route("/api/credential/<site_id>")
    def api_credential(site_id):
        """返回已保存站点的 UA 与 Cookie，供页面直接查看/复制。"""
        record = vault.load(site_id)
        if not record:
            return jsonify({"error": "not found"}), 404

        state = record.get("storage_state") or {}
        raw_cookies = state.get("cookies") or []
        cookies = []
        for c in raw_cookies:
            cookies.append({
                "name": c.get("name", ""),
                "value": c.get("value", ""),
                "domain": c.get("domain", ""),
                "path": c.get("path", "/"),
                "expires": c.get("expires", -1),
                "httpOnly": bool(c.get("httpOnly", False)),
                "secure": bool(c.get("secure", False)),
            })

        # 格式 1：按域名分组的 name=value; ...（可直接粘到浏览器/curl）
        grouped: dict[str, list[str]] = {}
        for c in cookies:
            grouped.setdefault(c["domain"] or "(未知域名)", []).append(
                f'{c["name"]}={c["value"]}'
            )
        header_lines = []
        for domain, pairs in grouped.items():
            header_lines.append(f"# {domain}")
            header_lines.append("; ".join(pairs))
            header_lines.append("")
        header = "\n".join(header_lines).rstrip()

        # 格式 2：Netscape cookie.txt
        net_lines = ["# Netscape HTTP Cookie File"]
        for c in cookies:
            domain = c["domain"]
            flag = "TRUE" if domain.startswith(".") else "FALSE"
            expires = c["expires"]
            if not isinstance(expires, (int, float)) or expires < 0:
                expires = 0
            net_lines.append("\t".join([
                domain, flag, c["path"] or "/",
                "TRUE" if c["secure"] else "FALSE",
                str(int(expires)), c["name"], c["value"],
            ]))
        netscape = "\n".join(net_lines)

        # 格式 3：完整 JSON（原始记录）
        jsondump = json.dumps(record, ensure_ascii=False, indent=2)

        site = get_site(site_id) or {}
        return jsonify({
            "site_id": site_id,
            "site_name": site.get("name", site_id),
            "user_agent": record.get("user_agent", ""),
            "saved_at": record.get("saved_at", "") or record.get("updated_at", ""),
            "cookie_count": len(cookies),
            "formats": {
                "header": header,
                "netscape": netscape,
                "json": jsondump,
            },
        })

    return app
