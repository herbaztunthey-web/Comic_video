"""Local motion-comic renderer. Consumes existing stills and imported audio only."""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
MEDIA, PROJECTS, OUTPUTS, WORK = (DATA / p for p in ("media", "projects", "outputs", "work"))
DEMO = ROOT / "demo"
FPS = 24
PRESETS = {"draft": (480, 854), "standard": (720, 1280), "fullhd": (1080, 1920)}
MOTIONS = {"push", "pull", "left", "right", "up", "still"}
REF_RE = re.compile(r"^(media|demo)/([A-Za-z0-9_.-]{1,140})$")
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac"}
Image.MAX_IMAGE_PIXELS = 45_000_000


def locate_ffmpeg() -> str:
    explicit = os.environ.get("COMIC_FFMPEG")
    if explicit and Path(explicit).is_file():
        return explicit
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError) as e:
        raise RuntimeError("FFmpeg missing. Install imageio-ffmpeg from requirements.txt.") from e


def ensure_dirs():
    for path in (MEDIA, PROJECTS, OUTPUTS, WORK):
        path.mkdir(parents=True, exist_ok=True)


def resolve_asset(ref: str, kind: str | None = None) -> Path:
    match = REF_RE.fullmatch(ref or "")
    if not match or match[2] in (".", ".."):
        raise ValueError("Invalid media reference.")
    base = MEDIA if match[1] == "media" else DEMO
    path = (base / match[2]).resolve()
    if path.parent != base.resolve() or not path.is_file():
        raise ValueError("Asset not found: " + ref)
    allowed = IMAGE_EXT if kind == "image" else AUDIO_EXT if kind == "audio" else IMAGE_EXT | AUDIO_EXT
    if path.suffix.lower() not in allowed:
        raise ValueError("Incorrect asset type: " + ref)
    return path


def num(value, low, high, label):
    try:
        x = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a number.")
    if not math.isfinite(x) or x < low or x > high:
        raise ValueError(f"{label} must be between {low} and {high}.")
    return x


def string(value, maxlen, default=""):
    return str(value if value is not None else default).strip()[:maxlen]


def normalize_project(raw, require_media=False, exact_duration=False):
    if not isinstance(raw, dict):
        raise ValueError("Project must be a JSON object.")
    result = {
        "name": string(raw.get("name"), 90, "Untitled Episode") or "Untitled Episode",
        "series": string(raw.get("series"), 90, "PiscartSynergy Comics"),
        "episode": string(raw.get("episode"), 20, "01"),
        "premise": string(raw.get("premise"), 4000),
        "characters": string(raw.get("characters"), 4000),
        "preset": raw.get("preset", "standard"),
        "music": string(raw.get("music"), 160),
        "music_volume": num(raw.get("music_volume", 0.16), 0, 1, "Music volume"),
        "music_loop": bool(raw.get("music_loop", True)),
        "duck": bool(raw.get("duck", True)),
        "scenes": [],
    }
    if result["preset"] not in PRESETS:
        raise ValueError("Unknown export resolution.")
    if result["music"]:
        resolve_asset(result["music"], "audio")
    scenes = raw.get("scenes", [])
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= 60:
        raise ValueError("Create between 1 and 60 scenes.")
    for i, scene in enumerate(scenes, 1):
        if not isinstance(scene, dict):
            raise ValueError(f"Scene {i} is not an object.")
        duration = num(scene.get("duration", 30), 1, 180, f"Scene {i} duration")
        if not duration.is_integer():
            raise ValueError("Scene durations must be whole seconds.")
        duration = int(duration)
        s = {
            "name": string(scene.get("name"), 90, f"Scene {i}") or f"Scene {i}",
            "duration": duration,
            "image": string(scene.get("image"), 160),
            "voice": string(scene.get("voice"), 160),
            "voice_volume": num(scene.get("voice_volume", 1), 0, 2, "Voice volume"),
            "voice_offset": num(scene.get("voice_offset", 0), 0, duration, "Voice offset"),
            "sfx": string(scene.get("sfx"), 160),
            "sfx_volume": num(scene.get("sfx_volume", 0.45), 0, 2, "Effects volume"),
            "sfx_offset": num(scene.get("sfx_offset", 0), 0, duration, "Effects offset"),
            "motion": scene.get("motion", "push"),
            "framing": scene.get("framing", "cover"),
            "fade": bool(scene.get("fade", True)),
            "card": string(scene.get("card"), 180),
            "prompt": string(scene.get("prompt"), 2000),
            "cues": [],
        }
        if s["motion"] not in MOTIONS or s["framing"] not in {"cover", "contain"}:
            raise ValueError(f"Invalid camera setting in scene {i}.")
        if require_media and not s["image"] and not s["card"]:
            raise ValueError(f"Scene {i}: upload an image or enter card text.")
        for key, kind in (("image", "image"), ("voice", "audio"), ("sfx", "audio")):
            if s[key]:
                resolve_asset(s[key], kind)
        cues = scene.get("cues", [])
        if not isinstance(cues, list) or len(cues) > 50:
            raise ValueError(f"Scene {i}: use at most 50 caption cues.")
        last = 0
        for cue in sorted(cues, key=lambda c: float(c.get("start", 0)) if isinstance(c, dict) else 0):
            if not isinstance(cue, dict):
                raise ValueError("Caption cues must be objects.")
            a = num(cue.get("start", 0), 0, duration, "Caption start")
            b = num(cue.get("end", duration), 0, duration, "Caption end")
            t = string(cue.get("text"), 320)
            if a < last - 1e-6 or b <= a or not t:
                raise ValueError(f"Scene {i}: captions must have text and non-overlapping, increasing times.")
            last = b
            s["cues"].append({"start": a, "end": b, "speaker": string(cue.get("speaker"), 50), "text": t})
        result["scenes"].append(s)
    total = sum(s["duration"] for s in result["scenes"])
    if total > 180:
        raise ValueError(f"Timeline is {total}s. Maximum is 180 seconds.")
    if exact_duration and total != 180:
        raise ValueError(f"Final export requires exactly 180 seconds. Your timeline is {total}s.")
    return result


def run_ffmpeg(args, log: Path, cancel: threading.Event, on_progress=None):
    cmd = [locate_ffmpeg(), "-hide_banner", "-nostats", "-loglevel", "error", "-y",
           "-progress", "pipe:1", *map(str, args)]
    # No shell or user-supplied command strings; all media paths are resolved first.
    with log.open("a", encoding="utf-8") as err:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, text=True,
                                encoding="utf-8", errors="replace",
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        def kill_when_cancelled():
            while proc.poll() is None:
                if cancel.wait(0.15):
                    proc.terminate()
                    return
        watcher = threading.Thread(target=kill_when_cancelled, daemon=True)
        watcher.start()
        try:
            for line in proc.stdout:
                if line.startswith("out_time_us=") and on_progress:
                    try:
                        on_progress(int(line.split("=")[1]) / 1_000_000)
                    except ValueError:
                        pass
            rc = proc.wait()
        finally:
            if proc.poll() is None:
                proc.terminate()
            watcher.join(timeout=1)
        if cancel.is_set():
            raise InterruptedError("Export cancelled.")
        if rc:
            raise RuntimeError("FFmpeg failed. " + log.read_text(encoding="utf-8", errors="replace")[-1800:])


def font(size, bold=False):
    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    paths = [windows / ("arialbd.ttf" if bold else "arial.ttf"),
             windows / ("segoeuib.ttf" if bold else "segoeui.ttf"),
             Path("/usr/share/fonts/truetype/dejavu") / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")]
    for p in paths:
        if p.is_file():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size=size)


def fit_lines(draw, text, f, max_width):
    """Wrap by actual glyph width, including long unbroken words."""
    lines = []
    for paragraph in text.splitlines() or [""]:
        line = ""
        for word in paragraph.split():
            trial = (line + " " + word).strip()
            if draw.textlength(trial, font=f) <= max_width:
                line = trial
                continue
            if line:
                lines.append(line)
            line = ""
            for char in word:
                if line and draw.textlength(line + char, font=f) > max_width:
                    lines.append(line)
                    line = char
                else:
                    line += char
        if line:
            lines.append(line)
    return lines or [""]


def text_plate(out, width, height, text, speaker="", mode="caption"):
    """Render text, not artwork. Transparent PNG overlays are composed by FFmpeg."""
    im = Image.new("RGBA", (width, height))
    d = ImageDraw.Draw(im)
    scale = width / 720
    if mode == "caption":
        fs = max(20, round(38 * scale))
        while True:
            f = font(fs, True)
            lines = fit_lines(d, text, f, width * .84)
            if len(lines) <= 4 or fs <= round(21 * scale):
                break
            fs -= 2
        leader = round(fs * 1.27)
        speaker_size = max(13, round(23 * scale))
        top = height - round(height * .12) - leader * len(lines) - (speaker_size * 2 if speaker else 0)
        bottom = height - round(height * .09)
        d.rounded_rectangle((int(width*.045), top-round(14*scale), int(width*.955), bottom),
                            radius=round(14*scale), fill=(9, 14, 24, 224))
        y = top
        if speaker:
            d.text((width/2, y), speaker.upper(), font=font(speaker_size, True),
                   fill="#F4C86A", anchor="mt")
            y += round(speaker_size * 1.7)
        for line in lines:
            d.text((width/2, y), line, font=f, anchor="mt", fill="white")
            y += leader
    elif mode == "header":
        f = font(max(12, round(17*scale)), True)
        lines = fit_lines(d, text.upper(), f, width*.87)
        d.rectangle((0, 0, width, round((len(lines)*22+25)*scale)), fill=(9, 14, 24, 205))
        for i, line in enumerate(lines):
            d.text((width/2, round((12+i*22)*scale)), line, font=f, anchor="mt", fill="#F4C86A")
    else:
        fs = round(51*scale)
        f = font(fs, True)
        lines = fit_lines(d, text, f, width*.84)
        line_h = round(fs*1.35)
        y = int(height*.43-len(lines)*line_h/2)
        d.rounded_rectangle((int(width*.04), y-round(25*scale), int(width*.96),
                             y+len(lines)*line_h+round(25*scale)), radius=round(20*scale),
                            fill=(9,14,24,215))
        for line in lines:
            d.text((width/2, y), line, font=f, anchor="mt", fill="#FFE1A0")
            y += line_h
    im.save(out)


def prep_image(scene, out, width, height):
    if scene["image"]:
        with Image.open(resolve_asset(scene["image"], "image")) as src:
            im = ImageOps.exif_transpose(src).convert("RGB")
            # Keep camera framing visually consistent; avoid enormous source images.
            if scene["framing"] == "contain":
                im.thumbnail((width*2, height*2), Image.Resampling.LANCZOS)
                canvas = Image.new("RGB", (width*2, height*2), "#101624")
                canvas.paste(im, ((canvas.width-im.width)//2, (canvas.height-im.height)//2))
            else:
                canvas = ImageOps.fit(im, (width*2,height*2), method=Image.Resampling.LANCZOS)
    else:
        canvas = Image.new("RGB", (width*2,height*2), "#101624")
    canvas.save(out, quality=93)


def render_scene(project, scene, work, index, width, height, cancel, callback):
    duration = scene["duration"]
    frames = round(duration*FPS)
    image = work / f"image_{index:02}.jpg"
    prep_image(scene, image, width, height)
    args = ["-threads", "2", "-i", image]
    filter_parts = []
    motion = scene["motion"]
    if scene["framing"] == "contain":
        motion = "still"  # Preserve the entire artwork.
    z = {"push": f"1+0.18*on/{max(1,frames-1)}",
         "pull": f"1.18-0.18*on/{max(1,frames-1)}"}.get(motion, "1" if motion=="still" else "1.14")
    fraction = f"on/{max(1,frames-1)}"
    x = "(iw-iw/zoom)/2"
    y = "(ih-ih/zoom)/2"
    if motion=="left": x = f"(iw-iw/zoom)*(1-{fraction})"
    if motion=="right": x = f"(iw-iw/zoom)*{fraction}"
    if motion=="up": y = f"(ih-ih/zoom)*(1-{fraction})"
    filter_parts.append(f"[0:v]zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={width}x{height}:fps={FPS},setsar=1[v0]")
    overlays = []
    heading = "  •  ".join(x for x in (project["series"], "EP "+project["episode"] if project["episode"] else "") if x)
    if heading:
        plate = work / f"header_{index:02}.png"
        text_plate(plate, width, height, heading, mode="header")
        overlays.append((plate, 0, duration))
    if scene["card"]:
        plate = work / f"card_{index:02}.png"
        text_plate(plate, width, height, scene["card"], mode="card")
        overlays.append((plate, 0, duration if not scene["image"] else min(6, duration)))
    for j, cue in enumerate(scene["cues"]):
        plate = work / f"caption_{index:02}_{j:02}.png"
        text_plate(plate,width,height,cue["text"],cue["speaker"])
        overlays.append((plate,cue["start"],cue["end"]))
    last = "v0"
    for n, (plate,a,b) in enumerate(overlays, 1):
        args += ["-i", plate]
        label = f"v{n}"
        filter_parts.append(f"[{last}][{n}:v]overlay=0:0:enable='gte(t,{a})*lt(t,{b})':eof_action=repeat:repeatlast=1[{label}]")
        last = label
    fade = min(.35, duration/4)
    transforms = "format=yuv420p"
    if scene["fade"]:
        transforms += f",fade=t=in:st=0:d={fade},fade=t=out:st={duration-fade}:d={fade}"
    filter_parts.append(f"[{last}]{transforms}[vout]")
    # A silent bed keeps every scene's audio stream structurally compatible.
    next_input = 1+len(overlays)
    args += ["-f","lavfi","-i","anullsrc=channel_layout=stereo:sample_rate=48000"]
    filter_parts.append(f"[{next_input}:a]atrim=duration={duration},asetpts=PTS-STARTPTS[base]")
    tracks = ["[base]"]
    next_input += 1
    for name in ("voice", "sfx"):
        if scene[name]:
            args += ["-i", resolve_asset(scene[name], "audio")]
            delay = round(scene[name+"_offset"]*1000)
            filter_parts.append(f"[{next_input}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS,volume={scene[name+'_volume']},adelay={delay}:all=1,apad,atrim=duration={duration}[{name}]")
            tracks.append(f"[{name}]")
            next_input += 1
    filter_parts.append("".join(tracks)+f"amix=inputs={len(tracks)}:duration=first:normalize=0,alimiter=limit=0.92:level=false[aout]")
    out = work / f"scene_{index:02}.mp4"
    audio = work / f"scene_{index:02}.wav"
    # Keep PCM audio separate until the final mux. This avoids per-scene AAC
    # encoder padding, timestamp drift and audible join artifacts.
    args += ["-filter_complex_threads","1","-filter_complex",";".join(filter_parts),
             "-map","[vout]","-an","-t",str(duration),
             "-c:v","libx264","-threads","2","-preset","veryfast","-crf","21",
             "-pix_fmt","yuv420p","-r",str(FPS),out,
             "-map","[aout]","-vn","-t",str(duration),"-c:a","pcm_s16le","-ar","48000","-ac","2",audio]
    run_ffmpeg(args, work/"render.log", cancel, callback)
    return out,audio


def render_project(project, jobid, cancel, update, preview=False):
    ensure_dirs()
    work = WORK / jobid
    work.mkdir(exist_ok=False)
    preset = "draft" if preview else project["preset"]
    width,height = PRESETS[preset]
    scenes = project["scenes"]
    if preview:
        # First 12 seconds of the timeline; clips/cues are clipped, never retimed.
        remaining = 12
        clipped = []
        for s in scenes:
            if remaining <= 0:
                break
            d = min(s["duration"], remaining)
            q = dict(s, duration=d, cues=[dict(c,end=min(c["end"],d)) for c in s["cues"] if c["start"]<d])
            clipped.append(q)
            remaining -= d
        scenes = clipped
    total = sum(s["duration"] for s in scenes)
    elapsed = 0
    try:
        paths = []
        for i,s in enumerate(scenes,1):
            if cancel.is_set(): raise InterruptedError("Export cancelled.")
            update(5+85*elapsed/total,f"Rendering scene {i}/{len(scenes)}")
            p = render_scene(project,s,work,i,width,height,cancel,
                             lambda t, base=elapsed: update(5+85*min(total,base+t)/total,f"Rendering scene {i}/{len(scenes)}"))
            paths.append(p)
            elapsed += s["duration"]
        # Relative paths work reliably on Windows and avoid quote escaping.
        join = work/"concat.txt"
        join.write_text("".join(f"file '{p[0].name}'\n" for p in paths),encoding="utf-8")
        join_audio = work/"concat_audio.txt"
        join_audio.write_text("".join(f"file '{p[1].name}'\n" for p in paths),encoding="utf-8")
        combined = work/"combined.mp4"
        combined_audio = work/"combined.wav"
        update(91,"Joining scenes")
        run_ffmpeg(["-f","concat","-safe","0","-i",join,"-c","copy",combined],work/"render.log",cancel)
        run_ffmpeg(["-f","concat","-safe","0","-i",join_audio,"-c","copy",combined_audio],work/"render.log",cancel)
        output = OUTPUTS / (jobid + ".mp4")
        update(95, "Mixing imported soundtrack" if project["music"] else "Finalizing MP4")
        args = ["-i",combined,"-i",combined_audio]
        if project["music"]:
            if project["music_loop"]: args += ["-stream_loop","-1"]
            args += ["-i",resolve_asset(project["music"],"audio")]
            # Duck the background under scenes with voice clips; no synthetic music.
            gain = project["music_volume"]
            expr = str(gain)
            if project["duck"]:
                intervals=[]
                pos=0
                for s in scenes:
                    if s["voice"]:
                        intervals.append(f"between(t,{pos+s['voice_offset']},{pos+s['duration']})")
                    pos += s["duration"]
                if intervals: expr=f"if(gt({'+'.join(intervals)},0),{gain*.45},{gain})"
            args += ["-filter_complex_threads","1","-filter_complex",
                     f"[2:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume='{expr}':eval=frame,apad,atrim=duration={total}[music];[1:a][music]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.94:level=false[a]",
                     "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","160k"]
        else:
            args += ["-map","0:v","-map","1:a","-c:v","copy","-c:a","aac","-b:a","160k"]
        args += ["-t",str(total),"-movflags","+faststart",output]
        run_ffmpeg(args,work/"render.log",cancel)
        update(100,"Ready")
        return output
    except BaseException:
        failed_output = OUTPUTS/(jobid+".mp4")
        failed_output.unlink(missing_ok=True)
        raise
    finally:
        # Preserve the log on failure but release bulky temporary scene files.
        for path in work.iterdir():
            if path.name != "render.log" and path.is_file():
                path.unlink(missing_ok=True)
