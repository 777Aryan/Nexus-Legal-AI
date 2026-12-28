import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from src.api.routers.chat import router as chat_router
from src.api.routers.ml import router as ml_router
from src.api.routers.document import router as document_router

app = FastAPI(title="Legal AI Assistant API", version="1.0.0")

load_dotenv()
frontend_origins = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGINS", "http://127.0.0.1:3000,http://localhost:3000").split(",")
    if origin.strip()
]

# Permit the configured frontend origins.
app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(chat_router)
app.include_router(ml_router)
app.include_router(document_router)

@app.get("/healthz")
def read_health():
    return {"status": "Legal AI Assistant API is running"}


static_dir = os.getenv("NEXUS_STATIC_DIR")
if static_dir:
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
else:
    app.add_api_route("/", read_health, methods=["GET"])
