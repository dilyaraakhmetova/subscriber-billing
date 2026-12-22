import argparse
import os
import threading
import time
import webbrowser

import uvicorn

from .config import ROOT, database_path
from .demo import seed_demo
from .main import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Локальный запуск сервиса баланса.")
    parser.add_argument("--demo", action="store_true", help="Открыть отдельную базу с демонстрационным абонентом.")
    parser.add_argument("--no-open", action="store_true", help="Оставить браузер закрытым.")
    args = parser.parse_args()
    path = ROOT / "data" / "demo-kzt.sqlite3" if args.demo else database_path()
    suffix = f"?subscriber={seed_demo(path)}" if args.demo else ""
    host = os.getenv("BILLING_HOST", "127.0.0.1")
    port = int(os.getenv("BILLING_PORT", "8000"))
    browser_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    if ":" in browser_host:
        browser_host = f"[{browser_host}]"
    url = f"http://{browser_host}:{port}/{suffix}"
    server = uvicorn.Server(uvicorn.Config(create_app(path), host=host, port=port))

    def show_page() -> None:
        while not server.started and not server.should_exit:
            time.sleep(0.1)
        if server.started:
            print(f"Панель оператора: {url}", flush=True)
            if not args.no_open:
                webbrowser.open(url)

    threading.Thread(target=show_page, daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
