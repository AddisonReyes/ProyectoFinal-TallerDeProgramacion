# Pruebas

```sh
docker compose exec backend pytest -v
docker compose exec frontend npm run lint
docker compose exec frontend npm run typecheck
docker compose run --rm --no-deps --volume pos-build-next:/app/.next frontend npm run build
```

Las pruebas de backend usan bases SQLite temporales migradas y cubren autenticación, permisos, CRUD, inventario, idempotencia, concurrencia, ventas, anulación, reportes, exportaciones, seed, respaldo y restauración. `test_delivery.py` comprueba un flujo integral mediante la API. La compilación de producción aislada también se ejecuta en la etapa build de `frontend/Dockerfile.prod`. CI ejecuta backend, lint, tipos y build, sin desplegar.

Playwright en `frontend/e2e` crea registros y anula una venta: úselo **solo** en una instalación aislada y con credenciales de prueba. Configure `E2E_ISOLATED=1`, `E2E_BASE_URL`, `E2E_API_URL`, `E2E_ADMIN_USER` y `E2E_ADMIN_PASSWORD`; instale el navegador con `npx playwright install chromium` o indique `E2E_BROWSER_PATH` y ejecute `npm run test:e2e` desde `frontend`. Las pruebas de esta auditoría cubrieron venta, PDF, anulación, exportación, navegación y menú móvil en Chrome; no validaron la impresión física ni todas las combinaciones de pantalla y navegador.

En la auditoría del 23 de diciembre de 2026, `npm audit` no informó vulnerabilidades. `pip-audit -r requirements.txt` informó CVE-2026-137940 para Pillow 13.0.0 (dependencia de ReportLab), sin versión corregida indicada por la herramienta; debe reevaluarse antes de exponer el sistema públicamente. Las dependencias transitivas Python no están fijadas mediante un lockfile y deben revisarse en cada compilación. La revisión de TLS público y certificados no se ejecutó.

Resultados observados en esa sesión: 37 pruebas de backend aprobadas con una advertencia de deprecación del cliente de pruebas, ESLint y TypeScript aprobados, compilación de producción en Docker aprobada y 2 pruebas Playwright aprobadas con Chrome. La inicialización y migración de una base vacía, una copia temporal de una base de prueba con datos, el seed repetido, el backup y la restauración se probaron en recursos aislados. Las tres facturas de prueba existentes antes de recrear los contenedores de producción aislados seguían presentes después. El archivo de base localizado en el volumen de desarrollo estaba vacío; no se pudo comprobar la migración de una base real con datos.
