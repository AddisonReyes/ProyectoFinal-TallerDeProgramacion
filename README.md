# Punto de venta

Sistema de punto de venta y facturación interna para un establecimiento. Incluye autenticación por roles, mantenimiento de usuarios y clientes, catálogo, inventario, ventas, historial y anulación de facturas, dashboard y reportes exportables. Los comprobantes son **internos y no fiscales**.

El navegador usa Next.js, React, TypeScript y Recharts; FastAPI y SQLAlchemy aplican las reglas de negocio sobre SQLite, Alembic gestiona el esquema y ReportLab genera PDF. Consulte la [arquitectura](docs/arquitectura.md).

| Requisito académico | Implementación |
| --- | --- |
| Login con usuario y contraseña | Autenticación y sesión revocable |
| Insertar registros | CRUD |
| Consultar registros | CRUD |
| Actualizar registros | CRUD |
| Eliminar registros | Eliminación lógica |
| Base de datos | SQLite |
| Reporte de datos capturados | Dashboard y reportes |

Documentación: [instalación y demo](docs/instalacion.md), [despliegue](docs/despliegue.md), [manual de usuario](docs/manual-de-usuario.md), [API](docs/api.md), [diccionario de datos](docs/diccionario-de-datos.md), [diagrama ER](docs/diagrama-er.md), [pruebas](docs/pruebas.md) y [respaldo y recuperación](docs/respaldo-y-recuperacion.md).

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
| `ESTABLISHMENT_NAME` | `Punto de venta` | Nombre comercial que se guarda en cada factura y aparece en su comprobante. |

Al cambiar el origen público, actualice también `CORS_ORIGINS`. Las variables `NEXT_PUBLIC_` son públicas y no deben contener secretos. Mantenga SQLite bajo `/data` para conservarlo en el volumen. El archivo `.env` no se versiona.

## Estructura

- `frontend/src/app`: páginas y estilos; `components`, `services`, `hooks` y `types`: componentes y módulos compartidos.
- `backend/app`: aplicación, conexión a la base de datos y carpetas para rutas, modelos, esquemas, servicios y configuración.
- `backend/migrations`: configuración y futuras revisiones de Alembic; `backend/tests`: pruebas.
- `docker-compose.yml`: servicios, red y volúmenes de desarrollo.

Los modelos y las migraciones incluyen usuarios, clientes, categorías, productos, inventario y facturas con sus detalles. Para aplicar el esquema después de iniciar los servicios, ejecute `docker compose exec backend alembic upgrade head`. No se crean usuarios automáticamente; una migración crea o identifica el cliente protegido `Consumidor final`. Al añadir modelos, impórtelos en `app.models` para que Alembic los detecte.

Las relaciones existentes restringen la eliminación de registros referenciados; utilice `is_active` para desactivar usuarios, clientes, categorías y productos. Al emitir una factura sus detalles guardan nombre, precio y tasa de impuesto independientes del producto. Los clientes, usuarios y categorías son obligatorios en sus respectivas relaciones.

Los precios de productos y los importes de facturas y detalles se almacenan en centavos enteros en sus columnas existentes; la API también recibe y devuelve centavos y la interfaz muestra pesos dominicanos. Las cantidades usan `Numeric(14, 3)` y las tasas `Numeric(5, 2)`; SQLite no impone precisión ni escala de `NUMERIC`, por lo que se validan en la aplicación y se calculan con `Decimal`. Las fechas se almacenan sin zona horaria; los valores generados por SQLite son UTC. `updated_at` se actualiza automáticamente mediante SQLAlchemy, pero no con SQL directo. Consulte el [diagrama entidad-relación](docs/diagrama-er.md).

## Autenticación y usuarios

Después de iniciar Compose y aplicar las migraciones, cree el primer administrador de forma interactiva (sin credenciales predeterminadas):

```bash
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.create_admin
```

Abra `/login`; después de iniciar sesión se mostrará `/dashboard`. La gestión de usuarios está en `/users` y requiere el rol administrador. El comando de creación inicial se niega a crear otro administrador si ya existe uno activo. Las contraseñas deben tener al menos 12 caracteres.

El layout de las rutas privadas incluye navegación adaptable, menú de usuario, cambio de contraseña y cierre de sesión. El cajero ve Inicio, Punto de venta, Clientes, Productos y Facturas; Categorías, Reportes y Usuarios se muestran solo al administrador.

## Clientes

La ruta `/customers` permite a administradores y cajeros consultar, registrar, editar, desactivar y reactivar clientes. El nombre es obligatorio; documento, teléfono, correo y dirección son opcionales. El documento debe contener 9 dígitos para RNC u 11 para cédula; se eliminan espacios y guiones y no se admiten duplicados, incluso entre clientes desactivados. Se valida el formato del correo. No se verifican dígitos de control ni se consulta un registro externo. Las facturas conservan su relación con clientes desactivados.

La migración crea el cliente protegido `Consumidor final` si no existe. Si encuentra exactamente un cliente con ese nombre, lo reutiliza y activa; si encuentra varios o documentos inválidos o duplicados después de normalizarlos, se detiene para que se revisen los registros existentes. Haga una copia de seguridad del volumen antes de migrar una base con datos, corrija los conflictos indicados y ejecute `docker compose exec backend alembic upgrade head`. La identificación especial impide desactivarlo o cambiar su nombre.

La API ofrece `GET /api/customers`, `GET /api/customers/{id}`, `POST /api/customers`, `PATCH /api/customers/{id}`, `DELETE /api/customers/{id}` y `PATCH /api/customers/{id}/activate`. El listado acepta `search`, `is_active`, `is_final_consumer`, `page`, `page_size`, `sort` (`name` o `created_at`) y `order` (`asc` o `desc`). Todas las rutas requieren sesión; las modificaciones requieren además origen autorizado y el encabezado CSRF descrito más abajo.

## Productos, categorías e inventario

Los administradores pueden crear, editar, desactivar y reactivar categorías y productos en `/categories` y `/products`. Los cajeros pueden consultar el catálogo y categorías mediante la API, pero las respuestas de productos omiten el precio de compra y el historial de movimientos requiere administrador. Todos los cambios requieren sesión de administrador, origen autorizado y CSRF. Una categoría activa es obligatoria al crear o cambiar un producto o reactivarlo; una categoría con productos activos no se puede desactivar. Los nombres de categoría se comparan sin distinguir mayúsculas y minúsculas, y los códigos de producto son únicos. Las bajas son lógicas y conservan las relaciones históricas.

Las rutas de categorías son `GET /api/categories`, `GET /api/categories/{id}`, `POST /api/categories`, `PATCH /api/categories/{id}`, `DELETE /api/categories/{id}` y `PATCH /api/categories/{id}/activate`. El listado acepta `search`, `is_active`, `page` y `page_size`.

Las rutas de productos son `GET /api/products`, `GET /api/products/{id}`, `POST /api/products`, `PATCH /api/products/{id}`, `DELETE /api/products/{id}` y `PATCH /api/products/{id}/activate`. El listado acepta `search`, `category_id`, `is_active`, `availability` (`out_of_stock`, `low_stock`, `available`), `low_stock`, `page`, `page_size`, `sort` (`name`, `price`, `stock`) y `order` (`asc`, `desc`). Agotado significa stock cero; stock bajo, un valor positivo menor o igual al mínimo; disponible, un valor superior al mínimo. Los precios `purchase_price` y `sale_price` son enteros en centavos: `1050` equivale a RD$ 10.50. Las cantidades y tasas admiten hasta tres y dos decimales, respectivamente. `PATCH /api/products/{id}` rechaza cambios directos al stock.

`POST /api/products/{id}/stock-adjustments` registra `movement_type` (`entry`, `exit` o `correction`), `quantity` y `reason`. Entrada y salida suman o restan una cantidad positiva; corrección sustituye el stock por la cantidad contada, que puede ser cero. El stock inicial positivo se registra al crear el producto. Cada operación bloquea la escritura en SQLite y guarda el stock y el movimiento en la misma transacción; `GET /api/products/{id}/stock-movements` consulta el historial paginado, que no admite edición ni eliminación. Los productos heredados conservan su stock, pero no se inventa un movimiento inicial ni un responsable para él.

La migración `20261223_04` convierte una sola vez los precios previos de productos en pesos a centavos y añade `inventory_movements`. Se detiene si existen categorías duplicadas sin distinguir mayúsculas o precios que no pueden representarse exactamente en centavos. Haga una copia de seguridad y corrija los datos señalados antes de ejecutar `docker compose exec backend alembic upgrade head`. Revertir esta migración elimina el historial de movimientos y convierte los precios de nuevo a pesos; respalde la base antes de hacerlo.

## Punto de venta y facturación

En `/pos`, el administrador o cajero selecciona un cliente activo —por defecto, `Consumidor final`— y agrega productos activos con existencias. El carrito consolida productos repetidos. La vista previa se calcula en el servidor usando el precio y la tasa vigentes, y caduca a los 10 minutos. Si cambian, el servidor rechaza la confirmación; vuelva a revisar y confirmar. El usuario puede elegir efectivo, tarjeta o transferencia. En efectivo debe indicar un monto suficiente y se registra la devuelta; los otros métodos no registran monto recibido ni datos bancarios.

La API usa `POST /api/invoices/preview`, `POST /api/invoices`, `GET /api/invoices/{id}` y `GET /api/invoices/{id}/pdf`. Las operaciones POST requieren origen autorizado y CSRF. Para emitir, envíe `Idempotency-Key` con una clave única de 16 a 128 caracteres y el `quote` de la vista previa junto con `customer_id`, `items` (`product_id`, `quantity`, `discount`), `payment_method` y `payment_received` cuando aplique. Los importes son centavos enteros. Repetir la misma solicitud con la misma clave devuelve la factura original; reutilizarla con otros datos produce conflicto. En la interfaz, una venta de resultado incierto se conserva en la sesión de la pestaña y se reintenta con la misma clave. No cierre esa pestaña antes de resolverla; el almacenamiento de sesión no sincroniza otras pestañas o dispositivos.

El servidor consolida líneas repetidas, calcula el bruto como precio unitario por cantidad y redondea al centavo más cercano con `ROUND_HALF_UP`. Resta el descuento en centavos, aplica la tasa al neto y vuelve a redondear el impuesto por línea. El subtotal suma los importes brutos; el total es subtotal menos descuentos más impuestos. Los precios se consideran antes de impuestos y no se aceptan precios ni totales del cliente.

La emisión valida cliente, productos y stock bajo un bloqueo de escritura de SQLite; registra factura, detalles y movimientos de salida vinculados, y descuenta inventario en una única transacción. Los números `FAC-000001`, etc. son internos, no comprobantes fiscales DGII. El PDF A4 se genera con las instantáneas guardadas del establecimiento, cliente (incluidos sus datos de contacto disponibles), cajero y líneas; es un comprobante interno no fiscal. Los cajeros solo pueden consultar o descargar sus propias facturas; los administradores pueden acceder a todas.

La migración `20261223_05` convierte los importes existentes de facturas y detalles de pesos a centavos, agrega datos de pago, instantáneas, clave de idempotencia, secuencia, versión de precio y relación de movimientos con facturas. La versión detecta también cambios de precio o impuesto que posteriormente se hayan revertido. Haga una copia de seguridad y aplíquela con `docker compose exec backend alembic upgrade head`; la migración se detiene si un importe previo no puede convertirse exactamente. En registros anteriores, los nombres del cliente y cajero se toman de los datos disponibles al migrar y el monto recibido y la devuelta anteriores no pueden recuperarse. Revertir la migración elimina estas nuevas referencias y datos; respalde la base antes de hacerlo.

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

## Historial y anulación de facturas

En `/invoices` se consultan las facturas con búsqueda por número, cliente o documento, filtros por fechas, estado y método de pago, orden y paginación. El administrador puede filtrar por ID de cajero y consultar todas las facturas; el cajero solo puede acceder a las propias. El detalle `/invoices/{id}` muestra las líneas, importes, pago y datos de anulación. Desde el historial y el detalle se puede descargar o imprimir el PDF; también se puede imprimir después de emitir una venta en `/pos`.

Solo un administrador puede anular una factura emitida, proporcionando un motivo. La operación reintegra el inventario en la misma transacción y no realiza reembolsos. La API ofrece `GET /api/invoices` con parámetros `search`, `date_from`, `date_to`, `status`, `payment_method`, `user_id`, `page`, `page_size`, `sort` y `order`; `GET /api/invoices/{id}`, `GET /api/invoices/{id}/pdf` y `POST /api/invoices/{id}/cancel`. La anulación requiere sesión de administrador, origen autorizado y CSRF. Las fechas del filtro y de la interfaz corresponden a República Dominicana.

## Dashboard y reportes

`/dashboard` muestra ventas, facturas vigentes, ticket promedio y anulaciones del período, junto con evolución diaria, cinco productos más vendidos, métodos de pago y últimas facturas. Los administradores ven todas las ventas; los cajeros solo ven las propias y disponen de accesos directos. Los clientes y productos activos y los productos activos con stock bajo o agotado reflejan el estado actual, independientemente del período.

El selector usa por defecto los últimos 30 días, incluidos hoy y el primer día, y ofrece hoy, ayer, siete días, mes actual, mes anterior y rango personalizado. Los extremos son inclusivos y se interpretan en `America/Santo_Domingo`. Una semana comienza el lunes. Los períodos sin ventas muestran valores cero o tablas vacías.

`/reports` está reservado a administradores y ofrece ventas agrupadas por día, semana o mes, productos, clientes, métodos de pago e inventario actual, incluidos productos inactivos. Seleccione el período y la agrupación y pulse CSV o PDF para exportar el informe visible; inventario siempre usa el estado actual. Los archivos incluyen período, fecha de generación y totales; el CSV incorpora BOM UTF-8 y protege las celdas de texto contra fórmulas. El PDF se pagina con ReportLab.

Las ventas y cantidades incluyen únicamente facturas selladas vigentes; las anuladas se cuentan por separado según su fecha de emisión. Los importes y precios de venta son históricos y se calculan en centavos. Ticket promedio = total facturado / facturas vigentes, redondeado al centavo; el neto de producto = total de sus líneas menos sus impuestos. Su participación divide ese neto entre el subtotal menos descuentos de todas las ventas vigentes del período. La participación de un método divide su total facturado entre el total facturado del período. Los porcentajes y promedios son cero si el denominador es cero. El valor de cada producto en inventario = existencias actuales × precio de compra actual, redondeado al centavo; no representa beneficios históricos.

## Datos ficticios para demostración

El seeder opcional `app.seed_initial` prepara un minimarket ficticio con un administrador, cinco cajeros, nueve categorías, 80 productos, 50 clientes y 600 facturas históricas, incluidas 30 anuladas. Genera 2.395 líneas de factura y al menos 2.755 movimientos, y deja productos disponibles, con stock bajo, agotados e inactivos. Los importes se expresan en DOP y las tasas de 0 % y 18 % son valores de demostración compatibles con el sistema; no constituyen asesoría fiscal.

Use exclusivamente una base SQLite migrada destinada a la demostración. Se permite el consumidor final y, opcionalmente, un único administrador activo existente; otros usuarios o datos comerciales hacen que el comando aborte. El administrador existente conserva sus credenciales. La ejecución pide confirmación y contraseñas nuevas por terminal sin eco, registra su versión al confirmar y no duplica los datos. Todas las escrituras se confirman juntas; un error las revierte. El modo de comprobación no escribe ni pide contraseñas. No se ejecuta al iniciar la aplicación.

Antes de actualizar o poblar la base, cree y verifique un respaldo independiente como se describe en [respaldo y recuperación](docs/respaldo-y-recuperacion.md). Para ejecución local se requiere Python 3.12; desde `backend`, cree un entorno virtual e instale las dependencias:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

En Windows active el entorno con `.venv\Scripts\Activate.ps1`. Configure `DATABASE_URL` con la ubicación de su base SQLite de demostración y `JWT_SECRET` con el secreto del backend. Con la base existente, ejecute desde `backend`:

```sh
alembic upgrade head
python -m app.seed_initial --dry-run
python -m app.seed_initial
```

Se requiere `DATABASE_URL` apuntando al archivo SQLite existente y `JWT_SECRET` configurado con al menos 32 bytes. El comando muestra los usuarios nuevos y solicita una contraseña independiente de 12 a 1024 caracteres para cada uno; el administrador nuevo, si hace falta, usa `demo.admin`. Los cajeros son `demo.maria`, `demo.carlos`, `demo.laura`, `demo.jose` y `demo.ana` (inactiva). La contraseña no aparece en el comando ni en los registros. Véase el [procedimiento para Railway](docs/despliegue.md#datos-ficticios-en-railway), incluidos el respaldo previo y la validación posterior.

Con Compose, use una terminal interactiva y ejecute `docker compose exec backend alembic upgrade head`, `docker compose exec backend python -m app.seed_initial --dry-run` y `docker compose exec backend python -m app.seed_initial`. Para verificar el backend, ejecute `python -m pytest` desde `backend`. La suite configura la conexión predeterminada en memoria y crea archivos temporales independientes para las pruebas con migraciones, aunque exista otra `DATABASE_URL` en el entorno.

La API ofrece `GET /api/dashboard` para el dashboard con alcance según el usuario. Los endpoints exclusivos de administrador son `GET /api/reports/summary`, `/sales`, `/top-products`, `/customers`, `/payment-methods`, `/inventory` y `/export` bajo `/api/reports`. Los informes de ventas aceptan `date_from` y `date_to` en formato ISO; `/sales` acepta `group=day|week|month`. Para exportar, indique `kind=sales|top-products|customers|payment-methods|inventory` y `format=csv|pdf`, además de los mismos filtros. Inventario no depende de fechas.
