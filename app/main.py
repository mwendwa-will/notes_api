from fastapi import FastAPI
from contextlib import asynccontextmanager
from .routers import auth, notes
from .database import engine, Base

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Create database tables
    Base.metadata.create_all(bind=engine)
    yield
    # Shutdown: cleanup if needed
    pass

app = FastAPI(
    title="Notes API",
    description="A RESTful API for managing notes with authentication, versioning, and export features",
    version="1.0.0",
    lifespan=lifespan
)

app.include_router(auth.router)
app.include_router(notes.router)

@app.get("/", tags=["root"], summary="Welcome endpoint")
async def read_root():
    """Welcome message for the Notes API"""
    return {"message": "Welcome to the Notes API"}
