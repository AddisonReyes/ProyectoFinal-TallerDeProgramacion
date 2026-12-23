# Instalación y demostración

Requisitos: Docker Engine o Docker Desktop con Compose y Git. Copie `.env.example` a `.env` y defina un JWT_SECRET aleatorio exclusivo de al menos 32 bytes. No lo comparta ni versione.

```sh
docker compose up --build -d
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.create_admin
```

Abra http://localhost:3000 e inicie sesión. No hay usuario ni contraseña predeterminados. El volumen `sqlite_data` conserva SQLite. No ejecute `docker compose down -v` si necesita conservar datos.

Para una demostración aislada, copie `.env.example` a `.env.demo`, configure un secreto diferente y cambie `DATABASE_URL` a `sqlite:////data/demo.db`. El nombre de archivo debe empezar por `demo`. Con los puertos 3000 y 8000 libres:

```sh
docker compose --env-file .env.demo -p pos-demo up -d --build
docker compose --env-file .env.demo -p pos-demo exec backend alembic upgrade head
docker compose --env-file .env.demo -p pos-demo exec backend python -m app.create_admin
docker compose --env-file .env.demo -p pos-demo exec -e POS_DEMO=1 backend python -m app.seed_demo --demo --admin NOMBRE_USUARIO
```

El proyecto `pos-demo` usa un volumen distinto al proyecto de desarrollo. El seed agrega clientes y productos ficticios con movimientos iniciales; se puede repetir y no crea usuarios ni facturas. Rechaza una base con facturas o datos de negocio ajenos a la demostración. No apunte la configuración de demo a un volumen existente con datos reales.
