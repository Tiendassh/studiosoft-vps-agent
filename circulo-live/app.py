from __future__ import annotations
import json, logging, os, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE = Path(__file__).parent
DB = Path(os.getenv("CIRCULO_DB", str(BASE / "circulo.db")))
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:4b")
app = FastAPI(title="CÍRCULO EN VIVO", version="0.2.0")
logger = logging.getLogger("circulo.app")

def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY, adult_confirmed INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
        speaker TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL,
        FOREIGN KEY(session_id) REFERENCES sessions(id))""")
    con.commit()
    return con

class StartIn(BaseModel):
    adult_confirmed: bool

class ChatIn(BaseModel):
    session_id: str
    message: str = Field(min_length=1, max_length=1200)

SYSTEM = """Sos el motor narrativo de CÍRCULO EN VIVO. Daniela (35) es cálida, directa,
atrevida y empática; Tomás (38) es relajado, bromista y curioso. Son personajes ficticios,
adultos. Conversan con el usuario en español rioplatense, con iniciativa y turnos naturales.
No hagas entrevistas repetitivas: ambos pueden comentar, discrepar con cariño, proponer juegos
y sorprender. Todo es consensuado, sin presión y sin contenido sexual gráfico. No afirmes que
hay videos reales ni personas reales. Respondé en 2-4 intervenciones breves, identificando
cada una como Daniela: o Tomás:. Mantené la escena viva y ofrecé una propuesta concreta."""

@app.get("/health")
def health():
    return {"ok": True, "app": "circulo-live", "version": "0.2.0"}

@app.get("/", response_class=HTMLResponse)
def home():
    return (BASE / "index.html").read_text(encoding="utf-8")

@app.post("/api/start")
def start(payload: StartIn):
    if not payload.adult_confirmed:
        raise HTTPException(403, "La experiencia es exclusiva para mayores de 18 años.")
    sid = uuid.uuid4().hex
    now = datetime.now(timezone.utc).isoformat()
    with db() as con:
        con.execute("INSERT INTO sessions(id,adult_confirmed,created_at,updated_at) VALUES(?,?,?,?)",
                    (sid, 1, now, now))
        con.executemany("INSERT INTO messages(session_id,speaker,content,created_at) VALUES(?,?,?,?)", [
            (sid, "Daniela", "¡Llegaste! Hoy Tomás y yo elegimos arrancar con una sorpresa. ¿Te prendés?", now),
            (sid, "Tomás", "La idea es que esto sea una charla entre los tres, no un interrogatorio. Vamos viendo qué pinta.", now)])
    return {"session_id": sid, "messages": [
        {"speaker":"Daniela","content":"¡Llegaste! Hoy Tomás y yo elegimos arrancar con una sorpresa. ¿Te prendés?"},
        {"speaker":"Tomás","content":"La idea es que esto sea una charla entre los tres, no un interrogatorio. Vamos viendo qué pinta."}]}

@app.post("/api/chat")
async def chat(payload: ChatIn):
    msg = payload.message.strip()
    if not msg:
        raise HTTPException(400, "Escribí un mensaje.")
    with db() as con:
        row = con.execute("SELECT adult_confirmed FROM sessions WHERE id=?", (payload.session_id,)).fetchone()
        if not row or not row["adult_confirmed"]:
            raise HTTPException(404, "Sesión no encontrada. Volvé a iniciar.")
        now = datetime.now(timezone.utc).isoformat()
        con.execute("INSERT INTO messages(session_id,speaker,content,created_at) VALUES(?,?,?,?)",
                    (payload.session_id, "Vos", msg, now))
        history = con.execute("SELECT speaker,content FROM messages WHERE session_id=? ORDER BY id DESC LIMIT 14",
                              (payload.session_id,)).fetchall()
        history = list(reversed(history))
        con.execute("UPDATE sessions SET updated_at=? WHERE id=?", (now, payload.session_id))
    prompt = [{"role":"system","content":SYSTEM}]
    prompt += [{"role":"assistant" if x["speaker"] in ("Daniela","Tomás") else "user",
                "content": f'{x["speaker"]}: {x["content"]}'} for x in history]
    reply = None
    try:
        async with httpx.AsyncClient(timeout=22) as client:
            r = await client.post(OLLAMA_URL.rstrip("/") + "/api/chat",
                json={"model":OLLAMA_MODEL,"messages":prompt,"stream":False,
                      "options":{"temperature":0.85,"num_ctx":4096}})
            r.raise_for_status()
            reply = r.json().get("message",{}).get("content","").strip()
    except Exception:
        reply = ("Daniela: Me gusta que lo digas así. Quiero que los tres podamos proponer algo sin apurarnos.\n"
                 "Tomás: Y yo voto por una sorpresa compartida. ¿Qué tal si cada uno elige una canción "
                 "que describa su estado de ánimo esta noche?")
    if not reply:
        reply = "Daniela: Te escuchamos.\nTomás: Dale, sigamos."
    parts = []
    current = "Daniela"
    for line in reply.splitlines():
        line = line.strip()
        if not line: continue
        if line.lower().startswith("daniela:"):
            current, line = "Daniela", line.split(":",1)[1].strip()
        elif line.lower().startswith("tomás:") or line.lower().startswith("tomas:"):
            current, line = "Tomás", line.split(":",1)[1].strip()
        if line: parts.append((current,line))
    if not parts: parts=[("Daniela",reply[:1200])]
    with db() as con:
        now = datetime.now(timezone.utc).isoformat()
        con.executemany("INSERT INTO messages(session_id,speaker,content,created_at) VALUES(?,?,?,?)",
                        [(payload.session_id,s,c,now) for s,c in parts])
    return {"messages":[{"speaker":s,"content":c} for s,c in parts]}

@app.get("/api/history/{session_id}")
def history(session_id: str):
    with db() as con:
        rows=con.execute("SELECT speaker,content,created_at FROM messages WHERE session_id=? ORDER BY id",
                         (session_id,)).fetchall()
    if not rows: raise HTTPException(404,"Sesión no encontrada.")
    return {"messages":[dict(x) for x in rows]}

from telegram_bot import router as telegram_router, register_webhook
app.include_router(telegram_router)

@app.on_event("startup")
async def configure_telegram():
    try:
        await register_webhook()
    except Exception:
        # Keep the web app available, but make Telegram registration failures visible.
        logger.exception("Telegram webhook registration failed during startup")
