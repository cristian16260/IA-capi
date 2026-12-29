"""FastAPI application entrypoint for Avatar-IA Capybara Sales Assistant."""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.ai.factory import get_ai_provider
from app.ai.tools import SalesToolExecutor
from app.cart.service import CartService
from app.catalog.factory import get_catalog_provider, sync_excel_to_database
from app.config import Settings, get_settings
from app.models import CartItemMutationRequest, CartSummary, ChatRequest, ChatResponse, Product
from app.speech import SpeechService


logger = logging.getLogger("uvicorn.error")


class CatalogSourceSwitchRequest(BaseModel):
    source: str


class AppContainer:
    """Holds active catalog, cart, and AI provider instances."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.catalog = get_catalog_provider(settings)
        self.cart = CartService(self.catalog, currency_symbol=settings.currency_symbol)
        self.executor = SalesToolExecutor(self.catalog, self.cart, settings.currency_symbol)
        self.ai = get_ai_provider(settings, self.executor)
        self.speech = SpeechService(
            settings.gemini_api_key,
            settings.gemini_tts_model,
            settings.gemini_tts_voice,
            settings.gemini_live_model,
        )

    def switch_catalog_source(self, source: str) -> str:
        normalized = source.lower().strip()
        if normalized not in ("excel", "database"):
            raise ValueError("source debe ser 'excel' o 'database'.")
        self.catalog = get_catalog_provider(self.settings, source_override=normalized)
        self.cart.set_catalog(self.catalog)
        self.executor.catalog = self.catalog
        return self.catalog.source_name


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or get_settings()
    container = AppContainer(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        container.speech.close()

    app = FastAPI(
        title="Avatar-IA Capibara Vendedor API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.container = container

    @app.get("/api/health")
    async def health() -> dict:
        container.ai.warm_up()
        return {
            "status": "ok",
            "catalog_source": container.catalog.source_name,
            "product_count": len(container.catalog.list_products()),
            "ai_provider": container.ai.provider_name,
            "ai_ready_keys": {
                "gemini": bool(settings.gemini_api_key),
                "openai": bool(settings.openai_api_key),
            },
        }

    @app.get("/api/catalog", response_model=list[Product])
    def list_or_search_catalog(q: str = Query(default="", description="Texto a buscar")) -> list[Product]:
        if q.strip():
            return container.catalog.search_products(q, limit=20)
        return container.catalog.list_products()

    @app.post("/api/catalog/reload")
    def reload_catalog() -> dict:
        count = container.catalog.reload()
        return {"source": container.catalog.source_name, "product_count": count}

    @app.post("/api/catalog/source")
    def switch_catalog_source(payload: CatalogSourceSwitchRequest) -> dict:
        try:
            active = container.switch_catalog_source(payload.source)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "catalog_source": active,
            "product_count": len(container.catalog.list_products()),
        }

    @app.post("/api/catalog/sync-to-db")
    def sync_to_database() -> dict:
        count = sync_excel_to_database(settings)
        return {"synced_products": count}

    @app.get("/api/cart/{session_id}", response_model=CartSummary)
    def get_cart(session_id: str) -> CartSummary:
        return container.cart.get_summary(session_id)

    @app.post("/api/cart/{session_id}/items", response_model=CartSummary)
    def upsert_cart_item(session_id: str, payload: CartItemMutationRequest) -> CartSummary:
        ok, msg, summary = container.cart.update_quantity(
            session_id, payload.product_id, payload.quantity
        )
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return summary

    @app.delete("/api/cart/{session_id}", response_model=CartSummary)
    def clear_cart(session_id: str) -> CartSummary:
        return container.cart.clear(session_id)

    @app.post("/api/cart/{session_id}/confirm", response_model=CartSummary)
    def confirm_cart(session_id: str) -> CartSummary:
        ok, msg, summary = container.cart.confirm_order(session_id)
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        summary.speech_id = container.speech.register(
            f"¡Pedido confirmado! Tu total es {summary.currency_symbol} {summary.total_amount:.2f}. "
            "¡Muchas gracias por tu compra!"
        )
        return summary

    @app.post("/api/chat", response_model=ChatResponse)
    async def chat(payload: ChatRequest) -> ChatResponse:
        if payload.voice:
            container.speech.warm_up()
        try:
            response = await container.ai.generate_reply(payload.session_id, payload.message)
        except Exception as exc:
            logger.exception("AI provider '%s' failed", container.ai.provider_name)
            raise HTTPException(
                status_code=503,
                detail="Capi no pudo responder en este momento. Inténtalo otra vez en unos segundos.",
            ) from exc
        response.speech_id = container.speech.register(response.reply_text)
        return response

    @app.get("/api/speech/{speech_id}")
    async def speech(speech_id: str) -> StreamingResponse:
        text = container.speech.text_for(speech_id)
        if text is None or not container.speech.enabled:
            raise HTTPException(status_code=404, detail="Audio no disponible.")
        audio = container.speech.stream(text)
        try:
            # Wait for the first sound: a failure here can still become a clean error
            first = await anext(audio)
        except Exception as exc:
            logger.warning("Speech failed, the browser voice will be used: %s", exc)
            raise HTTPException(status_code=503, detail="Voz no disponible.") from exc

        async def body():
            yield first
            try:
                async for chunk in audio:
                    yield chunk
            except Exception as exc:
                logger.warning("Speech was cut short: %s", exc)

        return StreamingResponse(body(), media_type="audio/L16", headers={"Cache-Control": "no-store"})

    return app


app = create_app()
