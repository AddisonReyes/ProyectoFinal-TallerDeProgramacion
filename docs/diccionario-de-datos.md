# Diccionario de datos

El [diagrama ER](diagrama-er.md) enumera campos y relaciones. Los campos `created_at` y `updated_at` de entidades principales son UTC; las fechas de facturas se presentan en America/Santo_Domingo.

| Tabla | Claves y función |
| --- | --- |
| users | `id`, `username` único, nombre, rol, hash Argon2, estado y versión de sesión. |
| auth_sessions | ID de sesión, usuario y vencimiento; permite revocación. |
| customers | Nombre, documento opcional único, contacto, estado y marca del único consumidor final. |
| categories | Nombre y clave normalizada únicos, descripción y estado. |
| products | Código único, categoría, precios de compra y venta en centavos, stock, mínimo, impuesto, versión y estado. |
| inventory_movements | Producto, responsable, factura opcional, tipo, cantidad, stock anterior y posterior, motivo y fecha. |
| invoices | Número único, cliente, cajero, fecha UTC, importes en centavos, pago, estado, anulación e instantáneas históricas; clave de idempotencia única cuando existe. |
| invoice_details | Factura y producto, nombre histórico, cantidad, precio, descuento, impuesto y total históricos. |
| invoice_sequence | Secuencia de números internos. |

Las cantidades admiten tres decimales y las tasas dos. Las claves foráneas restringen borrar registros usados por el historial. La lógica valida precisión y no negatividad: SQLite no aplica por sí solo la precisión declarada de NUMERIC. Las migraciones incluyen restricciones y protecciones del historial; véanse `backend/migrations/versions`.
