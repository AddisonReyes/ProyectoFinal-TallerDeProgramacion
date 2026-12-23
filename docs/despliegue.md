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
