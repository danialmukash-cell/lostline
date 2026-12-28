"""Start the server in a container. On your own computer use launch.py."""

import os
import sys
from pathlib import Path

USER = 10001
PORT = "8000"


def public_address(env):
    """The https address Twilio has to sign for. Fly.io and Render tell the app its own name."""
    name = env.get("FLY_APP_NAME")
    return (
        env.get("PUBLIC_BASE_URL")
        or env.get("RENDER_EXTERNAL_URL")
        or (f"https://{name}.fly.dev" if name else "")
    )


def command(env):
    return [
        *(sys.executable, "-m", "uvicorn", "app:app", "--host", "0.0.0.0"),
        *("--port", env.get("PORT") or PORT, "--ws-max-size", "65536", "--no-access-log"),
        *("--timeout-graceful-shutdown", "10"),
    ]


def give_up_root(folder):
    """A host may attach the disk as root's. Hand it over, then go on as an ordinary user."""
    if os.geteuid() == 0 and folder is not None:
        folder.mkdir(parents=True, exist_ok=True)
        try:
            for path in (folder, *folder.glob("*.sqlite3*")):
                os.chown(path, USER, USER, follow_symlinks=False)
        except OSError as error:
            print(f"Could not hand over {folder}: {error}", flush=True)
    if os.geteuid() == 0:
        os.setgroups([])
        os.setgid(USER)
        os.setuid(USER)
    if folder is not None and not os.access(folder, os.W_OK | os.X_OK):
        sys.exit(f"The server cannot write to {folder}, so no report could be saved.")


if __name__ == "__main__":
    dsn = os.getenv("DATABASE_URL")
    if dsn and not dsn.startswith(("postgres://", "postgresql://")):
        sys.exit("DATABASE_URL must be a PostgreSQL URL")
    give_up_root(None if dsn else Path(os.environ["LOSTLINE_DB"]).parent)
    os.environ["PUBLIC_BASE_URL"] = public_address(os.environ)
    print(f"Lostline | {os.environ['PUBLIC_BASE_URL'] or 'no public address'}", flush=True)
    start = command(os.environ)
    os.execv(start[0], start)
