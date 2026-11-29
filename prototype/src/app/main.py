
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.routes import rankings, wallets
from database.sqlite_client import initialize_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize the SQLite database when the API starts."""
    initialize_database()
    yield


app = FastAPI(
    title="EpicEngineers API",
    description="API for wallet rankings and trading analytics.",
    version="1.0.0",
    lifespan=lifespan,
)

# Register API routes
app.include_router(rankings.router)
app.include_router(wallets.router)


@app.get("/")
def root():
    return {"message": "EpicEngineers API is running"}


@app.get("/health")
def health_check():
    return {"status": "ok"}
