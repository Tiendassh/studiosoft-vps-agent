#!/usr/bin/env python3
"""StudioSoft VPS Agent: Telegram project control plane."""
from __future__ import annotations
import json, logging, os, re, shutil, socket, uuid
from datetime import datetime, timezone
from pathlib import Path
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ADMIN_ID = int(os.environ["TELEGRAM_ADMIN_ID"])
WORKSPACE = Path(os.environ.get("STUDIOSOFT_WORKSPACE", "/home/studiosoft/projects")).resolve()
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OPENCODE_BIN = os.environ.get("OPENCODE_BIN", "opencode")
CONTROL_DIR = WORKSPACE / ".studiosoft"
QUEUE_DIR = CONTROL_DIR / "queue"
MAX_IMAGE_BYTES = 10 * 1024 * 1024
IMAGE_DIR = WORKSPACE / "inbox" / "images"
ALLOWED_IMAGE_MIME_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("studiosoft")

def authorized(update: Update) -> bool:
    user = update.effective_user
    return bool(user and ADMIN_ID > 0 and user.id == ADMIN_ID)

async def guard(update: Update) -> bool:
    if not authorized(update):
        if update.effective_message: await update.effective_message.reply_text("Acceso no autorizado.")
        log.warning("Rejected Telegram user_id=%s", getattr(update.effective_user, "id", None))
        return False
    return True

def project_name(raw: str) -> str:
    name = raw.strip().lower().replace(" ", "-")
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,49}", name) or name in {".", ".."}:
        raise ValueError("Usá un nombre simple: letras, números, punto, guion o guion bajo (máx. 50).")
    return name

def project_dirs():
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    return sorted(p.name for p in WORKSPACE.iterdir() if p.is_dir() and not p.name.startswith(".") and p.name != "inbox")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await guard(update):
        await update.effective_message.reply_text("¡Hola! Soy StudioSoft. Desde acá podés crear proyectos y asignarme tareas.\n\n/newproject nombre — crear proyecto\n/projects — listar proyectos\n/task proyecto | instrucción — asignar tarea\n/tasks — ver tareas enviadas\n/status — estado del agente\n/help — ayuda")

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await guard(update):
        await update.effective_message.reply_text(
            "STUDIOSOFT · CONTROL DE PROYECTOS\n\n"
            "/newproject nombre\nCrea una carpeta de proyecto en la VPS.\n\n"
            "/projects\nLista los proyectos disponibles.\n\n"
            "/task proyecto | instrucción\nGuarda una tarea en la cola local. Ejemplo:\n"
            "/task deliveryplus | Revisá la estructura y proponé mejoras.\n\n"
            "/tasks\nMuestra las últimas tareas registradas.\n"
            "/status\nComprueba VPS, Ollama y OpenCode.\n\n"
            "Las tareas quedan registradas; la ejecución de código se habilitará cuando el backend ejecutor esté validado."
        )

async def id_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if user:
        suffix = "\nTodavía no estás autorizado; pasale este número al administrador de la VPS." if not authorized(update) else ""
        await update.effective_message.reply_text(f"Tu Telegram user ID es: {user.id}{suffix}")

async def newproject(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await guard(update): return
    if not context.args:
        await update.effective_message.reply_text("Uso: /newproject nombre")
        return
    try:
        name = project_name(" ".join(context.args))
        target = WORKSPACE / name
        if target.exists():
            await update.effective_message.reply_text(f"El proyecto '{name}' ya existe. Usá /projects para verlo.")
            return
        target.mkdir(parents=True, exist_ok=False)
        (target / "README.md").write_text(f"# {name}\n\nProyecto creado desde StudioSoft en Telegram.\n", encoding="utf-8")
        await update.effective_message.reply_text(f"Proyecto creado en la VPS: {name}\nRuta: {target}\n\nAhora podés asignarle una tarea con:\n/task {name} | tu instrucción")
        log.info("Project created name=%s", name)
    except Exception as exc:
        await update.effective_message.reply_text(f"No pude crear el proyecto: {type(exc).__name__}: {exc}")

async def projects(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await guard(update): return
    names = project_dirs()
    body = "\n".join(f"• {name}" for name in names) if names else "(Todavía no hay proyectos.)"
    await update.effective_message.reply_text(f"Proyectos en la VPS:\n{body}")

async def task_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await guard(update): return
    raw = " ".join(context.args)
    if "|" not in raw:
        await update.effective_message.reply_text("Uso: /task proyecto | instrucción\nEjemplo: /task deliveryplus | Analizá la arquitectura y proponé un plan.")
        return
    raw_project, instruction = raw.split("|", 1)
    try:
        name = project_name(raw_project)
        instruction = instruction.strip()
        target = (WORKSPACE / name).resolve()
        if target.parent != WORKSPACE or not target.is_dir():
            await update.effective_message.reply_text(f"No existe el proyecto '{name}'. Primero usá /newproject {name} o agregá su carpeta a {WORKSPACE}.")
            return
        if len(instruction) < 8:
            await update.effective_message.reply_text("La instrucción es demasiado corta. Contame qué querés que haga.")
            return
        if len(instruction) > 4000:
            await update.effective_message.reply_text("La instrucción supera el límite de 4.000 caracteres.")
            return
        QUEUE_DIR.mkdir(parents=True, exist_ok=True)
        task_id = uuid.uuid4().hex[:10]
        payload = {"id": task_id, "project": name, "instruction": instruction, "created_at": datetime.now(timezone.utc).isoformat(), "status": "queued", "telegram_user_id": update.effective_user.id}
        (QUEUE_DIR / f"{task_id}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        await update.effective_message.reply_text(f"Tarea registrada: {task_id}\nProyecto: {name}\nEstado: EN COLA\n\nLa instrucción quedó guardada en la VPS. El ejecutor todavía debe conectarse para realizar cambios.")
        log.info("Task queued id=%s project=%s", task_id, name)
    except Exception as exc:
        await update.effective_message.reply_text(f"No pude registrar la tarea: {type(exc).__name__}: {exc}")

async def tasks_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await guard(update): return
    if not QUEUE_DIR.exists():
        await update.effective_message.reply_text("Todavía no hay tareas registradas.")
        return
    files = sorted(QUEUE_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:10]
    lines = []
    for path in files:
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            lines.append(f"• {item.get('id')} · {item.get('project')} · {item.get('status')}")
        except Exception: continue
    await update.effective_message.reply_text("Últimas tareas:\n" + ("\n".join(lines) if lines else "(sin tareas)"))

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await guard(update): return
    ollama = "no disponible"
    try:
        import urllib.request
        with urllib.request.urlopen(OLLAMA_URL.rstrip("/") + "/api/tags", timeout=3) as response:
            ollama = f"disponible (HTTP {response.status})"
    except Exception: pass
    opencode = shutil.which(OPENCODE_BIN) or "no encontrado en PATH"
    disk = shutil.disk_usage("/")
    await update.effective_message.reply_text(
        "StudioSoft VPS Agent: activo\n"
        f"Host: {socket.gethostname()}\nWorkspace: {WORKSPACE}\n"
        f"Ollama: {ollama}\nOpenCode: {opencode}\n"
        f"Disco libre: {disk.free // (1024**3)} GiB\n"
        "Gestión de proyectos: activa\nCola de tareas: activa\nEjecución de código: pendiente de validar el backend."
    )

async def images(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await guard(update): return
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    entries = sorted((p for p in IMAGE_DIR.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)[:10]
    if not entries:
        await update.effective_message.reply_text("Todavía no recibí imágenes.")
        return
    await update.effective_message.reply_text("Últimas imágenes recibidas:\n" + "\n".join(f"• {p.name} ({p.stat().st_size // 1024} KB)" for p in entries))

async def receive_image(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await guard(update): return
    message = update.effective_message
    if not message: return
    if message.photo:
        telegram_file_ref, mime_type = message.photo[-1], "image/jpeg"
    elif message.document:
        telegram_file_ref, mime_type = message.document, message.document.mime_type or ""
    else: return
    extension = ALLOWED_IMAGE_MIME_TYPES.get(mime_type.lower())
    if not extension:
        await message.reply_text("Formato no admitido. Enviá JPG, PNG, WEBP o GIF."); return
    if telegram_file_ref.file_size is not None and telegram_file_ref.file_size > MAX_IMAGE_BYTES:
        await message.reply_text("La imagen supera el límite de 10 MB."); return
    try:
        IMAGE_DIR.mkdir(parents=True, exist_ok=True)
        destination = IMAGE_DIR / f"{uuid.uuid4().hex}{extension}"
        telegram_file = await context.bot.get_file(telegram_file_ref.file_id)
        await telegram_file.download_to_drive(custom_path=str(destination))
        actual_size = destination.stat().st_size
        if actual_size > MAX_IMAGE_BYTES:
            destination.unlink(missing_ok=True)
            await message.reply_text("La imagen supera el límite de 10 MB; la eliminé."); return
        relative_path = destination.relative_to(WORKSPACE)
        caption = (message.caption or "").strip()
        await message.reply_text(f"Imagen recibida y guardada.\nArchivo: {relative_path}\nTamaño: {actual_size // 1024} KB" + (f"\nDescripción: {caption[:500]}" if caption else ""))
        log.info("Image received from admin; stored at %s (%d bytes)", relative_path, actual_size)
    except Exception:
        log.exception("Could not receive Telegram image")
        await message.reply_text("No pude guardar la imagen. Revisá los registros del agente.")

def main() -> None:
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("id", id_cmd))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("projects", projects))
    app.add_handler(CommandHandler("newproject", newproject))
    app.add_handler(CommandHandler("task", task_cmd))
    app.add_handler(CommandHandler("tasks", tasks_cmd))
    app.add_handler(CommandHandler("images", images))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, receive_image))
    log.info("Starting StudioSoft polling bot")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__": main()
