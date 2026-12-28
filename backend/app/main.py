import os

from fastapi import FastAPI, Response

from app.dependencies import check_dependencies
from app.observability import setup_observability
from app.orders import router as orders_router

app = FastAPI(title="Atlas Commerce API")
setup_observability(app)
app.include_router(orders_router)


@app.get("/health/live")
def live():
    return {"status": "alive"}


@app.get("/health/ready")
def ready(response: Response):
    dependencies = check_dependencies()
    # Orders still work without the cache or the broker, but not without the database
    if dependencies.get("database") == "unavailable":
        response.status_code = 503
        return {"status": "not ready", "dependencies": dependencies}
    status = "degraded" if "unavailable" in dependencies.values() else "ready"
    return {"status": status, "dependencies": dependencies}


@app.get("/version")
def version():
    return {"version": os.getenv("APP_VERSION", "dev")}
