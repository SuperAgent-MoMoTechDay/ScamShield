import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .chatbot_router import chatbot_router
from .database_router import auth_router, market_router, user_router
from .fraud_router import fraud_router
from .gold_router import gold_router
from .real_estate_router import real_estate_router
from .stock_router import stock_router
from .venture_router import venture_router

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def _cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "")
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins or DEFAULT_CORS_ORIGINS


def create_app() -> FastAPI:
    app = FastAPI(title="ScamShield Database API")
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
    app.include_router(venture_router)
    app.include_router(fraud_router)
    app.include_router(chatbot_router)

    @app.get("/health", tags=["Health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
