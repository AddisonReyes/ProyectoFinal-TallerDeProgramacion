import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.routers.health import router as health_router
from app.routers.auth import router as auth_router
from app.routers.users import router as users_router
from app.routers.customers import router as customers_router
from app.routers.categories import router as categories_router
from app.routers.products import router as products_router
from app.routers.invoices import router as invoices_router
from app.routers.reports import router as reports_router, dashboard_router
from app.core.security import secret


@asynccontextmanager
async def lifespan(_app: FastAPI):
    secret()
    yield


app = FastAPI(title="Punto de venta API", lifespan=lifespan)
origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if origin.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def unhandled_error(request: Request, _exc: Exception):
    headers = {"Cache-Control": "private, no-store, max-age=0"} if request.url.path.startswith("/api/") else None
    return JSONResponse(status_code=500, content={"detail": "Error interno del servidor"}, headers=headers)


@app.middleware("http")
async def check_origin(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path.startswith("/api/"):
        if request.headers.get("origin") not in origins:
            response = JSONResponse(status_code=403, content={"detail": "Origen no autorizado"})
        else:
            response = await call_next(request)
    else:
        response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "private, no-store, max-age=0"
        for name in ("CDN-Cache-Control", "Vercel-CDN-Cache-Control"):
            if name in response.headers:
                del response.headers[name]
    return response


app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
app.include_router(users_router, prefix="/api/users", tags=["users"])
app.include_router(customers_router, prefix="/api/customers", tags=["customers"])
app.include_router(categories_router, prefix="/api/categories", tags=["categories"])
app.include_router(products_router, prefix="/api/products", tags=["products"])
app.include_router(invoices_router, prefix="/api/invoices", tags=["invoices"])
app.include_router(reports_router, prefix="/api/reports", tags=["reports"])
app.include_router(dashboard_router, prefix="/api/dashboard", tags=["dashboard"])
