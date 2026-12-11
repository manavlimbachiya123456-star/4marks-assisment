from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routes import auth, chat, dashboard

app = FastAPI(title="EduQuery AI - Ask Your CRM")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
for module in (auth, dashboard, chat):
    app.include_router(module.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
