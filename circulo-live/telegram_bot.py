from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import APIRouter, Header, HTTPException, Request

router = APIRouter()
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
APP_URL = os.getenv("APP_URL", "https://circulo-en-vivo.onrender.com").rstrip("/")
BOT_USERNAME = os.getenv("TELEGRAM_BOT_USERNAME", "PosadasVipArgentinaBot").lstrip("@")

async def _telegram(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    if not BOT_TOKEN:
        raise RuntimeError("Telegram bot token is not configured")
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/{method}",
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
        if not data.get("ok"):
            raise RuntimeError("Telegram API rejected the request")
        return data

async def register_webhook() -> None:
    if not (BOT_TOKEN and WEBHOOK_SECRET and APP_URL):
        return
    await _telegram("setWebhook", {
        "url": f"{APP_URL}/telegram/webhook",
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
    return {
        "configured": bool(BOT_TOKEN and WEBHOOK_SECRET),
        "bot_username": BOT_USERNAME,
        "webhook_path": "/telegram/webhook",
    }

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
