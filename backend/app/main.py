import os

from fastapi import FastAPI, Response

from app.dependencies import check_dependencies
from app.observability import setup_observability

app = FastAPI(title="Atlas Commerce API")
setup_observability(app)


@app.get("/health/live")
def live():
    return {"status": "alive"}


@app.get("/health/ready")
def ready(response: Response):
    dependencies = check_dependencies()
    if "unavailable" in dependencies.values():
        response.status_code = 503
        return {"status": "not ready", "dependencies": dependencies}
    return {"status": "ready", "dependencies": dependencies}


@app.get("/version")
def version():
    return {"version": os.getenv("APP_VERSION", "dev")}
