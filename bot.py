#!/usr/bin/env python3
"""StudioSoft VPS Agent: secure Telegram control-plane MVP."""
from __future__ import annotations

import logging
import os
import shutil
import socket
from pathlib import Path
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ADMIN_ID = int(os.environ["TELEGRAM_ADMIN_ID"])
WORKSPACE = Path(os.environ.get("STUDIOSOFT_WORKSPACE", "/home/studiosoft/projects")).resolve()
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OPENCODE_BIN = os.environ.get("OPENCODE_BIN", "opencode")

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("studiosoft")


def authorized(update: Update) -> bool:
    user = update.effective_user
    return bool(user and ADMIN_ID > 0 and user.id == ADMIN_ID)


async def guard(update: Update) -> bool:
    if not authorized(update):
        if update.effective_message:
            await update.effective_message.reply_text("Acceso no autorizado.")
        log.warning("Rejected Telegram user_id=%s", getattr(update.effective_user, "id", None))
        return False
    return True


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await guard(update):
        return
    await update.effective_message.reply_text(
        "¡Hola! Soy StudioSoft VPS Agent. Estoy conectado.\nUsá /help para ver los comandos.")


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await guard(update):
        return
    await update.effective_message.reply_text(
        "Comandos disponibles:\n/start — iniciar\n/help — ayuda\n/id — mostrar tu ID de Telegram\n"
        "/status — estado del agente y motores\n/projects — listar proyectos")


async def id_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Deliberately public: reveals only the sender's own numeric Telegram ID,
    # allowing first-time setup when the admin ID has not yet been configured.
    user = update.effective_user
    if user:
        suffix = "\nTodavía no estás autorizado; pasale este número al administrador de la VPS." if not authorized(update) else ""
        await update.effective_message.reply_text(f"Tu Telegram user ID es: {user.id}{suffix}")


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await guard(update):
        return
    ollama = "no disponible"
    try:
        import urllib.request
        with urllib.request.urlopen(OLLAMA_URL.rstrip("/") + "/api/tags", timeout=3) as response:
            ollama = f"disponible (HTTP {response.status})"
    except Exception:
        pass
    opencode = shutil.which(OPENCODE_BIN) or "no encontrado"
    disk = shutil.disk_usage("/")
    await update.effective_message.reply_text(
        "StudioSoft VPS Agent: activo\n"
        f"Host: {socket.gethostname()}\nWorkspace: {WORKSPACE}\n"
        f"Ollama: {ollama}\nOpenCode: {opencode}\n"
        f"Disco libre: {disk.free // (1024**3)} GiB\n"
        "Ejecución de tareas: todavía deshabilitada; falta validar el backend local.")


async def projects(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await guard(update):
        return
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    entries = sorted(p.name for p in WORKSPACE.iterdir() if p.is_dir())[:40]
    body = "\n".join(f"• {name}" for name in entries) if entries else "(Todavía no hay carpetas de proyectos.)"
    await update.effective_message.reply_text(f"Proyectos en {WORKSPACE}:\n{body}")


def main() -> None:
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("id", id_cmd))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("projects", projects))
    log.info("Starting StudioSoft polling bot")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
