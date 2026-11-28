"""Cooking Nexus API. Run with:  uvicorn app.main:app --reload"""
from contextlib import asynccontextmanager
from fastapi.exceptions import RequestValidationError

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import config
from app.database import Base, engine
from app.routers import auth, community, pantry, recipes, shopping, notifications



@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)  # creates any missing tables
    yield


app = FastAPI(title="Cooking Nexus API", lifespan=lifespan)

@app.exception_handler(RequestValidationError)
async def safe_validation_error(
    request: Request,
    exc: RequestValidationError
):
    return JSONResponse(
        status_code=422,
        content={
            "detail": [
                {
                    "loc": list(error["loc"]),
                    "msg": error["msg"],
                    "type": error["type"]
                }
                for error in exc.errors()
            ]
        }
    )

@app.middleware("http")
async def check_origin(request: Request, call_next):
    """CSRF protection: block state-changing requests sent from other websites.
    Browsers always send an Origin header on these requests; tools like curl don't."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("origin")
        if origin and origin not in config.ALLOWED_ORIGINS:
            return JSONResponse(status_code=403, content={"detail": "Request origin not allowed."})
    return await call_next(request)


# Only needed if the frontend calls the API directly instead of through the Vite proxy.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Accept"],
)

app.include_router(auth.router)
app.include_router(pantry.router)
app.include_router(recipes.router)
app.include_router(shopping.router)
app.include_router(community.router)
app.include_router(notifications.router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}
