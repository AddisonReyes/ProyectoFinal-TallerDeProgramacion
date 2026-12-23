# API y permisos

La documentación interactiva completa y esquemas están en `/docs` de FastAPI. Todas las rutas usan el prefijo `/api`. Los cambios requieren `Origin` autorizado; tras login, envíe el token CSRF de la respuesta como `X-CSRF-Token` junto con la cookie de sesión.

| Recurso | Métodos y rutas | Permisos |
| --- | --- | --- |
| Salud | GET /health | Público |
| Sesión | POST /auth/login, POST /auth/logout, GET /auth/me, POST /auth/change-password | Login público; demás con sesión, escrituras con CSRF |
| Usuarios | GET/POST /users, GET/PATCH/DELETE /users/{id} | Administrador |
| Clientes | GET/POST /customers, GET/PATCH/DELETE /customers/{id}, PATCH /customers/{id}/activate | Ambos roles |
| Categorías | GET /categories y /categories/{id}; POST /categories; PATCH/DELETE /categories/{id}; PATCH /categories/{id}/activate | Lectura para ambos; cambios para administrador |
| Productos | GET /products y /products/{id}; POST /products; PATCH/DELETE /products/{id}; PATCH /products/{id}/activate | Lectura para ambos; cambios y costo para administrador |
| Inventario | POST /products/{id}/stock-adjustments, GET /products/{id}/stock-movements | Administrador |
| Facturación | POST /invoices/preview, POST /invoices, GET /invoices, /invoices/{id}, /invoices/{id}/pdf | Ambos; cajero solo consulta sus facturas |
| Anulación | POST /invoices/{id}/cancel | Administrador |
| Dashboard | GET /dashboard | Ambos; ventas propias para cajero |
| Reportes | GET /reports/summary, /sales, /top-products, /customers, /payment-methods, /inventory, /export | Administrador |

La emisión exige `Idempotency-Key` y la cotización devuelta por preview. No envíe importes calculados por el cliente. El PDF es interno, no fiscal. Fechas de filtros: `date_from` y `date_to` inclusivas en República Dominicana; ventas acepta `group=day|week|month`. Exportación requiere `kind` y `format=csv|pdf`. Respuestas: 401 sesión inválida, 403 permiso/origen/CSRF, 404 inexistente, 409 conflicto y 422 validación.
