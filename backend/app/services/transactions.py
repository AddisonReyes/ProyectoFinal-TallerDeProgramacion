"""Internal transaction boundary for multi-operation maintenance tasks."""
from contextlib import contextmanager
from datetime import datetime, timezone


@contextmanager
def managed_transaction(db):
    """Own one SQLite write transaction; never nest or adopt an existing one."""
    if db.bind.dialect.name != "sqlite" or db.in_transaction():
        raise RuntimeError("Se requiere una sesión SQLite nueva para la transacción administrada")
    try:
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        db.info["managed_transaction"] = True
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.info.pop("managed_transaction", None)


def begin_write(db):
    if not db.info.get("managed_transaction"):
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    else:
        db.flush()


def finish_write(db):
    if db.info.get("managed_transaction"):
        db.flush()
    else:
        db.commit()


def historical_time(db, value):
    """Accept UTC historical timestamps only inside a managed transaction."""
    if value is None:
        return None
    if not db.info.get("managed_transaction") or not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("La fecha histórica requiere una transacción interna y zona horaria")
    value = value.astimezone(timezone.utc).replace(tzinfo=None)
    if value > datetime.now(timezone.utc).replace(tzinfo=None):
        raise ValueError("La fecha histórica no puede estar en el futuro")
    return value
