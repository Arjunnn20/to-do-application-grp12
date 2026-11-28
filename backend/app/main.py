import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.requests import Request

from app.auth import router as auth_router
from app.admin import router as admin_router
from app.routes.categories import router as categories_router
from app.routes.tasks import router as tasks_router
from app.ai import router as ai_router

app = FastAPI(
    title="To-Do Application API",
    description="User and Admin Authentication APIs",
    version="1.0.0"
)

# Read allowed origins from env, with localhost defaults for dev
origins = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:3000,http://localhost:5173"
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(categories_router)
app.include_router(tasks_router)
app.include_router(ai_router)


@app.exception_handler(RequestValidationError)
async def handle_request_validation_error(
    request: Request,
    exc: RequestValidationError,
):
    json_error = next(
        (error for error in exc.errors() if error.get("type") == "json_invalid"),
        None,
    )
    if json_error is not None:
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {
                        "type": "json_invalid",
                        "loc": json_error.get("loc", ["body"]),
                        "msg": "Request body contains invalid JSON. Send a valid JSON object.",
                    }
                ]
            },
        )
    return await request_validation_exception_handler(request, exc)


@app.get("/")
def home():
    return {"message": "To-Do Application API is running"}
