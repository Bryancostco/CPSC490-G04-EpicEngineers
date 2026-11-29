
from fastapi import FastAPI

from app.routes import rankings, wallets


app = FastAPI(
    title="EpicEngineers API",
    description="API for wallet rankings and trading analytics.",
    version="1.0.0",
)


app.include_router(rankings.router)
app.include_router(wallets.router)


@app.get("/")
def root():
    return {
        "message": "EpicEngineers API is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "ok"
    }
