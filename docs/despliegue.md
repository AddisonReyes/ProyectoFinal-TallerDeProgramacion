# Preparación de producción con Compose

`docker-compose.prod.yml` es independiente del archivo de desarrollo. Usa imágenes multi-stage, procesos sin root, volumen `production_data`, healthchecks y reinicio; el servicio puntual `init-data` ajusta únicamente los permisos de ese volumen. `migrate` ejecuta Alembic antes de iniciar la API. No se montan fuentes del host.

1. Copie `.env.production.example` a `.env.production`; configure un secreto aleatorio exclusivo de al menos 32 bytes, `CORS_ORIGINS` y `NEXT_PUBLIC_API_URL` HTTPS reales. El valor público se incorpora al frontend durante la compilación; reconstruya al cambiarlo.
2. Configure un proxy HTTPS con certificados válidos para los puertos locales 3000 y 8000. Los puertos de aplicación solo escuchan en 127.0.0.1. Use orígenes del mismo sitio, por ejemplo `pos.example.com` y `api.example.com`, para la cookie SameSite=Lax. La cookie de producción exige HTTPS. Como alternativa al proxy propio, el archivo opcional `docker-compose.proxy.yml` incorpora Caddy con TLS automático: defina `PUBLIC_APP_DOMAIN` y `PUBLIC_API_DOMAIN`, apunte ambos DNS al servidor y permita los puertos 80 y 443.
3. Antes de actualizar una instalación con datos, cree y verifique un respaldo. Programe una ventana de mantenimiento; las migraciones alteran la base antes del arranque. No ejecute varias instancias de migración simultáneas.
4. Ejecute:
```sh
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build
docker compose --env-file .env.production -f docker-compose.prod.yml exec backend python -m app.create_admin
docker compose --env-file .env.production -f docker-compose.prod.yml ps
```
Cree el administrador solo en la instalación inicial. Para iniciar también el proxy opcional, agregue `-f docker-compose.proxy.yml` después de `-f docker-compose.prod.yml` en cada comando Compose; esto publica los puertos 80 y 443. La emisión de certificados requiere DNS y acceso público y no se ha verificado en esta auditoría. No use `down -v` ni comparta el volumen de desarrollo o los volúmenes de certificados. Configure limitación de solicitudes en el proxy: el límite de login de la aplicación es por IP directa y por proceso. Revise los [respaldos](respaldo-y-recuperacion.md) antes de operar.

## Railway: backend FastAPI con SQLite

Configure un servicio desde este repositorio con **Root Directory** `/backend` y `RAILWAY_DOCKERFILE_PATH=Dockerfile.prod`. No sustituya el comando de inicio del Dockerfile. Configure un volumen persistente montado exactamente en `/data` y un único proceso o réplica para SQLite.

| Variable de Railway | Valor |
| --- | --- |
| `DATABASE_URL` | `sqlite:////data/pos.db` |
| `RAILWAY_MIGRATE_ON_START` | `1`; activa el mismo arranque cuando se prueba fuera de Railway |
| `RAILWAY_RUN_UID` | `0`, para preparar el volumen montado por Railway |
| `JWT_SECRET` | Secreto aleatorio exclusivo de al menos 32 bytes |
| `CORS_ORIGINS` | Origen HTTPS exacto del frontend, por ejemplo `https://pos.example.com` |
| `COOKIE_SECURE` | `true` |
| `JWT_EXPIRE_MINUTES` | Opcional; por defecto `60` |
| `ESTABLISHMENT_NAME` | Opcional; nombre del establecimiento |
| `PORT` | Proporcionado por Railway; no es necesario fijarlo manualmente |

El volumen se monta al iniciar, no durante pre-deploy. El entrypoint reconoce `RAILWAY_ENVIRONMENT`, proporcionado por Railway, y aplica migraciones en cada arranque; también puede habilitarse fuera de Railway mediante `RAILWAY_MIGRATE_ON_START=1`. Comprueba que `/data` sea un punto de montaje y que la URL corresponda a `/data/pos.db`; si falta el volumen, detiene el arranque. Con UID 0 cambia el propietario del directorio y de los archivos SQLite conocidos al UID/GID 10001, ajusta el directorio a modo 700 y abandona root antes de ejecutar Alembic y Uvicorn. No cambia recursivamente otros archivos. Configure `RAILWAY_RUN_UID=0` para que Railway pueda preparar el volumen; los procesos de aplicación y migración funcionan luego sin privilegios. Si el volumen ya permite escribir al UID 10001, también puede ejecutarse sin root. En cualquier otro caso el servicio falla sin iniciar.

Antes de cada actualización respalde la base con la API de backup SQLite y verifique la copia; una migración fallida impide el inicio y no sustituye un plan de restauración. No comparta el volumen entre instancias ni inicie migraciones concurrentes. Railway puede interrumpir brevemente el servicio durante un despliegue con volumen. Configure el healthcheck `/api/health` y el dominio HTTPS público del servicio. La [documentación de volúmenes de Railway](https://docs.railway.com/volumes) explica el montaje y sus permisos; la [selección del Dockerfile](https://docs.railway.com/builds/dockerfiles) describe `RAILWAY_DOCKERFILE_PATH`.

La primera instalación no crea credenciales. Desde una consola autorizada del servicio, ejecute una sola vez `python -m app.create_admin` como usuario `app`; por ejemplo, si la consola se abre como root: `su -s /bin/sh app -c '/opt/venv/bin/python -m app.create_admin'`. No almacene la contraseña en variables de entorno, archivos versionados ni comandos de CI.

### Datos ficticios en Railway

Utilice una base de demostración con volumen persistente, nunca una base que contenga operaciones reales. El seeder requiere el esquema actualizado, `DATABASE_URL=sqlite:////data/pos.db` y el `JWT_SECRET` existente del servicio. La migración `20261224_07` crea el registro de versiones; el arranque de Railway aplica las migraciones, por lo que debe respaldar **antes de desplegar** esta versión. La carga es explícita y no se ejecuta en el arranque. Reserve una ventana de mantenimiento y espacio libre para SQLite: la carga mantiene un bloqueo de escritura durante toda la transacción.

1. Vincule el proyecto, entorno y servicio correctos con la CLI de Railway e inicie una consola interactiva en el contenedor en ejecución ([Railway SSH](https://docs.railway.com/cli/ssh)):

   ```sh
   railway ssh
   ```

   Compruebe con `id -u` que la consola usa el usuario de aplicación 10001. Si abre como root, ejecute `su -s /bin/sh app` para pasar a ese usuario. Los comandos siguientes se ejecutan como `app`, sin privilegios de root:

   ```sh
   cd /app
   /opt/venv/bin/python -m app.sqlite_backup backup /data/pos.db /data/backup-pre-seeder.db
   /opt/venv/bin/python -m app.sqlite_backup verify /data/backup-pre-seeder.db
   ```

   El backup no sobrescribe un archivo existente: escoja otro nombre si ya existe. Desde otra terminal local, descargue la copia fuera del volumen y guárdela en un lugar protegido; seleccione el mismo servicio y volumen cuando la CLI lo solicite:

   ```sh
   railway volume files download /backup-pre-seeder.db ./backup-pre-seeder.db
   ```

   Compruebe también la copia descargada con `python -m app.sqlite_backup verify backup-pre-seeder.db` desde un entorno con el backend. Consulte [respaldo y recuperación](respaldo-y-recuperacion.md) antes de restaurar: detener todas las conexiones y confirmar el destino son requisitos para una restauración.

2. Despliegue la versión que incluye esta migración y el seeder. Confirme que el servicio arrancó y que la migración se aplicó. En una consola interactiva del servicio correcto, como `app` y desde `/app`, ejecute:

   ```sh
   /opt/venv/bin/alembic current
   /opt/venv/bin/python -m app.seed_initial --dry-run
   /opt/venv/bin/python -m app.seed_initial
   ```

   Debe mostrarse `20261224_07` como revisión actual. Revise el plan y escriba `SEMBRAR` solo en la ejecución real. Introduzca y confirme individualmente las contraseñas solicitadas en la terminal; no use pipes, argumentos, variables de entorno ni registros para ellas. Si ya existe un administrador activo se reutiliza sin cambiar su contraseña; si no, se crea `demo.admin`. La comprobación rechaza usuarios adicionales y cualquier categoría, producto, cliente registrado, factura o movimiento comercial preexistente. La comprobación se repite bajo el bloqueo de escritura para evitar carreras.

3. Compruebe en el resumen que hay nueve categorías, 80 productos, 50 clientes registrados, 600 facturas, 30 anuladas, 2.395 detalles y al menos 2.755 movimientos. Inicie sesión como administrador y revise dashboard, filtros de fechas, inventario, facturas anuladas, comprobantes y exportaciones CSV/PDF. Pruebe el acceso de un cajero activo y confirme que `demo.ana` está inactiva. Repetir el comando informa que la versión ya se ejecutó sin duplicar datos.

Si hay un error, la transacción completa se revierte, incluida la secuencia de facturas y la marca de versión. Corrija la causa y repita primero `--dry-run`; no elimine registros ni el volumen para forzar la ejecución. Una interrupción después de confirmar puede dejar el resultado ya guardado: vuelva a ejecutar el comando para consultar la marca de versión. Las ventas, anulaciones y movimientos son ficticios; las tasas fiscales son valores de demostración. El historial simulado puede ser anterior a la creación del consumidor final o del administrador preexistente, cuyas fechas y credenciales se conservan intactas.

## Vercel: frontend Next.js y proxy

Configure el proyecto con **Root Directory** `frontend` y el framework Next.js. Defina estas variables para cada entorno de Vercel:

| Variable de Vercel | Valor |
| --- | --- |
| `NEXT_PUBLIC_USE_API_PROXY` | `true` |
| `API_PROXY_TARGET` | Origen HTTPS de Railway, por ejemplo `https://servicio.up.railway.app`, sin ruta ni barra final obligatoria |

Ambas variables se utilizan en la compilación; vuelva a compilar al cambiarlas. `API_PROXY_TARGET` no es una credencial: su origen aparece en la configuración de rutas generada. No configure secretos como variables `NEXT_PUBLIC_*`. El navegador llama a `/api/*` en el dominio Vercel y el rewrite reenvía el método, consulta, cuerpo y cabeceras al backend. La cookie `pos_session` se establece para el host visible de Vercel, con HttpOnly, Secure y SameSite=Lax; la aplicación envía el CSRF obtenido en login o `/me`. El backend devuelve `Cache-Control: private, no-store, max-age=0` también para errores y descargas. No active caché de rewrites ni añada cabeceras CDN que la contradigan. Consulte la [configuración del directorio raíz en Vercel](https://vercel.com/docs/builds/configure-a-build) y las [cabeceras de caché](https://vercel.com/docs/caching/cache-control-headers).

Agregue a `CORS_ORIGINS` el origen HTTPS exacto de cada frontend autorizado; no use `*` ni patrones de preview. Cada dominio preview que necesite iniciar sesión requiere estar permitido explícitamente y debe usar un entorno de backend y base de datos adecuados. El backend Railway sigue siendo accesible directamente: mantenga las verificaciones de sesión, Origin y CSRF y restrinja su acceso a nivel de red cuando sea posible.

### Limitación de intentos y proxies

Uvicorn arranca con `--no-proxy-headers`, y la aplicación no confía en `X-Forwarded-For` ni en cabeceras que pueda enviar un cliente. Por ello el limitador existente cuenta cinco intentos por minuto por IP del **proxy inmediato**, no necesariamente por usuario final. Varios usuarios pueden compartir el límite detrás de Railway/Vercel; además el contador es en memoria y se reinicia con el proceso. Configure una política adicional de rate limiting en el firewall de Vercel y proteja también la URL directa de Railway; el control en Vercel no cubre peticiones que la omiten. No confíe en una cabecera de IP sin una cadena de proxies autenticada y restricciones de acceso verificadas.

### Validación después de autorizar el despliegue

Desde el dominio HTTPS de Vercel, compruebe login, recarga, cierre de sesión, ventas, PDF y CSV. En la red del navegador verifique `Origin`, `Cookie`, `Set-Cookie`, `X-CSRF-Token` y `Cache-Control`, incluyendo respuestas 401/403. Intente una escritura sin CSRF y otra con un Origin no autorizado: deben rechazarse. Confirme que una sesión cerrada no se pueda reutilizar y que las respuestas privadas no se sirvan desde caché. Los rewrites y cabeceras se prueban localmente en este repositorio, pero su comportamiento real en Railway y Vercel requiere una comprobación tras el despliegue autorizado.
