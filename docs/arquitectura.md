# Arquitectura

Sistema de punto de venta interno para un establecimiento. El navegador usa Next.js, React, TypeScript, Tailwind y Recharts; FastAPI valida solicitudes y permisos, SQLAlchemy consulta SQLite, Alembic migra el esquema y ReportLab genera PDF.

```mermaid
flowchart LR
  B[Navegador] -->|HTTPS| F[Next.js]
  B -->|HTTPS, cookie y CSRF| A[FastAPI]
  A --> D[(SQLite persistente)]
  A --> P[ReportLab: PDF]
  M[Alembic] --> D
```

El frontend no decide la autorización: la API comprueba la sesión, rol y propietario. Los POST, PATCH y DELETE requieren Origin permitido; las operaciones autenticadas de escritura también requieren CSRF. Las contraseñas usan Argon2 y el JWT se guarda en cookie HttpOnly. El cierre y los cambios de rol, estado o contraseña revocan sesiones.

Las cantidades usan Decimal y los importes son centavos. Las ventas y anulaciones bloquean la escritura SQLite y registran factura y movimientos en una transacción. Las claves de idempotencia previenen la duplicación de una venta reintentada. Los comprobantes son internos y **no fiscales**.

SQLite está pensado para un único servidor y volumen local; no es una configuración distribuida. Véanse [despliegue](despliegue.md), [API](api.md) y [ER](diagrama-er.md).
