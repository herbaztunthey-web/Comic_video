"""PiscartSynergy AI Comic Studio -- local-only HTTP app, Python 3.10+."""
from __future__ import annotations
import argparse
import json
import mimetypes
import os
import random
import math
import struct
import wave
import urllib.error
import urllib.parse
import urllib.request
import re
import secrets
import shutil
import subprocess
import threading
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from PIL import Image
import engine as E
ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
TOKEN = secrets.token_urlsafe(32)
LOCK = threading.RLock()
JOBS = {}
ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
MAX_UPLOAD = 100 * 1024 * 1024
MAX_JSON = 2 * 1024 * 1024


def blank():
    return E.normalize_project({"name": "Untitled episode", "series": "PiscartSynergy Comics", "episode": "01",
                                "scenes": [{"name": "Opening scene", "duration": 30}, {"name": "Scene 2", "duration": 30},
                                           {"name": "Scene 3", "duration": 30}, {
                                               "name": "Scene 4", "duration": 30},
                                           {"name": "Scene 5", "duration": 30}, {"name": "Final scene", "duration": 30}]})


def safe_id(value):
    if not ID_RE.fullmatch(value or ""):
        raise ValueError("Invalid ID.")
    return value


def save_project(project, pid=None):
    E.ensure_dirs()
    pid = safe_id(pid) if pid else uuid.uuid4().hex
    dest = E.PROJECTS / (pid + ".json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(dest.stem + "-" + uuid.uuid4().hex + ".tmp")
    temp.write_text(json.dumps(project, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, dest)
    return pid


def start_job(project, preview):
    jid = uuid.uuid4().hex
    event = threading.Event()
    with LOCK:
        if any(j["state"] in ("queued", "running") for j in JOBS.values()):
            raise ValueError(
                "An export is already in progress. Finish it or cancel it first.")
        JOBS[jid] = {"id": jid, "state": "queued", "progress": 0,
                     "message": "Queued", "cancel": event, "file": None}

    def update(p, msg):
        with LOCK:
            JOBS[jid].update(progress=round(p, 1), message=msg)

    def worker():
        with LOCK:
            JOBS[jid]["state"] = "running"
        try:
            path = E.render_project(project, jid, event, update, preview)
            with LOCK:
                JOBS[jid].update(
                    state="done", file=f"/outputs/{path.name}", message="Export ready", progress=100)
        except InterruptedError:
            with LOCK:
                JOBS[jid].update(state="cancelled", message="Export cancelled")
        except Exception as exc:
            with LOCK:
                JOBS[jid].update(state="error", message=str(exc)[:2200])
    threading.Thread(target=worker, daemon=True, name="comic-export").start()
    return jid


class Handler(BaseHTTPRequestHandler):
    server_version = "ComicStudio/1.0"

    def log_message(self, format, *args):
        print("[Studio]", format % args)

    def respond(self, status, content, ctype="application/json; charset=utf-8", headers=None):
        if isinstance(content, (dict, list)):
            content = json.dumps(content, ensure_ascii=False).encode("utf-8")
        elif isinstance(content, str):
            content = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def error(self, status, message):
        self.respond(status, {"error": message})

    def json_body(self):
        if "application/json" not in self.headers.get("Content-Type", ""):
            raise ValueError("Expected JSON body.")
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= MAX_JSON:
            raise ValueError("Invalid JSON body size.")
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def send_file(self, path, download=False, download_name=None):
        if not path.is_file():
            return self.error(404, "File not found.")
        size = path.stat().st_size
        start, end = 0, size-1
        status = 200
        r = self.headers.get("Range")
        if r:
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", r)
            if not m or not (m[1] or m[2]):
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            if not m[1]:
                start = max(0, size-int(m[2]))
                end = size-1
            else:
                start = int(m[1])
                end = min(size-1, int(m[2])) if m[2] else size-1
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = 206
        mime = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(end-start+1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if download:
            filename = download_name if re.fullmatch(
                r"[A-Za-z0-9_.-]{1,100}\.mp4", download_name or "") else path.name
            self.send_header("Content-Disposition",
                             f'attachment; filename="{filename}"')
        self.end_headers()
        try:
            with path.open("rb") as f:
                f.seek(start)
                remain = end-start+1
                while remain:
                    chunk = f.read(min(1024*1024, remain))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remain -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        try:
            parsed = urlparse(self.path)
            path = unquote(parsed.path)
            if path == "/":
                html = (
                    STATIC/"index.html").read_text(encoding="utf-8").replace("__STUDIO_TOKEN__", TOKEN)
                return self.respond(200, html, "text/html; charset=utf-8", {
                    "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"})
            if path in ("/studio.css", "/studio.js"):
                return self.send_file(STATIC/path[1:])
            if path == "/api/demo":
                demo = E.DEMO/"project.json"
                return self.respond(200, json.loads(demo.read_text(encoding="utf-8")))
            if path == "/api/new":
                return self.respond(200, blank())
            if path == "/api/status":
                try:
                    exe = E.locate_ffmpeg()
                    check = bool(exe)
                except RuntimeError:
                    check = False
                return self.respond(200, {"ffmpeg": check, "version": "1.0", "local": True})
            if path == "/api/projects":
                items = []
                for f in E.PROJECTS.glob("*.json"):
                    if not ID_RE.fullmatch(f.stem):
                        continue
                    try:
                        p = json.loads(f.read_text(encoding="utf-8"))
                        items.append(
                            {"id": f.stem, "name": p["name"], "episode": p["episode"], "modified": f.stat().st_mtime})
                    except (OSError, ValueError, KeyError):
                        continue
                return self.respond(200, sorted(items, key=lambda x: x["modified"], reverse=True))
            if path.startswith("/api/project/"):
                pid = safe_id(path.rsplit("/", 1)[1])
                f = E.PROJECTS/(pid+".json")
                return self.respond(200, json.loads(f.read_text(encoding="utf-8"))) if f.is_file() else self.error(404, "Project not found.")
            if path.startswith("/api/job/"):
                jid = safe_id(path.rsplit("/", 1)[1])
                with LOCK:
                    j = JOBS.get(jid)
                if not j:
                    out_file = E.OUTPUTS / f"{jid}.mp4"
                    if out_file.exists():
                        return self.respond(200, {"id": jid, "state": "done", "progress": 100, "file": f"/outputs/{jid}.mp4", "message": "Export ready"})
                    return self.error(404, "Job not found.")
                return self.respond(200, {k: v for k, v in j.items() if k != "cancel"})

            if path.startswith(("/media/", "/demo/")):
                return self.send_file(E.resolve_asset(path[1:]))
            if path.startswith("/outputs/"):
                name = path.rsplit("/", 1)[1]
                if not re.fullmatch(r"[a-f0-9]{32}\.mp4", name):
                    raise ValueError("Invalid export name.")
                query = parse_qs(parsed.query)
                return self.send_file(E.OUTPUTS/name, "download" in query, query.get("name", [""])[0])
            return self.error(404, "Not found.")
        except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
            self.error(400, str(exc))

    def do_POST(self):
        body = {}
        try:
            if not secrets.compare_digest(self.headers.get("X-Studio-Key", ""), TOKEN):
                return self.error(403, "Invalid studio session. Reload the page.")

            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/upload":
                q = parse_qs(parsed.query)
                kind = q.get("kind", [""])[0]
                if kind not in ("image", "audio"):
                    raise ValueError("Unknown upload type.")

                filename = q.get("name", [""])[0]
                suffix = Path(filename).suffix.lower()
                if suffix not in (E.IMAGE_EXT if kind == "image" else E.AUDIO_EXT):
                    raise ValueError("Unsupported image/audio format.")

                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= MAX_UPLOAD:
                    raise ValueError("Files must be smaller than 100 MB.")

                name = uuid.uuid4().hex + suffix
                target = E.MEDIA / name
                try:
                    with target.open("wb") as f:
                        remaining = length
                        while remaining:
                            chunk = self.rfile.read(
                                min(1024 * 1024, remaining))
                            if not chunk:
                                raise ValueError("Incomplete upload.")
                            f.write(chunk)
                            remaining -= len(chunk)

                    if kind == "image":
                        with Image.open(target) as im:
                            im.verify()
                    else:
                        check = subprocess.run(
                            [E.locate_ffmpeg(), "-v", "error", "-i", str(target),
                             "-t", "0.1", "-map", "0:a:0", "-f", "null", "-"],
                            capture_output=True,
                            timeout=25,
                        )
                        if check.returncode:
                            raise ValueError("Audio cannot be decoded.")
                except Exception:
                    target.unlink(missing_ok=True)
                    raise

                return self.respond(200, {"ref": "media/" + name, "name": name})

            if path == "/api/generate-image":
                import urllib.error
                import urllib.parse
                import urllib.request

                body = self.json_body()
                prompt = str(body.get("prompt", "")).strip()
                if not prompt:
                    raise ValueError(
                        "Please type an image generation prompt first.")

                host = "https://" + "image.pollinations" + ".ai"
                url = host + "/prompt/" + urllib.parse.quote(prompt) + \
                    "?width=768&height=1344&nologo=true"
                req = urllib.request.Request(
                    url, headers={"User-Agent": "Mozilla/5.0"})
                try:
                    with urllib.request.urlopen(req, timeout=60) as resp:
                        img_bytes = resp.read()
                except urllib.error.HTTPError as exc:
                    raise ValueError(
                        f"Pollinations error ({exc.code}): Wait 45 seconds and try again.")

                name = f"pollinations_{secrets.token_hex(6)}.jpg"
                (E.MEDIA / name).write_bytes(img_bytes)
                return self.respond(200, {"ref": f"media/{name}", "name": name})

            if path == "/api/generate-voice":
                import asyncio
                import edge_tts
                body = self.json_body()
                text = str(body.get("text", "")).strip()
                voice = str(
                    body.get("voice", "en-US-ChristopherNeural")).strip()
                if not text:
                    raise ValueError(
                        "Please type dialogue or voiceover text first.")
                name = f"voice_{secrets.token_hex(6)}.mp3"
                out_path = str(E.MEDIA / name)
                asyncio.run(edge_tts.Communicate(text, voice).save(out_path))
                return self.respond(200, {"ref": f"media/{name}", "name": name})

            if path == "/api/generate-sfx":
               
        
                body = self.json_body()
            sfx = str(body.get("sfx", "stream")).strip()
            sr = 22050
            dur = 4.5
            n = int(sr * dur)
            samples = []
            lp = 0.0
            for i in range(n):
                t = i / sr
                env = min(1.0, t / 0.25) * min(1.0, (dur - t) / 0.4)
                if sfx == "stream":
                    lp = 0.85 * lp + 0.15 * random.uniform(-1, 1)
                    babble = 0.6 + 0.4 * \
                        math.sin(2 * math.pi * 2.2 * t) * \
                        math.sin(2 * math.pi * 5.7 * t)
                    val = lp * 1.4 * babble
                elif sfx == "birds":
                    bt = t % 1.4
                    if bt < 0.25:
                        f = 2400 + 900 * math.sin(2 * math.pi * 18 * bt)
                        val = 0.35 * \
                            math.sin(2 * math.pi * f * bt) * \
                            math.sin(math.pi * bt / 0.25)
                    elif 0.4 < bt < 0.6:
                        f = 3100 - 800 * ((bt - 0.4) / 0.2)
                        val = 0.3 * math.sin(2 * math.pi * f * bt) * \
                            math.sin(math.pi * (bt - 0.4) / 0.2)
                    else:
                        val = 0.0
                elif sfx == "dog":
                    bt = t % 1.3
                    if bt < 0.22:
                        dec = math.exp(-10 * bt)
                        f = 380 - 140 * (bt / 0.22)
                        lp = 0.85 * lp + 0.15 * random.uniform(-1, 1)
                        val = dec * (0.6 * math.sin(2 * math.pi * f * bt) +
                                     0.3 * math.sin(2 * math.pi * f * 2 * bt) + 0.8 * lp)
                    else:
                        val = 0.0
                elif sfx == "vehicle":
                    peak = math.exp(-((t - 2.2) ** 2) / 0.65)
                    doppler = 135 - 45 * math.tanh((t - 2.2) * 1.6)
                    lp = 0.88 * lp + 0.12 * random.uniform(-1, 1)
                    val = peak * \
                        (0.45 * math.sin(2 * math.pi * doppler * t) + 1.6 * lp)
                elif sfx == "laugh":
                    ht = t % 0.34
                    if t < 2.4 and ht < 0.18:
                        dec = math.exp(-12 * ht)
                        f = 340 - 70 * (t / 2.4) + 40 * \
                            math.sin(2 * math.pi * 12 * ht)
                        val = dec * (0.5 * math.sin(2 * math.pi * f * ht) +
                                     0.3 * math.sin(2 * math.pi * f * 2 * ht))
                    else:
                        val = 0.0
                elif sfx == "rain":
                    lp = 0.72 * lp + 0.28 * random.uniform(-1, 1)
                    val = lp * 1.1
                elif sfx == "wind":
                    lp = 0.96 * lp + 0.04 * random.uniform(-1, 1)
                    val = lp * 3.5 * \
                        (0.6 + 0.4 * math.sin(2 * math.pi * 0.35 * t))
                elif sfx == "ocean":
                    lp = 0.94 * lp + 0.06 * random.uniform(-1, 1)
                    val = lp * 4.0 * \
                        (0.3 + 0.7 * (0.5 + 0.5 * math.sin(2 * math.pi * 0.25 * t))**2)
                elif sfx == "fire":
                    lp = 0.90 * lp + 0.10 * random.uniform(-1, 1)
                    crackle = random.uniform(-0.8,
                                             0.8) if random.random() < 0.015 else 0.0
                    val = lp * 2.0 + crackle
                elif sfx == "portal":
                    val = 0.4 * math.sin(2 * math.pi * (110 + 15 * math.sin(
                        2 * math.pi * 1.5 * t)) * t) + 0.25 * math.sin(2 * math.pi * 220.5 * t)
                elif sfx == "laser":
                    lt = t % 1.0
                    dec = math.exp(-8.0 * lt)
                    freq = 1200 * math.exp(-6.0 * lt) + 120
                    val = dec * math.sin(2 * math.pi * freq * lt) * 0.85
                elif sfx == "powerup":
                    freq = 220 + 660 * (t / dur)
                    val = 0.5 * math.sin(2 * math.pi * freq * t) + \
                        0.25 * math.sin(2 * math.pi * freq * 1.5 * t)
                elif sfx == "alarm":
                    pulse = 1.0 if (t % 0.6) < 0.3 else 0.0
                    freq = 680 + 180 * math.sin(2 * math.pi * 6 * t)
                    val = pulse * 0.6 * math.sin(2 * math.pi * freq * t)
                elif sfx == "boom":
                    dec = math.exp(-2.2 * t)
                    lp = 0.92 * lp + 0.08 * random.uniform(-1, 1)
                    val = dec * (0.7 * math.sin(2 * math.pi *
                                 (65 - 25 * min(1.0, t)) * t) + 1.8 * lp)
                elif sfx == "sword":
                    dec = math.exp(-5.0 * t)
                    noise = random.uniform(-1, 1) * math.exp(-12.0 * t)
                    val = dec * (0.5 * math.sin(2 * math.pi * 1450 * t) +
                                 0.4 * math.sin(2 * math.pi * 2180 * t)) + noise
                elif sfx == "whoosh":
                    peak = math.exp(-((t - 1.5) ** 2) / 0.25)
                    lp = 0.85 * lp + 0.15 * random.uniform(-1, 1)
                    val = lp * 3.0 * peak
                elif sfx == "footsteps":
                    st = t % 0.65
                    step = math.exp(-25.0 * st)
                    lp = 0.80 * lp + 0.20 * random.uniform(-1, 1)
                    val = step * \
                        (0.6 * math.sin(2 * math.pi * 95 * st) + 1.5 * lp)
                elif sfx == "chime":
                    dec = math.exp(-1.4 * t)
                    val = dec * (0.45 * math.sin(2 * math.pi * 523.25 * t) + 0.3 * math.sin(
                        2 * math.pi * 783.99 * t) + 0.2 * math.sin(2 * math.pi * 1046.5 * t))
                elif sfx == "magic":
                    shimmer = 0.5 + 0.5 * math.sin(2 * math.pi * 9 * t)
                    val = shimmer * (0.4 * math.sin(2 * math.pi * 880 * t) +
                                     0.35 * math.sin(2 * math.pi * 1318.5 * t))
                else:
                    beat = math.exp(-18 * (t % 0.85)) + 0.7 * \
                        math.exp(-18 * ((t - 0.22) % 0.85 if t >= 0.22 else 1))
                    val = beat * math.sin(2 * math.pi * 52 * t) * 0.9
                val = max(-0.95, min(0.95, val * env))
                samples.append(struct.pack("<h", int(val * 32767)))
            name = f"sfx_{sfx}_{secrets.token_hex(4)}.wav"
            with wave.open(str(E.MEDIA / name), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(b"".join(samples))
            return self.respond(200, {"ref": f"media/{name}", "name": name})

            if path == "/api/save":
                body = self.json_body()
                p = E.normalize_project(body.get("project"))
                pid = save_project(p, body.get("id"))
                return self.respond(200, {"id": pid})

            if path == "/api/render":
                body = self.json_body()
                preview = bool(body.get("preview", False))
                p = E.normalize_project(
                    body.get("project"),
                    require_media=not preview,
                    exact_duration=false,
                )
                if preview:
                    remain = 12
                    for i, s in enumerate(p["scenes"], 1):
                        if remain <= 0:
                            break
                        if not s["image"] and not s["card"]:
                            raise ValueError(
                                f"Scene {i}: upload artwork or add card text.")
                        remain -= s["duration"]

                jid = start_job(p, preview)
                return self.respond(202, {"id": jid, "jobId": jid, "job_id": jid})

            if path.startswith("/api/cancel/"):
                jid = safe_id(path.rsplit("/", 1)[1])
                with LOCK:
                    if jid not in JOBS:
                        return self.error(404, "Export not found.")
                    JOBS[jid]["cancel"].set()
                return self.respond(200, {"ok": True})

            return self.error(404, "Not found.")
        except Exception as exc:
            import traceback
            return self.error(500, traceback.format_exc())
           
def main():
    default_port = int(os.environ.get("PORT", 8765))
    parser = argparse.ArgumentParser(
        description="Run PiscartSynergy AI Comic Studio.")
    parser.add_argument("--port", type=int, default=default_port)
    parser.add_argument("--open", action="store_true",
                        help="Open the browser automatically")
    args = parser.parse_args()
    E.ensure_dirs()
    server = ThreadingHTTPServer(
        ("0.0.0.0", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}"
    print(
        f"\nPiscartSynergy AI Comic Studio running at {url}\nOpen {url} in Edge or Chrome.\nPress Ctrl+C to stop.\n")
    if args.open:
        threading.Timer(.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStudio stopped.")


if __name__ == "__main__":
    main()
