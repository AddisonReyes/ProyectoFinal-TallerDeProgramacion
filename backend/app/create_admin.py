"""Create the first administrator interactively: python -m app.create_admin."""
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.security import hasher
from app.database import SessionLocal
from app.models import User


def main():
    name = input("Nombre completo: ").strip()
    username = input("Usuario: ").strip()
    password = getpass("Contraseña (mínimo 12 caracteres): ")
    confirmation = getpass("Confirme la contraseña: ")
    if not name or len(name) > 200 or not username or len(username) > 100 or any(c.isspace() for c in username):
        raise SystemExit("Nombre o usuario inválido")
    if len(password) < 12 or len(password) > 1024 or password != confirmation:
        raise SystemExit("Contraseña inválida o confirmación diferente")
    with SessionLocal() as db:
        if db.bind.dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        if db.scalar(select(User.id).where(User.role == "admin", User.is_active.is_(True)).limit(1)):
            raise SystemExit("Ya existe un administrador activo")
        db.add(User(username=username, full_name=name, role="admin", password_hash=hasher.hash(password)))
        try:
            db.commit()
        except IntegrityError:
            raise SystemExit("El usuario ya existe")
    print("Administrador creado")


if __name__ == "__main__":
    main()
