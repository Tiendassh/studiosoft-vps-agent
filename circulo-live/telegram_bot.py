from __future__ import annotations

import logging
import os
from typing import Any

import httpx
from fastapi import APIRouter, Header, HTTPException, Request

logger = logging.getLogger("circulo.telegram")
router = APIRouter()
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
APP_URL = os.getenv("APP_URL", "https://circulo-en-vivo.onrender.com").rstrip("/")
# Keep the public product URL separate from the webhook receiver URL.
WEBHOOK_BASE_URL = (
    os.getenv("TELEGRAM_WEBHOOK_URL", "").strip().rstrip("/")
    or os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
)
BOT_USERNAME = os.getenv("TELEGRAM_BOT_USERNAME", "PosadasVipArgentinaBot").lstrip("@")

async def _telegram(method: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    if not BOT_TOKEN:
        raise RuntimeError("Telegram bot token is not configured")
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/{method}",
            json=payload or {},
        )
        response.raise_for_status()
        data = response.json()
        if not data.get("ok"):
            # Do not include request URLs or token-bearing data in logs/errors.
            raise RuntimeError(f"Telegram API rejected {method}: {data.get('description', 'unknown error')}")
        return data

async def register_webhook() -> None:
    if not BOT_TOKEN:
        logger.error("Telegram startup skipped: TELEGRAM_BOT_TOKEN is missing")
        return
    if not WEBHOOK_SECRET:
        logger.error("Telegram startup skipped: TELEGRAM_WEBHOOK_SECRET is missing")
        return
    if not WEBHOOK_BASE_URL:
        logger.error("Telegram startup skipped: no TELEGRAM_WEBHOOK_URL or RENDER_EXTERNAL_URL")
        return
    webhook_url = f"{WEBHOOK_BASE_URL}/telegram/webhook"
    result = await _telegram("setWebhook", {
        "url": webhook_url,
        "secret_token": WEBHOOK_SECRET,
        "allowed_updates": ["message"],
        "drop_pending_updates": False,
    })
    await _telegram("setMyCommands", {"commands": [
        {"command": "start", "description": "Entrar a Círculo"},
        {"command": "catalogo", "description": "Ver el catálogo multimedia"},
        {"command": "novedades", "description": "Ver novedades"},
        {"command": "ayuda", "description": "Cómo usar el bot"},
    ]})
    logger.info("Telegram webhook registered successfully at %s", webhook_url)

async def _send(chat_id: int, text: str) -> None:
    keyboard = {
        "inline_keyboard": [[
            {"text": "Abrir CÍRCULO EN VIVO", "url": APP_URL}
        ]]
    }
    await _telegram("sendMessage", {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": keyboard,
        "disable_web_page_preview": True,
    })

@router.get("/telegram/status")
async def telegram_status():
    result: dict[str, Any] = {
        "configured": bool(BOT_TOKEN and WEBHOOK_SECRET and WEBHOOK_BASE_URL),
        "bot_username": BOT_USERNAME,
        "webhook_receiver": f"{WEBHOOK_BASE_URL}/telegram/webhook" if WEBHOOK_BASE_URL else None,
    }
    if BOT_TOKEN:
        try:
            info = (await _telegram("getWebhookInfo")).get("result", {})
            result["webhook"] = {
                "url": info.get("url"),
                "pending_update_count": info.get("pending_update_count", 0),
                "last_error_date": info.get("last_error_date"),
                "last_error_message": info.get("last_error_message"),
                "has_custom_certificate": info.get("has_custom_certificate", False),
            }
        except Exception as exc:
            logger.exception("Could not retrieve Telegram webhook status")
            result["telegram_api_error"] = str(exc)
    return result

@router.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    secret: str | None = Header(default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
):
    if not BOT_TOKEN or not WEBHOOK_SECRET:
        raise HTTPException(status_code=503, detail="Telegram integration is not configured")
    if secret != WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    update = await request.json()
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = (message.get("text") or "").strip()
    if not chat_id or not text:
        return {"ok": True}

    command = text.split(maxsplit=1)[0].split("@", 1)[0].lower()
    if command == "/start":
        reply = (
            "¡Bienvenido/a a Posadas VIP Argentina!\n\n"
            "Desde acá podés entrar a CÍRCULO EN VIVO y consultar las novedades. "
            "La biblioteca multimedia se habilitará cuando tenga contenido publicado.\n\n"
            "Usá /catalogo, /novedades o /ayuda."
        )
    elif command == "/catalogo":
        reply = (
            "El catálogo multimedia todavía se está preparando. "
            "No voy a mostrarte enlaces vacíos ni contenido que no esté publicado. "
            "Entrá a CÍRCULO para ver el estado del proyecto."
        )
    elif command == "/novedades":
        reply = (
            "Estamos preparando las primeras publicaciones de CÍRCULO. "
            "Cuando haya contenido disponible, las novedades aparecerán acá."
        )
    elif command == "/ayuda":
        reply = (
            "Comandos disponibles:\n"
            "/start — entrar a CÍRCULO\n"
            "/catalogo — consultar el catálogo\n"
            "/novedades — últimas novedades\n"
            "/ayuda — ver esta ayuda"
        )
    else:
        reply = "¡Te leo! Por ahora puedo ayudarte con /catalogo, /novedades y /ayuda."
    await _send(int(chat_id), reply)
    return {"ok": True}
