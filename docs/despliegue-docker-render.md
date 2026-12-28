# Despliegue con Docker en Render y Neon

Fecha de actualización: 27/12/2026.

Esta guía describe el despliegue de RealTimeChat en capa gratuita utilizando dos Web Services independientes basados en Docker en Render (0.1 CPU y 512 MB de RAM cada uno) y una base de datos PostgreSQL en Neon (100 CU-horas mensuales, escalado automático de 0.25 a 2 CU y apagado tras 5 minutos de inactividad). Todas las variables de entorno se definen en el panel de Render; ningún archivo `.env` ingresa en las imágenes Docker.

## Arquitectura de despliegue

| Componente | Plataforma | Carpeta del repositorio | Puerto por defecto | Usuario de ejecución |
| --- | --- | --- | --- | --- |
| Base de datos | Neon Free (PostgreSQL) | No aplica | 5432 (TLS) | Gestionado por Neon |
| Backend (FastAPI + Uvicorn) | Render Web Service (Docker) | `backend` | `PORT` (default `8000`) | `10001:10001` (`appuser`) |
| Frontend (React + Nginx) | Render Web Service (Docker) | `frontend` | `PORT` (default `8080`) | `101` (`nginx`) |

## Paso 1: configurar PostgreSQL en Neon

1. Crear un proyecto y una base de datos en Neon en el plan Free.
2. En el panel de conexión de Neon, obtener las dos cadenas de conexión disponibles:
   - **Pooled connection** (con `-pooler` en el host): se utiliza en `DATABASE_URL` para el tráfico de la aplicación.
   - **Direct connection** (sin `-pooler` en el host): se utiliza en `DATABASE_MIGRATION_URL` para las migraciones de Alembic.
3. Adaptar ambas URLs al driver `asyncpg` de SQLAlchemy:
   - Reemplazar el prefijo `postgresql://` por `postgresql+asyncpg://`.
   - Mantener `?ssl=require` al final de la URL (si Neon agrega `sslmode=require` y `channel_binding=require`, reemplazar por `ssl=require` para compatibilidad con `asyncpg`).

Ejemplo de formato:

```text
DATABASE_URL=postgresql+asyncpg://<usuario>:<password>@<host>-pooler.<region>.aws.neon.tech/<db>?ssl=require
DATABASE_MIGRATION_URL=postgresql+asyncpg://<usuario>:<password>@<host>.<region>.aws.neon.tech/<db>?ssl=require
```

## Paso 2: desplegar el backend en Render

1. En Render, seleccionar **New + -> Web Service** y conectar el repositorio de GitHub.
2. Configurar los parámetros del servicio:
   - **Name**: `realtimechat-backend`
   - **Root Directory**: `backend`
   - **Language**: `Docker`
   - **Instance Type**: `Free`
   - **Branch**: la rama de despliegue correspondiente.
3. Definir las siguientes variables de entorno en la pestaña **Environment**:

| Variable | Valor recomendado | Notas |
| --- | --- | --- |
| `APP_ENV` | `production` | Exige `https://` en URLs de frontend y CORS y deshabilita `/docs`. |
| `DATABASE_URL` | `postgresql+asyncpg://...-pooler...?ssl=require` | Cadena pooled de Neon. |
| `DATABASE_MIGRATION_URL` | `postgresql+asyncpg://...?ssl=require` | Cadena directa (unpooled) de Neon para Alembic. |
| `JWT_SECRET_KEY` | Cadena aleatoria (>= 32 caracteres) | No puede comenzar con `replace-with-`. |
| `CORS_ALLOWED_ORIGINS` | `https://<frontend-url>.onrender.com` | Inicialmente puede ser un valor `https://` temporal hasta obtener la URL del frontend en el paso 3. |
| `FRONTEND_BASE_URL` | `https://<frontend-url>.onrender.com` | Sin barra final. Actualizar en el paso 4. |
| `SESSION_INACTIVITY_DAYS` | `30` | Entero mayor o igual a 1. |
| `EMAIL_PROVIDER` | `brevo` | Valor obligatorio cuando `APP_ENV` no es `test`. |
| `BREVO_API_KEY` | API key de Brevo | Obligatoria cuando `APP_ENV` no es `test`. |
| `EMAIL_FROM_ADDRESS` | Dirección verificada en Brevo | Obligatoria cuando `APP_ENV` no es `test`. |
| `EMAIL_FROM_NAME` | `RealTimeChat` | Nombre visible del remitente. |
| `TRUST_PROXY_HEADERS` | `true` | Habilita `--proxy-headers` en Uvicorn detrás del proxy de Render. |
| `FORWARDED_ALLOW_IPS` | `*` | Opcional; default `*` en `entrypoint.sh`. |
| `RUN_MIGRATIONS_ON_STARTUP` | `true` | Ejecuta `alembic upgrade head` con hasta 3 intentos (backoff 2s y 4s) para absorber el cold-start de Neon. |
| `UVICORN_WORKERS` | `1` | Debe permanecer en `1` mientras el broker de WebSockets, el store de tickets y el rate limiter sean in-memory. |
| `UVICORN_TIMEOUT_KEEP_ALIVE` | `5` | Opcional; default `5` segundos. |

4. Crear el servicio y copiar la URL pública asignada (por ejemplo, `https://realtimechat-backend.onrender.com`).

> [!IMPORTANT]
> El endpoint `/health` ejecuta `SELECT 1` contra PostgreSQL. Si se configura como **Health Check Path** periódico en Render o en un monitor externo, puede impedir que Neon entre en apagado automático tras 5 minutos de inactividad y consumir rápidamente las 100 CU-horas mensuales. El `Dockerfile` del backend omite `HEALTHCHECK` deliberadamente por este motivo. En Render, conviene dejar el comportamiento de verificación por defecto o no apuntar monitores externos de keep-alive a `/health`.

## Paso 3: desplegar el frontend en Render

1. En Render, seleccionar **New + -> Web Service** y conectar el mismo repositorio de GitHub.
2. Configurar los parámetros del servicio:
   - **Name**: `realtimechat-frontend`
   - **Root Directory**: `frontend`
   - **Language**: `Docker`
   - **Instance Type**: `Free`
   - **Health Check Path**: `/healthz` (respuesta estática de Nginx; no invoca al backend ni a Neon).
3. Definir la variable de entorno en la pestaña **Environment**:

| Variable | Valor recomendado | Notas |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `https://realtimechat-backend.onrender.com` | Sin barra final. Vite la incrusta en tiempo de build y Nginx deriva de ella `http`/`https` y `ws`/`wss` para `connect-src` en la CSP. |

Render inyecta las variables de entorno en el build de Docker como `build-arg` y define `PORT` en tiempo de ejecución. La imagen `nginxinc/nginx-unprivileged` escucha en `${PORT}` (default `8080`) y genera dinámicamente los headers de seguridad (`X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy` y `Content-Security-Policy`) desde `frontend/nginx/15-derive-csp-origins.envsh`.

4. Si en el futuro cambia `VITE_API_BASE_URL`, ejecutar **Manual Deploy -> Clear build cache & deploy** en Render para que Vite recompile el bundle con la nueva URL.
5. Copiar la URL pública del frontend (por ejemplo, `https://realtimechat-frontend.onrender.com`).

## Paso 4: actualizar CORS y URL de frontend en el backend

1. Volver al servicio `realtimechat-backend` en Render, pestaña **Environment**.
2. Actualizar ambas variables con la URL definitiva del frontend (sin barra final):
   - `CORS_ALLOWED_ORIGINS=https://realtimechat-frontend.onrender.com`
   - `FRONTEND_BASE_URL=https://realtimechat-frontend.onrender.com`
3. Guardar los cambios para que Render reinicie el servicio con la configuración definitiva.

## Prueba local simulando límites de Render Free

El archivo `docker-compose.prod.yml` en la raíz del repositorio es independiente de `docker-compose.yml` y levanta PostgreSQL 17, backend y frontend usando los mismos `Dockerfile` de producción con límites de `0.10` CPU y `512M` de RAM por servicio:

```powershell
docker compose -f docker-compose.prod.yml up --build -d
```

- Frontend: `http://localhost:8080` (health check estático en `/healthz`).
- Backend: `http://localhost:8000` (health check con base de datos en `/health`).

Para detener y eliminar el entorno temporal junto con su volumen:

```powershell
docker compose -f docker-compose.prod.yml down -v
```

`docker-compose.prod.yml` exige las variables `POSTGRES_PASSWORD`, `JWT_SECRET_KEY` y `BREVO_API_KEY` sin valores por defecto inseguros y utiliza `APP_ENV=${APP_ENV:-production}`. Para pruebas locales con HTTP plano (`http://localhost:8080`), definir `APP_ENV=development` y las credenciales temporales mediante variables de entorno o un archivo `.env` local no versionado antes de ejecutar `docker compose`.

## Escalado a futuro

Cuando el proyecto migre a un plan pago de Render:

1. Configurar **Pre-Deploy Command** en el backend con `alembic upgrade head` y establecer `RUN_MIGRATIONS_ON_STARTUP=false` para evitar que cada réplica o reinicio intente ejecutar migraciones al arrancar.
2. Mantener `UVICORN_WORKERS=1` hasta reemplazar `InMemoryRealtimeBroker`, `InMemoryWsTicketStore` e `InMemoryRateLimiter` por implementaciones compartidas (por ejemplo, Redis). Una vez que ese estado sea externo, se puede aumentar `UVICORN_WORKERS` y escalar réplicas horizontalmente.
3. Ajustar `pool_size` y `max_overflow` en `backend/app/core/database.py` según el plan de Neon o de PostgreSQL y el número de procesos en ejecución.
