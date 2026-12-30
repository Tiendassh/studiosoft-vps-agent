from __future__ import annotations

import logging
import os
import random
from typing import Any

import httpx
from fastapi import APIRouter, Header, HTTPException, Request

logger = logging.getLogger("circulo.telegram")
router = APIRouter()
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
APP_URL = os.getenv("APP_URL", "https://circulo-en-vivo.onrender.com").rstrip("/")
WEBHOOK_BASE_URL = (
    os.getenv("TELEGRAM_WEBHOOK_URL", "").strip().rstrip("/")
    or os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
)
BOT_USERNAME = os.getenv("TELEGRAM_BOT_USERNAME", "PosadasVipArgentinaBot").lstrip("@")
TARGET_CHAT_ID = os.getenv("TELEGRAM_TARGET_CHAT_ID", "").strip()


async def _telegram(method: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    if not BOT_TOKEN:
        raise RuntimeError("Telegram bot token is not configured")
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/{method}",
            json=payload or {},
        )
        response.raise_for_status()
        data = response.json()
        if not data.get("ok"):
            raise RuntimeError(f"Telegram API rejected {method}: {data.get('description', 'unknown error')}")
        return data


async def register_webhook() -> None:
    if not BOT_TOKEN or not WEBHOOK_SECRET or not WEBHOOK_BASE_URL:
        logger.error("Telegram startup skipped: bot token, webhook secret, or webhook URL missing")
        return
    webhook_url = f"{WEBHOOK_BASE_URL}/telegram/webhook"
    await _telegram("setWebhook", {
        "url": webhook_url,
        "secret_token": WEBHOOK_SECRET,
        "allowed_updates": ["message", "callback_query"],
        "drop_pending_updates": False,
    })
    await _telegram("setMyCommands", {"commands": [
        {"command": "start", "description": "Entrar a Posadas VIP"},
        {"command": "catalogo", "description": "Ver el catálogo multimedia"},
        {"command": "novedades", "description": "Ver novedades"},
        {"command": "ayuda", "description": "Cómo usar el bot"},
        {"command": "fuentes", "description": "Fuentes oficiales de video"},
        {"command": "argentina", "description": "Espacios y consignas argentinas"},
        {"command": "consigna", "description": "Una consigna para conversar"},
        {"command": "idiomas", "description": "Idiomas y traducciones"},
        {"command": "salas", "description": "Entrar al universo Círculo"},
    ]})
    logger.info("Telegram webhook registered successfully at %s", webhook_url)


async def _send(chat_id: int, text: str, reply_markup: dict[str, Any] | None = None) -> None:
    keyboard = reply_markup or {"inline_keyboard": [[
        {"text": "Abrir POSADAS VIP", "url": APP_URL}
    ]]}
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
        "media_upload_enabled": True,
        "group_publication_configured": bool(TARGET_CHAT_ID),
    }
    if BOT_TOKEN:
        try:
            info = (await _telegram("getWebhookInfo")).get("result", {})
            result["webhook"] = {
                "url": info.get("url"),
                "pending_update_count": info.get("pending_update_count", 0),
                "last_error_date": info.get("last_error_date"),
                "last_error_message": info.get("last_error_message"),
            }
        except Exception:
            logger.exception("Could not retrieve Telegram webhook status")
            result["telegram_api_error"] = "Could not retrieve Telegram webhook status"
    return result


def _media_kind(message: dict[str, Any]) -> str | None:
    if message.get("video"):
        return "video"
    if message.get("animation"):
        return "GIF/animación"
    if message.get("photo"):
        return "foto"
    document = message.get("document") or {}
    if str(document.get("mime_type", "")).startswith("video/"):
        return "video"
    return None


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

    # Button presses: publish the original Telegram message into the configured group.
    callback = update.get("callback_query") or {}
    if callback:
        data = str(callback.get("data", ""))
        callback_id = callback.get("id")
        actor = callback.get("from") or {}
        await _telegram("answerCallbackQuery", {"callback_query_id": callback_id})
        if data.startswith("publish:"):
            if not TARGET_CHAT_ID:
                await _send(int(actor["id"]), "Todavía falta conectar el grupo de destino. Agregá el bot como administrador del grupo y configuramos ese destino.")
                return {"ok": True}
            try:
                _, source_chat, message_id = data.split(":", 2)
                await _telegram("copyMessage", {
                    "chat_id": TARGET_CHAT_ID,
                    "from_chat_id": int(source_chat),
                    "message_id": int(message_id),
                })
                await _send(int(actor["id"]), "¡Publicado en el grupo! 🎉")
            except Exception:
                logger.exception("Could not publish Telegram media")
                await _send(int(actor["id"]), "No pude publicarlo esta vez. Revisemos que el bot sea administrador del grupo y tenga permiso para enviar multimedia.")
        elif data == "cancel":
            await _send(int(actor["id"]), "Listo, publicación cancelada. El video original sigue en este chat.")
        return {"ok": True}

    message = update.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    if not chat_id:
        return {"ok": True}

    # Accept video, video files, animations and photos sent directly to the bot.
    kind = _media_kind(message)
    text = (message.get("text") or "").strip()
    is_video_source_link = (
        text.startswith(("https://", "http://"))
        and any(domain in text.lower() for domain in (
            "adulttime.xxx", "adulttime.com", "youtube.com", "youtu.be"
        ))
    )
    if kind or is_video_source_link:
        if chat.get("type") != "private":
            return {"ok": True}
        caption = (message.get("caption") or "").strip()
        keyboard = {"inline_keyboard": [
            [{"text": "📣 Publicar en el canal", "callback_data": f"publish:{chat_id}:{message.get('message_id')}"}],
            [{"text": "✖ Cancelar", "callback_data": "cancel"}],
        ]}
        if is_video_source_link and not kind:
            note = "¡Enlace recibido! 🎬\n"
            note += "Puedo compartir el enlace oficial en POSADAS VIP."
        else:
            note = f"¡{kind.capitalize()} recibido! ❤️"
        if caption:
            note += f"\nDescripción: {caption[:500]}"
        note += "\n\n¿Lo publicamos en el canal o lo dejamos acá por ahora?"
        await _send(int(chat_id), note, keyboard)
        return {"ok": True, "media_received": True, "link_received": is_video_source_link}

    if not text:
        return {"ok": True}

    command = text.split(maxsplit=1)[0].split("@", 1)[0].lower()
    if command == "/start":
        reply = (
            "¡Bienvenido/a a POSADAS VIP Argentina! ❤️\n\n"
            "Ya podés mandarme videos, GIFs, fotos y archivos de video directamente por este chat. "
            "Cuando los reciba, te voy a ofrecer publicarlos en el grupo.\n\n"
            "Usá /catalogo, /novedades o /ayuda."
        )
    elif command == "/catalogo":
        reply = "El catálogo web se está conectando. Mientras tanto, podés enviarme videos y compartirlos en el grupo desde acá. ❤️"
    elif command == "/novedades":
        reply = "Las novedades y los videos publicados van a aparecer en el grupo de POSADAS VIP."
    elif command == "/argentina":
        reply = (
            "🇦🇷 CÍRCULO ARGENTINA\n\n"
            "Un espacio para hablar sin caretas, siempre entre personas adultas y con respeto.\n"
            "• Historias y confesiones voluntarias\n"
            "• Fantasías conversadas, sin presión\n"
            "• Encuestas, debates y recomendaciones\n"
            "• Consignas con sabor argentino: mate, previa, viajes, citas y vida cotidiana\n\n"
            "La participación es opcional: podés mirar, comentar o pasar."
        )
    elif command == "/consigna":
        prompts = [
            "🇦🇷 ¿Qué tema te da curiosidad hablar, pero casi nunca aparece en una charla entre amigos?\nEN: What topic are you curious to discuss but rarely bring up with friends?",
            "💬 Sin dar nombres ni datos personales: ¿qué escena de una película te hizo pensar distinto sobre el deseo?\nEN: Without names or personal details, what movie scene changed how you think about desire?",
            "🎭 ¿Te atraen más las historias con misterio, tensión romántica o humor? ¿Por qué?\nEN: Are you more into stories with mystery, romantic tension, or humor?",
            "🗳️ Elegí una: mirar en silencio, comentar en vivo o debatir después.\nEN: Choose one: watch quietly, chat live, or discuss afterwards."
        ]
        reply = "🎲 CONSIGNA DE HOY\n\n" + random.choice(prompts) + "\n\nCompartí solo lo que quieras. También vale pasar."
    elif command == "/idiomas":
        reply = (
            "🌎 IDIOMAS EN CÍRCULO\n\n"
            "La comunidad arranca en español rioplatense. Vamos a sumar fichas bilingües ES/EN "
            "y traducciones de títulos, sinopsis y consignas.\n"
            "Si compartís un enlace, indicá el idioma original y si tiene subtítulos. "
            "No vamos a inventar subtítulos ni atribuir traducciones que no estén disponibles."
        )
    elif command == "/salas":
        reply = (
            "🎬 CÍRCULO: VIDEO + CHAT\n\n"
            "La idea es mirar el contenido y conversar en la misma sala, desde el celular o la compu. "
            "Estamos preparando esa experiencia.\n\n"
            f"Entrá desde acá: {APP_URL}"
        )
    elif command == "/fuentes":
        reply = (
            "Fuentes oficiales para compartir avances y enlaces:\\n"
            "Adult Time: https://www.adulttime.xxx/\\n"
            "Canal oficial de Adult Time (incluye avances de Pure Taboo): https://www.youtube.com/@AdultTimeHQ\n\n"
            "Pegá acá el enlace del video y elegí «Publicar en el canal». 🎬"
        )
    elif command == "/ayuda":
        reply = (
            "Cómo usar POSADAS VIP:\n"
            "1. Mandame un video, GIF o foto por este chat.\n"
            "2. Tocá «Publicar en el grupo» para compartirlo.\n"
            "3. O tocá «Cancelar» si todavía no querés publicarlo.\n\n"
            "/catalogo — catálogo\n/novedades — novedades"
        )
    else:
        reply = "¡Bienvenido a Círculo! ❤️ Usá /argentina, /consigna, /idiomas, /salas o /fuentes. También podés mandarme un enlace oficial o contenido que tengas permiso para compartir."
    await _send(int(chat_id), reply)
    return {"ok": True}
