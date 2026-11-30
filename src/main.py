import argparse
import sys

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from .config import load_settings, load_sites
from .controller import create_app
from .vault import Vault
from .worker import BrowserWorker


def serve() -> None:
    vault = Vault()
    settings = load_settings()
    worker = BrowserWorker(vault, settings)
    worker.start()

    def scheduled_check():
        from .checker import run_checks
        try:
            worker.submit(
                lambda p: run_checks(p, load_sites(), vault, set(worker.sessions)),
                timeout=900,
            )
        except Exception as exc:
            print(f"scheduled check failed: {exc}", file=sys.stderr)

    cron = settings.get("schedule", {}).get("cron", "0 9 * * *")
    scheduler = BackgroundScheduler()
    scheduler.add_job(scheduled_check, CronTrigger.from_crontab(cron), id="check")
    scheduler.start()
    print(f"scheduled check: {cron}")

    app = create_app(vault, worker, settings)
    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)


def check_now() -> None:
    from playwright.sync_api import sync_playwright

    from .checker import run_checks

    vault = Vault()
    with sync_playwright() as p:
        results = run_checks(p, load_sites(), vault)
    for item in results:
        print(f"{item['site']:12} {item['status']:8} {item['reason']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Cookie Sentinel")
    parser.add_argument("command", choices=["serve", "check"])
    args = parser.parse_args()
    if args.command == "serve":
        serve()
    else:
        check_now()


if __name__ == "__main__":
    main()
