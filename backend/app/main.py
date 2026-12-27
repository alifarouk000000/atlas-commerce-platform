import os

from fastapi import FastAPI

from app.observability import setup_observability

app = FastAPI(title="Atlas Commerce API")
setup_observability(app)


@app.get("/health/live")
def live():
    return {"status": "alive"}


@app.get("/health/ready")
def ready():
    return {"status": "ready"}


@app.get("/version")
def version():
    return {"version": os.getenv("APP_VERSION", "dev")}
