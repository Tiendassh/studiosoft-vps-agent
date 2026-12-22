#!/usr/bin/env python3
"""Bounded, read-only GitHub issue queue worker for StudioSoft."""
from __future__ import annotations
import json, logging, os, re, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

API = "https://api.github.com"
TOKEN = os.environ["STUDIOSOFT_GITHUB_TOKEN"]
BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ADMIN_ID = int(os.environ["TELEGRAM_ADMIN_ID"])
REPO = os.environ.get("STUDIOSOFT_GITHUB_REPOSITORY", "Tiendassh/studiosoft-vps-agent")
WORKSPACE = Path(os.environ.get("STUDIOSOFT_WORKSPACE", "/home/studiosoft/projects")).resolve()
POLL_SECONDS = max(30, int(os.environ.get("STUDIOSOFT_POLL_SECONDS", "60")))
MAX_FILES, MAX_FILE_BYTES = 250, 48000
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".next", "dist", "build"}
SKIP_NAMES = {".env", ".env.local", ".env.production", "id_rsa", "id_ed25519", "credentials.json"}
SAFE_SUMMARY_FILES = {"README.md", "package.json", "requirements.txt", "pyproject.toml", "Cargo.toml", "go.mod", "composer.json", "Gemfile"}
TASK_PREFIX = "[STUDIOSOFT:ANALYZE]"
TASK_AUTHOR = os.environ.get("STUDIOSOFT_TASK_AUTHOR", "Tiendassh")
REPORT_MARKER = "<!-- studiosoft:read-only-report -->"
log = logging.getLogger("studiosoft.worker")

def api(method, path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(API + path, data=data, method=method, headers={
        "Accept": "application/vnd.github+json", "Authorization": f"Bearer {TOKEN}",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "StudioSoft-VPS-Agent",
        **({"Content-Type": "application/json"} if data else {})})
    with urllib.request.urlopen(req, timeout=20) as response:
        raw = response.read(1_000_000)
        return json.loads(raw) if raw else None

def notify_admin(message):
    # Reports are private; GitHub issue comments contain only a completion marker.
    endpoint = "https://api.telegram.org/bot" + BOT_TOKEN + "/sendMessage"
    chunks = [message[i:i + 3800] for i in range(0, len(message), 3800)] or ["StudioSoft terminó una tarea."]
    for chunk in chunks:
        payload = json.dumps({"chat_id": ADMIN_ID, "text": chunk, "disable_web_page_preview": True}).encode()
        req = urllib.request.Request(endpoint, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as response:
            response.read(4096)

def repo_path(path):
    return "/repos/" + urllib.parse.quote(REPO, safe="/") + path

def parse_project(body):
    match = re.search(r"(?im)^project\s*:\s*([A-Za-z0-9._-]+)\s*$", body or "")
    if not match or match.group(1) in {".", ".."}:
        raise ValueError("Falta una línea project: NOMBRE válida en el cuerpo de la tarea.")
    return match.group(1)

def inventory(project_name):
    candidate = WORKSPACE / project_name
    if candidate.is_symlink():
        raise ValueError("No se permiten proyectos que sean enlaces simbólicos.")
    root = candidate.resolve()
    if root.parent != WORKSPACE or not root.is_dir():
        raise ValueError("El proyecto no existe directamente dentro del workspace permitido.")
    files, dirs = [], []
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        here = Path(current)
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not (here / d).is_symlink())
        rel_dir = here.relative_to(root)
        if str(rel_dir) != ".": dirs.append(str(rel_dir) + "/")
        for filename in sorted(filenames):
            path = here / filename
            if filename in SKIP_NAMES or filename.startswith(".env.") or path.is_symlink(): continue
            files.append((str(path.relative_to(root)), path))
            if len(files) >= MAX_FILES: break
        if len(files) >= MAX_FILES: break
    counts = {}
    for rel, _ in files:
        ext = Path(rel).suffix.lower() or "(sin extensión)"
        counts[ext] = counts.get(ext, 0) + 1
    manifests = []
    for rel, path in files:
        if Path(rel).name not in SAFE_SUMMARY_FILES: continue
        try:
            if path.stat().st_size > MAX_FILE_BYTES: continue
            content = path.read_text(encoding="utf-8", errors="replace")
            name = Path(rel).name
            if name == "package.json":
                obj = json.loads(content)
                excerpt = {"name": obj.get("name"), "version": obj.get("version"),
                    "dependencies": sorted((obj.get("dependencies") or {}).keys())[:40],
                    "devDependencies": sorted((obj.get("devDependencies") or {}).keys())[:40]}
                manifests.append("- " + rel + ": " + json.dumps(excerpt, ensure_ascii=False))
            elif name == "README.md":
                lines = [x.strip() for x in content.splitlines() if x.strip()]
                manifests.append("- " + rel + ": " + " / ".join(lines[:8])[:1200])
            else:
                lines = [x.strip() for x in content.splitlines() if x.strip() and not x.lstrip().startswith("#")]
                manifests.append("- " + rel + ": " + ", ".join(lines[:12])[:1000])
        except Exception as exc:
            manifests.append("- " + rel + ": no se pudo resumir (" + type(exc).__name__ + ")")
    tree = "\n".join("- " + x for x in sorted(dirs)[:80])
    listing = "\n".join("- " + rel for rel, _ in files)
    ext_text = ", ".join(f"{k}: {v}" for k, v in sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:20])
    return ("## Informe de análisis (solo lectura): " + project_name + "\n\n"
        + f"- Ruta: {root}\n- Archivos inspeccionados: {len(files)} (límite {MAX_FILES})\n"
        + f"- Directorios: {len(dirs)}\n- Tipos de archivo: {ext_text or 'sin datos'}\n\n"
        + "### Archivos de referencia\n" + ("\n".join(manifests) or "- No se encontraron manifiestos/README reconocidos.")
        + "\n\n### Directorios\n" + (tree or "- (raíz)")
        + "\n\n### Inventario de archivos\n" + (listing or "- No se encontraron archivos.")
        + "\n\nEste informe es un inventario estático. No se ejecutó código ni se modificó ningún archivo.")

def process(issue):
    number = issue["number"]
    comments = api("GET", repo_path(f"/issues/{number}/comments?per_page=100"))
    if any(REPORT_MARKER in (c.get("body") or "") for c in comments): return
    try:
        project = parse_project(issue.get("body") or "")
        report = inventory(project)
    except Exception as exc:
        report = ("## StudioSoft: tarea no completada\n\nNo pude analizar esta solicitud: "
                  + type(exc).__name__ + ": " + str(exc)[:500]
                  + "\n\nNo se modificó ningún archivo.")
    notify_admin("StudioSoft — tarea #" + str(number) + "\n\n" + report)
    api("POST", repo_path(f"/issues/{number}/comments"),
        {"body": REPORT_MARKER + "\n\nTarea procesada. El informe fue enviado de forma privada al administrador por Telegram."})
    log.info("Reported read-only task issue=%s", number)

def main():
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log.info("Read-only issue worker started repo=%s workspace=%s", REPO, WORKSPACE)
    while True:
        try:
            issues = api("GET", repo_path("/issues?state=open&per_page=30"))
            for issue in issues:
                if ("pull_request" not in issue and (issue.get("title") or "").startswith(TASK_PREFIX)
                    and (issue.get("user") or {}).get("login") == TASK_AUTHOR):
                    process(issue)
        except urllib.error.HTTPError as exc: log.error("GitHub API error: HTTP %s", exc.code)
        except Exception: log.exception("Worker cycle failed")
        time.sleep(POLL_SECONDS)

if __name__ == "__main__": main()
