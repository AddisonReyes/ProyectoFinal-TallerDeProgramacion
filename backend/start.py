"""Start the production API, optionally preparing Railway's mounted SQLite volume."""
import os
import stat
import subprocess
import sys
from pathlib import Path

APP_UID = 10001
APP_GID = 10001
DATA_DIRECTORY = Path("/data")
DB_PATH = DATA_DIRECTORY / "pos.db"


def prepare_volume():
    if os.environ.get("DATABASE_URL") != "sqlite:////data/pos.db":
        raise SystemExit("Para Railway configure DATABASE_URL=sqlite:////data/pos.db")
    if not os.path.ismount(DATA_DIRECTORY):
        raise SystemExit("Falta el volumen persistente montado en /data")
    paths = [DB_PATH, *(Path(str(DB_PATH) + suffix) for suffix in ("-wal", "-shm", "-journal"))]
    if os.geteuid() == 0:
        for path in paths:
            try:
                mode = path.lstat().st_mode
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(mode):
                raise SystemExit(f"El archivo de SQLite no es un archivo regular: {path.name}")
        os.chown(DATA_DIRECTORY, APP_UID, APP_GID)
        os.chmod(DATA_DIRECTORY, 0o700)
        for path in paths:
            if path.exists():
                os.chown(path, APP_UID, APP_GID, follow_symlinks=False)
        os.setgroups([APP_GID])
        os.setgid(APP_GID)
        os.setuid(APP_UID)
    if os.geteuid() == 0:
        raise SystemExit("El proceso no pudo abandonar los privilegios de root")
    if not os.access(DATA_DIRECTORY, os.W_OK | os.X_OK):
        raise SystemExit("El usuario de aplicación no puede escribir en /data; revise RAILWAY_RUN_UID")
    if DB_PATH.exists() and not os.access(DB_PATH, os.R_OK | os.W_OK):
        raise SystemExit("El usuario de aplicación no puede leer y escribir la base SQLite")


def main():
    # Compose uses the same image for its explicit migration command.
    if len(sys.argv) > 1:
        os.execvp(sys.argv[1], sys.argv[1:])
        return
    port = os.environ.get("PORT", "8000")
    if not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise SystemExit("PORT debe ser un puerto TCP válido")
    if os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("RAILWAY_MIGRATE_ON_START") == "1":
        prepare_volume()
        subprocess.run(["alembic", "upgrade", "head"], check=True)
    os.execvp("uvicorn", ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", port, "--no-proxy-headers"])


if __name__ == "__main__":
    main()
