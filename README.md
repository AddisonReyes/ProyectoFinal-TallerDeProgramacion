# Punto de venta

Base de desarrollo para un sistema de punto de venta y facturación. Esta primera fase solo configura la infraestructura y una comprobación real de conectividad.

## Tecnologías y requisitos

- Next.js con App Router, TypeScript estricto, Tailwind CSS y ESLint.
- FastAPI, SQLAlchemy, Alembic y SQLite.
- Docker con Docker Compose y Git. Se requiere Docker Desktop iniciado (o Docker Engine con Compose).

## Inicio

Opcionalmente, copie `.env.example` a `.env` para modificar la configuración. Los valores predeterminados permiten iniciar sin ese archivo.

```bash
docker compose up --build
```

Abra [http://localhost:3000](http://localhost:3000). La API está en [http://localhost:8000](http://localhost:8000), su estado en [http://localhost:8000/api/health](http://localhost:8000/api/health) y Swagger en [http://localhost:8000/docs](http://localhost:8000/docs). El directorio de cada servicio se monta en el contenedor para recargar cambios durante el desarrollo.

## Configuración

| Variable | Valor predeterminado en Compose | Uso |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:////data/pos.db` | Archivo SQLite dentro del volumen persistente. |
| `CORS_ORIGINS` | `http://localhost:3000` | Orígenes permitidos, separados por comas. |
| `API_INTERNAL_URL` | `http://backend:8000` | URL de la API desde el servidor de Next.js. |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | URL accesible desde el navegador; ajustar para acceso remoto. |

Al cambiar el origen público, actualice también `CORS_ORIGINS`. Las variables `NEXT_PUBLIC_` son públicas y no deben contener secretos. Mantenga SQLite bajo `/data` para conservarlo en el volumen. El archivo `.env` no se versiona.

## Estructura

- `frontend/src/app`: páginas y estilos; `components`, `services`, `hooks` y `types`: componentes y módulos compartidos.
- `backend/app`: aplicación, conexión a la base de datos y carpetas para rutas, modelos, esquemas, servicios y configuración.
- `backend/migrations`: configuración y futuras revisiones de Alembic; `backend/tests`: pruebas.
- `docker-compose.yml`: servicios, red y volúmenes de desarrollo.

No hay modelos ni migraciones de negocio en esta fase. Al añadir modelos, impórtelos en `app.models` para que Alembic los detecte.

## Comandos útiles

```bash
docker compose logs -f
docker compose ps
docker compose exec backend pytest
docker compose exec backend alembic current
docker compose exec backend alembic revision --autogenerate -m "descripcion"
docker compose exec backend alembic upgrade head
docker compose exec frontend npm run lint
docker compose down
```

`docker compose down` conserva el volumen `sqlite_data`; `docker compose down -v` elimina los volúmenes y la base de datos. Si cambian dependencias del frontend, reconstruya y recree su volumen de `node_modules` para instalarlas de nuevo.

Para regenerar únicamente ese volumen sin borrar SQLite, detenga los servicios con `docker compose down`, busque el nombre exacto del volumen con `docker volume ls` y elimine solo el volumen del proyecto que termina en `_frontend_node_modules` mediante `docker volume rm NOMBRE_DEL_VOLUMEN`. Luego ejecute `docker compose up --build`.

Si la carpeta todavía no es un repositorio, ejecute `git init` en su raíz para comenzar a usar Git.
