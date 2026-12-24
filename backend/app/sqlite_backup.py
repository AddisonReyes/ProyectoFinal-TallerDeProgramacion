"""Respaldo, verificación y restauración de SQLite mediante la API de backup."""
import argparse
from contextlib import closing
import os
import sqlite3
import tempfile
from pathlib import Path


def connect_readonly(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError("El archivo SQLite no existe o está vacío")
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)


def verify(path):
    with closing(connect_readonly(path)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("La comprobación de integridad falló")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("El respaldo contiene referencias inválidas")


def backup(source, destination):
    source = Path(source).resolve(strict=True)
    destination = Path(destination).resolve()
    if source == destination:
        raise ValueError("El origen y el destino deben ser diferentes")
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Reserve the output without silently replacing an existing backup.
    with destination.open("xb"):
        pass
    try:
        with closing(connect_readonly(source)) as src, closing(sqlite3.connect(destination)) as dst:
            src.backup(dst)
        verify(destination)
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def restore(source, destination, confirm_restore, services_stopped):
    if not confirm_restore or not services_stopped:
        raise ValueError("Indique --confirm-restore y --services-stopped tras detener todos los procesos que usan la base")
    source = Path(source).resolve(strict=True)
    destination = Path(destination).resolve()
    if source == destination:
        raise ValueError("El origen y el destino deben ser diferentes")
    verify(source)
    if not destination.parent.is_dir():
        raise ValueError("El directorio de destino no existe")
    for suffix in ("-wal", "-shm", "-journal"):
        if Path(str(destination) + suffix).exists():
            raise ValueError("Hay archivos auxiliares de SQLite; detenga los procesos y resuelva la recuperación antes de restaurar")
    fd, temp_name = tempfile.mkstemp(prefix=".restore-", suffix=".db", dir=destination.parent)
    os.close(fd)
    temp = Path(temp_name)
    try:
        with closing(connect_readonly(source)) as src, closing(sqlite3.connect(temp)) as dst:
            src.backup(dst)
        verify(temp)
        os.replace(temp, destination)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("backup")
    create.add_argument("source"); create.add_argument("destination")
    check = sub.add_parser("verify"); check.add_argument("source")
    recover = sub.add_parser("restore")
    recover.add_argument("source"); recover.add_argument("destination")
    recover.add_argument("--confirm-restore", action="store_true", help="Confirma que se sobrescribirá la base de destino")
    recover.add_argument("--services-stopped", action="store_true", help="Confirma que todos los procesos que usan la base están detenidos")
    args = parser.parse_args()
    try:
        if args.action == "backup":
            backup(args.source, args.destination)
        elif args.action == "verify":
            verify(args.source)
        else:
            restore(args.source, args.destination, args.confirm_restore, args.services_stopped)
    except (OSError, sqlite3.Error, ValueError) as exc:
        raise SystemExit(f"Operación cancelada: {exc}") from exc
    print("Operación completada; integridad verificada.")


if __name__ == "__main__":
    main()
