import json
import os
import traceback
from pathlib import Path

from flask import (
    Flask, Response, flash, jsonify, redirect, render_template, request, url_for,
)

from .checker import run_checks
from .config import get_site, load_sites
from .worker import close_login, save_login, start_login


def create_app(vault, worker, settings) -> Flask:
    template_dir = Path(__file__).resolve().parent.parent / "templates"
    app = Flask(__name__, template_folder=str(template_dir))
    app.secret_key = os.getenv("FLASK_SECRET", "cookie-sentinel-dev")

    @app.errorhandler(500)
    def internal_error(error):
        # 把真实异常打到容器日志，方便在绿联日志页定位
        print(f"[500] {request.method} {request.path}", file=__import__("sys").stderr)
        traceback.print_exc(file=__import__("sys").stderr)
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
        return render_template("index.html", rows=rows, sessions=list(worker.sessions))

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

    @app.route("/login/<site_id>", methods=["POST"])
    def login(site_id):
        try:
            site = get_site(site_id)
            if not site:
                flash("站点不存在，请检查 config/sites.yaml 是否已上传")
                return redirect(url_for("index"))
            message = worker.submit(lambda p: start_login(p, site, worker, vault))
            flash(message)
            flash("noVNC 地址：请在项目中查看 6080 端口映射")
        except Exception as exc:
            flash(f"打开登录页失败：{exc}")
        return redirect(url_for("index"))

    @app.route("/save/<site_id>", methods=["POST"])
    def save(site_id):
        try:
            site = get_site(site_id)
            if not site:
                flash("站点不存在，请检查 config/sites.yaml 是否已上传")
                return redirect(url_for("index"))
            message = worker.submit(lambda p: save_login(p, site, worker, vault))
            status = vault.read_status()
            status[site_id] = {"status": "valid", "reason": "手动刷新", "checked_at": ""}
            vault.write_status(status)
            flash(message)
        except Exception as exc:
            flash(f"保存失败：{exc}")
        return redirect(url_for("index"))

    @app.route("/discard/<site_id>", methods=["POST"])
    def discard(site_id):
        flash(close_login(site_id, worker))
        return redirect(url_for("index"))

    @app.route("/api/status")
    def api_status():
        return jsonify(vault.read_status())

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

    return app
