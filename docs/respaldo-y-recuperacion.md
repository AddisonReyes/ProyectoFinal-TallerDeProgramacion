# Respaldo y recuperación

El módulo `app.sqlite_backup` usa la API de backup de SQLite y verifica `integrity_check` y `foreign_key_check`. No copia el archivo activo directamente. No sobrescribe un respaldo existente. Guarde las copias fuera del volumen y proteja su acceso.

Ejemplo para desarrollo en una terminal POSIX, desde la raíz; cree `backups` y asegure que el usuario del contenedor pueda escribir en él:
```sh
mkdir -p backups
docker compose run --rm --no-deps --volume "$(pwd)/backups:/backups" backend python -m app.sqlite_backup backup /data/pos.db /backups/pos-2026-12-23.db
docker compose run --rm --no-deps --volume "$(pwd)/backups:/backups" backend python -m app.sqlite_backup verify /backups/pos-2026-12-23.db
```

Para restaurar, detenga **todos** los procesos y conexiones que usan la base, incluido el backend; confirme el destino y haga antes otro respaldo. La operación sobrescribe el destino:
```sh
docker compose stop backend frontend
docker compose run --rm --no-deps --volume "$(pwd)/backups:/backups" backend python -m app.sqlite_backup restore /backups/pos-2026-12-23.db /data/pos.db --confirm-restore --services-stopped
docker compose up -d
```

La herramienta rechaza archivos auxiliares WAL, SHM o journal en el destino. Las opciones de confirmación son una declaración del operador: la herramienta no puede comprobar que otros procesos o contenedores estén detenidos. No los omita. Para producción use los mismos comandos agregando `--env-file .env.production -f docker-compose.prod.yml` después de `docker compose`; el usuario 10001 debe poder leer o escribir la carpeta montada. Valide periódicamente una restauración en una base aislada.
