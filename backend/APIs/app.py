import os
import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .chatbot_router import chatbot_router
from .database_router import auth_router, market_router, user_router
from .fraud_router import fraud_router
from .gold_router import gold_router
from .real_estate_router import real_estate_router
from .stock_router import stock_router
from .venture_router import venture_router
from .venture_v2_router import router as venture_v2_router, repository as venture_v2_repository
from .venture_v2_public_router import router as venture_v2_public_router
from backend.VentureAdvisor_V2.errors import V2Error
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from backend.VentureAdvisor_V2.logging import install_token_filter
from backend.VentureAdvisor_V2.worker import process_jobs

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def _cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "")
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins or DEFAULT_CORS_ORIGINS


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.venture_v2_wakeup = asyncio.Event()
    task = asyncio.create_task(process_jobs(venture_v2_repository, app.state.venture_v2_wakeup), name="venture-v2-jobs")
    app.state.venture_v2_task = task
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def create_app() -> FastAPI:
    app = FastAPI(title="ScamShield Database API", lifespan=lifespan)
    install_token_filter()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "X-Real-Estate-Conversation-Id",
            "X-Real-Estate-Analysis-Id",
            "X-Fraud-Conversation-Id",
            "X-Fraud-Analysis-Id",
            "X-Venture-Conversation-Id",
            "X-Venture-Analysis-Id",
            "X-Chatbot-Conversation-Id",
        ],
    )
    app.include_router(auth_router)
    app.include_router(user_router)
    app.include_router(market_router)
    app.include_router(stock_router)
    app.include_router(gold_router)
    app.include_router(real_estate_router)
    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        if request.url.path.startswith("/api/venture-v2"):
            fields = []
            for err in exc.errors()[:3]:
                loc = [str(part) for part in err.get("loc", ()) if part not in ("body", "query", "path", "header")]
                if loc:
                    fields.append(".".join(loc))
            hint = f" ({', '.join(dict.fromkeys(fields))})" if fields else ""
            error = V2Error("invalid_input", f"Dữ liệu chưa hợp lệ{hint}; kiểm tra trường, đơn vị và thời gian có múi giờ.")
            return JSONResponse(status_code=422, content=error.body(), headers={"Cache-Control": "no-store"})
        return await request_validation_exception_handler(request, exc)

    @app.exception_handler(V2Error)
    async def venture_v2_error(request, exc):
        return JSONResponse(status_code=exc.status, content=exc.body(), headers={"Cache-Control": "no-store"})

    app.include_router(venture_v2_public_router)
    app.include_router(venture_v2_router)
    app.include_router(venture_router)
    app.include_router(fraud_router)
    app.include_router(chatbot_router)

    @app.get("/health", tags=["Health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
