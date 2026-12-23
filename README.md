# Punto de venta

Base de desarrollo para un sistema de punto de venta y facturación, con autenticación, mantenimiento de usuarios y navegación para los módulos futuros.

## Tecnologías y requisitos

- Next.js con App Router, TypeScript estricto, Tailwind CSS y ESLint.
- FastAPI, SQLAlchemy, Alembic y SQLite.
- Docker con Docker Compose y Git. Se requiere Docker Desktop iniciado (o Docker Engine con Compose).

## Inicio

Copie `.env.example` a `.env` y configure `JWT_SECRET` con un valor aleatorio exclusivo de al menos 32 bytes antes de iniciar. Por ejemplo, genere uno con `python -c "import secrets; print(secrets.token_urlsafe(48))"` en una máquina con Python y colóquelo en `.env`. No comparta ni versione esa clave.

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
| `JWT_SECRET` | Sin valor; obligatorio | Clave aleatoria de al menos 32 bytes para firmar sesiones. Cambiarla invalida todas las sesiones. |
| `JWT_EXPIRE_MINUTES` | `60` | Duración de la sesión en minutos, entero positivo. |
| `COOKIE_SECURE` | `false` | Usar `true` con HTTPS en producción. |

Al cambiar el origen público, actualice también `CORS_ORIGINS`. Las variables `NEXT_PUBLIC_` son públicas y no deben contener secretos. Mantenga SQLite bajo `/data` para conservarlo en el volumen. El archivo `.env` no se versiona.

## Estructura

- `frontend/src/app`: páginas y estilos; `components`, `services`, `hooks` y `types`: componentes y módulos compartidos.
- `backend/app`: aplicación, conexión a la base de datos y carpetas para rutas, modelos, esquemas, servicios y configuración.
- `backend/migrations`: configuración y futuras revisiones de Alembic; `backend/tests`: pruebas.
- `docker-compose.yml`: servicios, red y volúmenes de desarrollo.

Los modelos y la migración inicial incluyen usuarios, clientes, categorías, productos y facturas con sus detalles. Para aplicar el esquema después de iniciar los servicios, ejecute `docker compose exec backend alembic upgrade head`. No se crean usuarios ni datos iniciales automáticamente. Al añadir modelos, impórtelos en `app.models` para que Alembic los detecte.

Las relaciones existentes restringen la eliminación de registros referenciados; utilice `is_active` para desactivar usuarios, clientes, categorías y productos. Los detalles guardan nombre, precio y tasa de impuesto independientes del producto; la futura lógica de facturación deberá copiarlos al emitir la factura. Los clientes, usuarios y categorías son obligatorios en sus respectivas relaciones.

Los importes usan `Numeric(14, 2)`, las cantidades `Numeric(14, 3)` y las tasas `Numeric(5, 2)`; SQLite no impone precisión ni escala de `NUMERIC`, por lo que la futura capa de aplicación debe validar escala y efectuar cálculos y redondeos con `Decimal`. Las fechas se almacenan sin zona horaria; los valores generados por SQLite son UTC. `updated_at` se actualiza automáticamente mediante SQLAlchemy, pero no con SQL directo. La base valida rangos y referencias, no calcula totales ni impide editar manualmente detalles históricos.

## Autenticación y usuarios

Después de iniciar Compose y aplicar las migraciones, cree el primer administrador de forma interactiva (sin credenciales predeterminadas):

```bash
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.create_admin
```

Abra `/login`; después de iniciar sesión se mostrará `/dashboard`. La gestión de usuarios está en `/users` y requiere el rol administrador. El comando de creación inicial se niega a crear otro administrador si ya existe uno activo. Las contraseñas deben tener al menos 12 caracteres.

El layout de las rutas privadas incluye navegación adaptable, menú de usuario, cambio de contraseña y cierre de sesión. El cajero ve Inicio, Punto de venta, Clientes, Productos y Facturas; Categorías, Reportes y Usuarios se muestran solo al administrador. Los módulos distintos de Usuarios y Clientes son páginas pendientes y no implementan operaciones de negocio. El backend sigue siendo responsable de autorizar cada operación cuando se implementen esos módulos.

## Clientes

La ruta `/customers` permite a administradores y cajeros consultar, registrar, editar, desactivar y reactivar clientes. El nombre es obligatorio; documento, teléfono, correo y dirección son opcionales. El documento debe contener 9 dígitos para RNC u 11 para cédula; se eliminan espacios y guiones y no se admiten duplicados, incluso entre clientes desactivados. Se valida el formato del correo. No se verifican dígitos de control ni se consulta un registro externo. Las facturas conservan su relación con clientes desactivados.

La migración crea el cliente protegido `Consumidor final` si no existe. Si encuentra exactamente un cliente con ese nombre, lo reutiliza y activa; si encuentra varios o documentos inválidos o duplicados después de normalizarlos, se detiene para que se revisen los registros existentes. Haga una copia de seguridad del volumen antes de migrar una base con datos, corrija los conflictos indicados y ejecute `docker compose exec backend alembic upgrade head`. La identificación especial impide desactivarlo o cambiar su nombre.

La API ofrece `GET /api/customers`, `GET /api/customers/{id}`, `POST /api/customers`, `PATCH /api/customers/{id}`, `DELETE /api/customers/{id}` y `PATCH /api/customers/{id}/activate`. El listado acepta `search`, `is_active`, `page`, `page_size`, `sort` (`name` o `created_at`) y `order` (`asc` o `desc`). Todas las rutas requieren sesión; las modificaciones requieren además origen autorizado y el encabezado CSRF descrito más abajo.

La API usa `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` y `POST /api/auth/change-password`. El mantenimiento usa `GET /api/users`, `GET /api/users/{id}`, `POST /api/users`, `PATCH /api/users/{id}` y `DELETE /api/users/{id}`. La lista admite `search`, `role`, `is_active`, `page` y `page_size`. Todas las operaciones de usuarios requieren administrador; el cajero no puede acceder a ellas. Los demás permisos de negocio se aplicarán cuando existan esos módulos.

El JWT se guarda en una cookie HttpOnly y SameSite=Lax. El cliente obtiene el token CSRF en la respuesta de login o de `/me`, lo conserva en memoria y lo envía en `X-CSRF-Token` para las operaciones autenticadas que modifican datos. Todas las solicitudes API que modifican datos, incluido el login, deben enviar un encabezado `Origin` presente en `CORS_ORIGINS`; por ello los clientes no navegadores también deben proporcionarlo. El cierre de sesión revoca la sesión en SQLite. Cambiar contraseña, rol o estado revoca todas las sesiones del usuario. Se prohíbe la autodesactivación y la pérdida del último administrador activo.

El límite de login es de cinco intentos por IP de conexión por minuto, en memoria de cada proceso. Para despliegues con varios procesos o detrás de un proxy se necesita un limitador compartido en el proxy o un almacén común; no se confía en cabeceras de IP reenviadas. Use HTTPS y `COOKIE_SECURE=true` en producción, configure únicamente orígenes confiables y mantenga frontend y API en el mismo sitio para que SameSite=Lax permita la cookie. Las sesiones caducadas permanecen en la tabla hasta que se eliminen o se revoquen las sesiones del usuario.

Para ejecutar las pruebas con una base independiente:

```bash
docker compose exec backend pytest
```

## Comandos útiles

```bash
docker compose logs -f
docker compose ps
docker compose exec backend pytest
docker compose exec backend alembic current
docker compose exec backend alembic revision --autogenerate -m "descripcion"
docker compose exec backend alembic upgrade head
docker compose exec frontend npm run lint
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
docker compose down
```

`docker compose down` conserva el volumen `sqlite_data`; `docker compose down -v` elimina los volúmenes y la base de datos. Al iniciar el frontend, Docker compara el archivo de bloqueo con el volumen de dependencias e instala los paquetes si cambió.

Para regenerar únicamente ese volumen sin borrar SQLite, detenga los servicios con `docker compose down`, busque el nombre exacto del volumen con `docker volume ls` y elimine solo el volumen del proyecto que termina en `_frontend_node_modules` mediante `docker volume rm NOMBRE_DEL_VOLUMEN`. Luego ejecute `docker compose up --build`.

Si la carpeta todavía no es un repositorio, ejecute `git init` en su raíz para comenzar a usar Git.
