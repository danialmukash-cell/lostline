"""Start one loopback-only desk and open it once it is ready."""

import json
import os
import secrets
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

HOST = "127.0.0.1"
PORT = 8755
URL = f"http://{HOST}:{PORT}/"
BROWSE = "--no-browser" not in sys.argv


def ready():
    try:
        with urllib.request.urlopen(URL + "health", timeout=0.6) as r:
            return json.load(r).get("service") == "lostline"
    except (OSError, ValueError):
        return False


def show():
    for _ in range(80):
        if ready():
            webbrowser.open(URL)
            return
        time.sleep(0.25)


if __name__ == "__main__":
    print(f"Lostline | {URL}", flush=True)
    if ready():
        if BROWSE:
            webbrowser.open(URL)
        print("Already running.")
    else:
        if not os.getenv("LOSTLINE_DESK_PASSWORD"):
            os.environ["LOSTLINE_DESK_PASSWORD"] = secrets.token_urlsafe(18)
            print(
                f"Staff queue | {URL}desk (username: desk, "
                f"password: {os.environ['LOSTLINE_DESK_PASSWORD']})",
                flush=True,
            )
        else:
            print(f"Staff queue | {URL}desk (username: desk)", flush=True)
        if BROWSE:
            threading.Thread(target=show, daemon=True).start()
        uvicorn.run("app:app", host=HOST, port=PORT, access_log=False, ws_max_size=65536)
