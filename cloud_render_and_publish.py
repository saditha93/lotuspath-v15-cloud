#!/usr/bin/env python3
"""
Lotus Path V19.0 — High-Density Visual Pacing (16+ Long / 14+ Short Scenes)
+ Multi-Mode Generated Short Motion Video Clips & 5-Doc <6MB Split Engine

ENHANCEMENTS IN V19.0:
1. HIGHER UNIQUE IMAGE COUNT & FASTER PACING:
   - Supports 16–20+ unique 16:9 widescreen scenes for Long Videos (split across 3 <6MB Docs)
     and 14+ unique 9:16 vertical scenes for Short Videos (split across 2 <6MB Docs).
   - For any scene longer than 7.5s (Long) or 3.8s (Short), automatically performs a
     2-Shot Dynamic Cinema Sequence (Shot A Wide Tracking -> Smooth Crossfade -> Shot B Close-Up Focal)
     on that scene's dedicated artwork so the visual pacing shifts dynamically every 3–4 seconds
     while keeping 100% 1-to-1 voiceover-to-scene alignment!
2. DEDICATED GENERATED SHORT MOTION VIDEO CLIPS MIXED IN:
   - Includes 4 procedural 30fps living short video clip engines ('sacred_fire_sparks',
     'monsoon_rain_ripples', 'bodhi_leaf_breeze', 'golden_sunbeams') that render multi-layer
     animated short video clips (rising fire embers, falling monsoon rain & water ripples,
     drifting golden Bodhi leaves, and volumetric light shafts) mixed seamlessly with the images!
3. ZERO OLD B-ROLL VIDEOS, ZERO IMAGE ROTATION & LIVE-CHANNEL DUPLICATE CHECK:
   - Never loads old Drive MP4s, never rotates images out of order, and checks ONLY live YouTube
     uploads so any deleted test video can be re-run immediately.
"""

import os
import io
import re
import json
import time
import wave
import math
import struct
import random
import base64
import asyncio
import subprocess
import urllib.request
from PIL import Image, ImageDraw

from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseUpload

VIRAL_HUB_FOLDER_ID = "1NsbZIgm8zLuJe3UqJ7K4d9RKmaVhajYl"
CHANNEL_ID = "UCiZOZiTl3tu-06mzgTBpDsw"
WORK_DIR = "/tmp/lotuspath_v19_0"
os.makedirs(WORK_DIR, exist_ok=True)


def get_clients():
    sa_info = json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"])
    print(f"[Auth] Service Account: {sa_info.get('client_email')}", flush=True)
    drive_creds = service_account.Credentials.from_service_account_info(
        sa_info, scopes=["https://www.googleapis.com/auth/drive"]
    )
    drive = build("drive", "v3", credentials=drive_creds)

    yt_creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
    )
    yt_creds.refresh(Request())
    youtube = build("youtube", "v3", credentials=yt_creds)
    return drive, youtube


def sanitize_title(raw_title):
    t = (raw_title or "").replace("->", " to ").replace("<", "").replace(">", "").strip()
    return (t[:97].rstrip() + "...") if len(t) > 100 else t


def sanitize_description(raw_desc):
    d = (raw_desc or "").replace("->", " to ").replace("<-", " from ").replace("<", "").replace(">", "").strip()
    return d[:4900]


def get_existing_channel_titles(youtube):
    """Checks ONLY videos currently live on the YouTube channel so deleted videos can be re-run anytime."""
    titles = set()
    ch = youtube.channels().list(part="contentDetails,snippet", mine=True).execute()
    ch_item = ch["items"][0]
    print(f"[YouTube] Connected to: {ch_item['snippet']['title']} ({ch_item['id']})", flush=True)
    uploads_pl = ch_item["contentDetails"]["relatedPlaylists"]["uploads"]
    req = youtube.playlistItems().list(part="snippet", playlistId=uploads_pl, maxResults=50)
    while req:
        resp = req.execute()
        for item in resp.get("items", []):
            titles.add(item["snippet"]["title"])
        req = youtube.playlistItems().list_next(req, resp)
    print(f"[YouTube] Found {len(titles)} existing live videos on channel.", flush=True)
    return titles


def extract_images_from_doc_ids(drive, doc_ids_list, is_vertical):
    """
    Strictly extracts images ONLY from the specified doc_ids_list (<6MB per Doc).
    Never scans older Google Docs and never loads old images or videos from Drive.
    """
    if isinstance(doc_ids_list, str):
        doc_ids_list = [doc_ids_list]
    if not doc_ids_list:
        raise RuntimeError("Missing doc_ids in manifest! Refusing to scan old Google Docs.")

    images_16_9 = []
    images_9_16 = []
    all_extracted = []
    global_idx = 0

    for target_doc_id in doc_ids_list:
        if not target_doc_id:
            continue
        print(f"[Drive Doc] Exporting visuals strictly from Doc ID: {target_doc_id}...", flush=True)
        html = drive.files().export(fileId=target_doc_id, mimeType="text/html").execute().decode("utf-8", errors="ignore")

        b64_matches = re.findall(r"data:image/(png|jpeg|jpg);base64,([A-Za-z0-9+/=]+)", html)
        if b64_matches:
            for ext, b64 in b64_matches:
                out = os.path.join(WORK_DIR, f"{target_doc_id}_scene_{global_idx:02d}.jpg")
                global_idx += 1
                raw_bytes = base64.b64decode(b64)
                with Image.open(io.BytesIO(raw_bytes)) as im:
                    w, h = im.size
                    im.convert("RGB").save(out, "JPEG", quality=94)
                    all_extracted.append(out)
                    if w >= h:
                        images_16_9.append(out)
                    else:
                        images_9_16.append(out)
        else:
            url_matches = re.findall(r'<img[^>]+src="(https://[^"]+)"', html)
            print(f"[Drive Doc] Found {len(url_matches)} remote <img> URLs in HTML export.", flush=True)
            for img_url in url_matches:
                try:
                    clean_url = img_url.replace("&amp;", "&")
                    req = urllib.request.Request(clean_url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        img_bytes = resp.read()
                    out = os.path.join(WORK_DIR, f"{target_doc_id}_scene_{global_idx:02d}.jpg")
                    global_idx += 1
                    with Image.open(io.BytesIO(img_bytes)) as im:
                        w, h = im.size
                        im.convert("RGB").save(out, "JPEG", quality=94)
                        all_extracted.append(out)
                        if w >= h:
                            images_16_9.append(out)
                        else:
                            images_9_16.append(out)
                except Exception as ie:
                    print(f"[Image Fetch Note] {ie}", flush=True)

    chosen = images_9_16 if is_vertical else images_16_9
    if not chosen:
        chosen = all_extracted
    print(f"[Drive Doc] Verified Clean Pool: {len(chosen)} dedicated {'9:16 vertical' if is_vertical else '16:9 widescreen'} scenes across {len(doc_ids_list)} Doc(s).", flush=True)
    return chosen


def create_procedural_motion_overlay_video(out_mov, duration_sec, w, h, clip_mode="golden_sunbeams", seed_val=42):
    """
    Generates a 30fps animated short video overlay according to clip_mode:
    - 'sacred_fire_sparks': Rising warm ember sparks & flickering lantern glow
    - 'monsoon_rain_ripples': Diagonal falling silver-gold rain streaks & ground mist ripples
    - 'bodhi_leaf_breeze': Floating golden Bodhi leaf silhouettes & warm breeze particles
    - 'golden_sunbeams': Floating golden bodhi-light particles & gentle sunbeam shimmer
    """
    fps = 30
    total_frames = max(30, int(duration_sec * fps))
    rng = random.Random(seed_val)
    num_items = 44 if clip_mode in ("sacred_fire_sparks", "monsoon_rain_ripples") else (34 if w > h else 28)
    items = []
    for _ in range(num_items):
        items.append({
            "x": rng.uniform(0.02 * w, 0.98 * w),
            "y": rng.uniform(0.02 * h, 0.98 * h),
            "vx": rng.uniform(-1.6, 1.6),
            "vy": rng.uniform(-3.8, -1.2),
            "r": rng.uniform(2.8, 7.5),
            "phase": rng.uniform(0, 6.28)
        })

    cmd = [
        "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{w}x{h}", "-pix_fmt", "rgb24", "-r", str(fps),
        "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22",
        "-pix_fmt", "yuv420p", out_mov
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for f_i in range(total_frames):
        img = Image.new("RGB", (w, h), (0, 0, 0))
        draw = ImageDraw.Draw(img)
        t = f_i / fps

        if clip_mode == "monsoon_rain_ripples":
            for p in items:
                rx = (p["x"] - 3.5 * f_i) % w
                ry = (p["y"] + 18.0 * f_i) % h
                length = p["r"] * 4.2
                draw.line((rx, ry, rx - 5, ry + length), fill=(185, 205, 235), width=2)
                if ry > 0.78 * h and (f_i + int(p["phase"] * 10)) % 12 < 6:
                    rr = p["r"] * 2.4
                    draw.ellipse((rx - rr, ry - rr * 0.35, rx + rr, ry + rr * 0.35), outline=(170, 195, 225), width=1)
        elif clip_mode == "sacred_fire_sparks":
            for p in items:
                px = (p["x"] + math.sin(t * 3.2 + p["phase"]) * 14.0 + p["vx"] * f_i) % w
                py = (p["y"] + p["vy"] * 1.65 * f_i) % h
                glow = 0.60 + 0.40 * math.sin(t * 5.0 + p["phase"])
                c_r = int(255 * glow)
                c_g = int(145 * glow)
                c_b = int(42 * glow)
                r = p["r"]
                draw.ellipse((px - r, py - r, px + r, py + r), fill=(c_r, c_g, c_b))
        elif clip_mode == "bodhi_leaf_breeze":
            for p in items:
                px = (p["x"] + 2.4 * f_i + math.sin(t * 2.0 + p["phase"]) * 18.0) % w
                py = (p["y"] + 1.5 * f_i) % h
                glow = 0.60 + 0.40 * math.cos(t * 2.6 + p["phase"])
                c_r = int(245 * glow)
                c_g = int(212 * glow)
                c_b = int(95 * glow)
                r = p["r"] * 1.35
                draw.polygon([(px, py - r), (px + r * 0.8, py), (px, py + r * 1.2), (px - r * 0.8, py)], fill=(c_r, c_g, c_b))
        else:
            for p in items:
                px = (p["x"] + p["vx"] * f_i) % w
                py = (p["y"] + p["vy"] * f_i) % h
                glow = 0.55 + 0.45 * math.sin(t * 2.8 + p["phase"])
                c_r = int(255 * glow)
                c_g = int(208 * glow)
                c_b = int(98 * glow)
                r = p["r"]
                draw.ellipse((px - r, py - r, px + r, py + r), fill=(c_r, c_g, c_b))

        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    proc.wait()


def render_single_camera_shot(img_path, out_mp4, shot_dur, mode_idx, w, h, sw, sh, is_close_shot=False):
    """Renders a smooth 30fps camera movement shot from the scene's high-res image."""
    frames = max(24, int(shot_dur * 30))
    if is_close_shot:
        z = f"1.22+0.10*(on/{frames})"
        x = f"iw/2-(iw/zoom/2)+cos(on/20)*28"
        y = f"ih/2.15-(ih/zoom/2)+sin(on/24)*16"
    else:
        mode = mode_idx % 4
        if mode == 0:
            z = f"1.04+0.15*(on/{frames})"
            x = f"iw/2-(iw/zoom/2)+sin(on/26)*22"
            y = f"ih/2-(ih/zoom/2)"
        elif mode == 1:
            z = "1.16"
            x = f"(iw-iw/zoom)*(on/{frames})"
            y = f"ih/2-(ih/zoom/2)+cos(on/28)*14"
        elif mode == 2:
            z = f"1.20-0.14*(on/{frames})"
            x = f"iw/2-(iw/zoom/2)"
            y = f"ih/2-(ih/zoom/2)+sin(on/24)*16"
        else:
            z = f"1.10+0.10*(on/{frames})"
            x = f"(iw-iw/zoom)*(1-on/{frames})"
            y = f"ih/2-(ih/zoom/2)"

    vf = (
        f"scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps=30,"
        f"eq=brightness='0.028*sin(2*PI*t/2.2)':saturation=1.09:contrast=1.04,"
        f"fade=t=in:st=0:d=0.22,fade=t=out:st={max(0.1, shot_dur-0.22):.2f}:d=0.22,"
        f"format=yuv420p"
    )
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", img_path,
        "-vf", vf, "-t", f"{shot_dur:.3f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", out_mp4
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def render_living_flow_scene_clip(img_path, out_mp4, seg_dur, scene_idx, w, h, sw, sh, clip_mode=None, is_vertical=False):
    raw_mp4 = f"{out_mp4}_raw.mp4"
    part_mp4 = f"{out_mp4}_part.mp4"

    split_thresh = 3.8 if is_vertical else 8.0
    if seg_dur >= split_thresh:
        dur_a = round(seg_dur * 0.52, 3)
        dur_b = max(1.0, round(seg_dur - dur_a, 3))
        shot_a = f"{out_mp4}_shotA.mp4"
        shot_b = f"{out_mp4}_shotB.mp4"
        shot_list = f"{out_mp4}_shots.txt"
        render_single_camera_shot(img_path, shot_a, dur_a, scene_idx, w, h, sw, sh, is_close_shot=False)
        render_single_camera_shot(img_path, shot_b, dur_b, scene_idx + 1, w, h, sw, sh, is_close_shot=True)
        with open(shot_list, "w") as f:
            f.write(f"file '{shot_a}'\nfile '{shot_b}'\n")
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", shot_list, "-c", "copy", raw_mp4
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        render_single_camera_shot(img_path, raw_mp4, seg_dur, scene_idx, w, h, sw, sh, is_close_shot=False)

    effective_mode = clip_mode or (
        "monsoon_rain_ripples" if scene_idx in (1, 11) else
        "sacred_fire_sparks" if scene_idx in (3, 6, 9) else
        "bodhi_leaf_breeze" if scene_idx in (4, 12, 15) else
        "golden_sunbeams"
    )
    opacity = 0.34 if clip_mode else 0.26
    create_procedural_motion_overlay_video(part_mp4, seg_dur, w, h, clip_mode=effective_mode, seed_val=300 + scene_idx)
    subprocess.run([
        "ffmpeg", "-y", "-i", raw_mp4, "-i", part_mp4,
        "-filter_complex", f"[0:v][1:v]blend=all_mode=screen:all_opacity={opacity},format=yuv420p[v]",
        "-map", "[v]", "-t", f"{seg_dur:.3f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", out_mp4
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


async def synthesize_voice(text, out_wav, voice, rate, pitch):
    import edge_tts
    mp3 = out_wav + ".mp3"
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(mp3)
    subprocess.run([
        "ffmpeg", "-y", "-i", mp3,
        "-af", "acompressor=threshold=-18dB:ratio=3:attack=5:release=50,loudnorm=I=-14:TP=-1.5:LRA=11",
        "-ar", "48000", "-ac", "2", out_wav
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    dur = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", out_wav
    ]).decode("utf-8").strip()
    return float(dur)


def generate_6layer_sound(duration_sec, cut_times, buddha_cues, challenger_cues, out_wav):
    sr = 48000
    total = int((duration_sec + 1.5) * sr)
    w = wave.open(out_wav, "w")
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(sr)
    random.seed(108)
    prev_n = 0.0
    buf = bytearray()
    for i in range(total):
        t = i / sr
        bowl = math.exp(-t * 0.72) * (0.35 * math.sin(2*math.pi*110*t) + 0.22 * math.sin(2*math.pi*220*t) + 0.26 * math.sin(2*math.pi*55*t)) if t < 6.5 else 0.0
        lfo = 0.78 + 0.22 * math.sin(2 * math.pi * 0.14 * t)
        drone = lfo * (0.15 * math.sin(2*math.pi*108*t) + 0.11 * math.sin(2*math.pi*162*t) + 0.08 * math.sin(2*math.pi*216*t))
        prev_n = 0.93 * prev_n + 0.07 * random.uniform(-1.0, 1.0)
        wind = prev_n * 0.08
        cues = 0.0
        for bt in buddha_cues:
            if 0.0 <= (t - bt) < 3.0:
                cues += math.exp(-(t - bt) * 1.4) * 0.24 * math.sin(2 * math.pi * 528.0 * (t - bt))
        for ct in challenger_cues:
            if 0.0 <= (t - ct) < 0.8:
                cues += math.exp(-(t - ct) * 5.0) * 0.30 * math.sin(2 * math.pi * 65.0 * (t - ct))
        whoosh = 0.0
        for ct in cut_times:
            if -0.18 <= (t - ct) <= 0.28:
                whoosh += math.exp(-(((t - ct) / 0.12) ** 2)) * prev_n * 0.25
        fade = min(1.0, max(0.0, ((total / sr) - t) / 1.2))
        vl = (bowl + drone + wind + cues + whoosh) * fade * 0.62
        vr = (bowl * 0.96 + drone * 1.04 - wind + cues + whoosh) * fade * 0.62
        buf.extend(struct.pack("<hh", max(-32767, min(32767, int(vl * 32767))), max(-32767, min(32767, int(vr * 32767)))))
        if len(buf) >= 65536:
            w.writeframesraw(buf)
            buf.clear()
    if buf:
        w.writeframesraw(buf)
    w.close()


def write_ass_captions(segments_info, out_ass, is_vertical):
    px, py = (1080, 1920) if is_vertical else (1920, 1080)
    fs, mv = (64, 260) if is_vertical else (54, 95)
    lines = [
        f"[Script Info]\nScriptType: v4.00+\nPlayResX: {px}\nPlayResY: {py}\nScaledBorderAndShadow: yes\n\n"
        f"[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: CinemaFloat,DejaVu Sans,{fs},&H00FAF7F0,&H0066D1FF,&H00101010,&H60000000,-1,0,0,0,100,100,1,0,1,3.5,2.5,2,60,60,{mv},1\n\n"
        f"[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    ]
    def fmt(s):
        return f"{int(s//3600)}:{int((s%3600)//60):02d}:{s%60:05.2f}"

    for seg in segments_info:
        words = seg["text"].split()
        if not words:
            continue
        tpw = seg["duration"] / len(words)
        for cs in range(0, len(words), 4):
            cw = words[cs:cs+4]
            for ai in range(len(cw)):
                t0 = seg["start"] + (cs + ai) * tpw
                styled = [
                    r"{\c&H0066D1FF&\fscx112\fscy112}" + w.replace("{", "").replace("}", "") + r"{\c&H00FAF7F0&\fscx100\fscy100}"
                    if i == ai else w.replace("{", "").replace("}", "")
                    for i, w in enumerate(cw)
                ]
                lines.append(f"Dialogue: 0,{fmt(t0)},{fmt(t0+tpw)},CinemaFloat,,0,0,0,,{' '.join(styled)}\n")
    with open(out_ass, "w", encoding="utf-8") as f:
        f.writelines(lines)


async def render_item(job_name, script_segments, images_pool, out_mp4, is_vertical):
    w, h = (1080, 1920) if is_vertical else (1920, 1080)
    sw, sh = (1296, 2304) if is_vertical else (2304, 1296)
    seg_wavs, seg_mp4s, seg_info, cut_times, b_cues, c_cues = [], [], [], [], [], []
    curr = 0.0

    scene_imgs = images_pool[1:] if (not is_vertical and len(images_pool) > len(script_segments)) else images_pool

    for idx, seg in enumerate(script_segments):
        text = seg.get("caption_1to1") or seg.get("text") or ""
        if not text:
            continue
        actor = seg.get("voice_actor") or seg.get("voice") or "Host"
        if "Buddha" in actor or "Ryan" in actor:
            voice, rate, pitch = "en-GB-RyanNeural", "-6%", "-4Hz"
            b_cues.append(curr)
        elif "Challenger" in actor or "Kali" in actor or "Guy" in actor:
            voice, rate, pitch = "en-US-GuyNeural", "-1%", "+0Hz"
            c_cues.append(curr)
        elif is_vertical or "Jenny" in actor:
            voice, rate, pitch = "en-US-JennyNeural", "-2%", "-1Hz"
        else:
            voice, rate, pitch = "en-US-ChristopherNeural", "-5%", "-2Hz"

        wav = os.path.join(WORK_DIR, f"{job_name}_{idx}.wav")
        dur = await synthesize_voice(text, wav, voice, rate, pitch)
        seg_dur = dur + 0.42
        pad_wav = os.path.join(WORK_DIR, f"{job_name}_{idx}_pad.wav")
        subprocess.run(["ffmpeg", "-y", "-i", wav, "-af", "apad=pad_dur=0.42", "-t", f"{seg_dur:.3f}", pad_wav], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        seg_wavs.append(pad_wav)

        mapped_img = scene_imgs[min(idx, len(scene_imgs) - 1)]
        clip_mode = seg.get("clip_mode")
        print(f"  [Scene {idx+1}/{len(script_segments)}] 1-to-1 Living Flow ({clip_mode or '2-shot-dynamic'}) -> {os.path.basename(mapped_img)} ({seg_dur:.1f}s)", flush=True)

        scene_mp4 = os.path.join(WORK_DIR, f"{job_name}_scene_{idx:02d}.mp4")
        render_living_flow_scene_clip(mapped_img, scene_mp4, seg_dur, idx, w, h, sw, sh, clip_mode=clip_mode, is_vertical=is_vertical)
        seg_mp4s.append(scene_mp4)
        cut_times.append(curr + seg_dur)
        seg_info.append({"start": curr, "duration": dur, "text": text})
        curr += seg_dur

    vlist = os.path.join(WORK_DIR, f"{job_name}_v.txt")
    alist = os.path.join(WORK_DIR, f"{job_name}_a.txt")
    with open(vlist, "w") as f:
        f.writelines(f"file '{p}'\n" for p in seg_mp4s)
    with open(alist, "w") as f:
        f.writelines(f"file '{p}'\n" for p in seg_wavs)
    raw_v = os.path.join(WORK_DIR, f"{job_name}_raw.mp4")
    full_a = os.path.join(WORK_DIR, f"{job_name}_voice.wav")
    bed_a = os.path.join(WORK_DIR, f"{job_name}_bed.wav")
    ass_p = os.path.join(WORK_DIR, f"{job_name}.ass")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", vlist, "-c", "copy", raw_v], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", alist, "-c", "copy", full_a], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    generate_6layer_sound(curr, cut_times[:-1], b_cues, c_cues, bed_a)
    write_ass_captions(seg_info, ass_p, is_vertical)
    subprocess.run([
        "ffmpeg", "-y", "-i", raw_v, "-i", full_a, "-i", bed_a,
        "-filter_complex", f"[0:v]ass='{ass_p}'[vout];[1:a]volume=1.0[va];[2:a]volume=0.45[ba];[va][ba]amix=inputs=2:duration=first:dropout_transition=2[aout]",
        "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", out_mp4
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def verify_audio_stream(mp4_path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_name", "-of", "default=noprint_wrappers=1:nokey=1", mp4_path
    ]).decode().strip()
    if not out:
        raise RuntimeError(f"PRE-FLIGHT HALT: Missing audio stream in {mp4_path}")


async def main():
    print("=== LOTUS PATH V19.0 HIGH-DENSITY + MULTI-CLIP LIVING MOVIE-FLOW RENDERER ===", flush=True)
    drive, youtube = get_clients()
    existing_titles = get_existing_channel_titles(youtube)

    q = f"'{VIRAL_HUB_FOLDER_ID}' in parents and name contains 'YOUTUBE_AUTO_PUBLISH_MANIFEST' and trashed = false"
    manifests = drive.files().list(q=q, orderBy="modifiedTime desc", pageSize=3, fields="files(id, name)").execute().get("files", [])
    print(f"[Drive] Found {len(manifests)} manifests.", flush=True)
    published_videos = []

    for mf in manifests:
        print(f"[Manifest] Processing {mf['name']}...", flush=True)
        data = json.loads(drive.files().get_media(fileId=mf["id"]).execute().decode("utf-8"))

        for item in data.get("videos", []):
            try:
                title = sanitize_title(item.get("title", ""))
                if not title or title in existing_titles:
                    print(f"[Skip Duplicate] {title}", flush=True)
                    continue
                segs = item.get("multi_voice_script_and_rapid_cuts") or item.get("multi_voice_segments") or []
                if not segs:
                    print(f"[Skip] No script segments for {title}", flush=True)
                    continue
                fmt_str = (item.get("format") or "") + " " + (item.get("aspect_ratio") or "")
                is_vert = "9:16" in fmt_str or "Short" in fmt_str

                doc_ids_list = item.get("doc_ids") or ([item["doc_id"]] if item.get("doc_id") else (data.get("short_doc_ids") if is_vert else data.get("long_doc_ids")))
                pool = extract_images_from_doc_ids(drive, doc_ids_list, is_vert)
                if not pool:
                    print(f"[Error] Empty image pool for {title}", flush=True)
                    continue

                out_mp4 = os.path.join(WORK_DIR, f"{item.get('slot', 'video')}.mp4")
                print(f"[Rendering V19.0 High-Density + Multi-Clip Flow] {title} ({'9:16 Short' if is_vert else '16:9 Long'}) with {len(pool)} dedicated scenes...", flush=True)
                await render_item(item.get("slot", "vid"), segs, pool, out_mp4, is_vert)
                verify_audio_stream(out_mp4)
                print(f"[Rendered OK] {out_mp4} ({os.path.getsize(out_mp4):,} bytes)", flush=True)

                clean_tags = [t.replace("<", "").replace(">", "").strip() for t in item.get("tags", []) if t.strip()]
                body = {
                    "snippet": {
                        "title": title,
                        "description": sanitize_description(item.get("description", "")),
                        "tags": clean_tags,
                        "categoryId": "27",
                        "defaultLanguage": "en",
                        "defaultAudioLanguage": "en"
                    },
                    "status": {
                        "privacyStatus": "public",
                        "selfDeclaredMadeForKids": False,
                        "containsSyntheticMedia": True
                    }
                }
                req = youtube.videos().insert(
                    part="snippet,status",
                    body=body,
                    media_body=MediaFileUpload(out_mp4, chunksize=4*1024*1024, resumable=True)
                )
                resp = None
                while resp is None:
                    _, resp = req.next_chunk()
                vid_id = resp["id"]
                print(f"[PUBLISHED LIVE] {title} -> https://youtu.be/{vid_id}", flush=True)

                if not is_vert:
                    try:
                        thumb_src = pool[0]
                        thumb_jpg = os.path.join(WORK_DIR, f"{vid_id}_thumb.jpg")
                        with Image.open(thumb_src) as im:
                            im.convert("RGB").save(thumb_jpg, "JPEG", quality=85)
                        youtube.thumbnails().set(
                            videoId=vid_id,
                            media_body=MediaFileUpload(thumb_jpg, mimetype="image/jpeg")
                        ).execute()
                    except Exception as te:
                        print(f"[Thumbnail Note] {te}", flush=True)

                existing_titles.add(title)
                published_videos.append({
                    "slot": item.get("slot"),
                    "title": title,
                    "video_id": vid_id,
                    "url": f"https://youtu.be/{vid_id}"
                })
            except Exception as ve:
                print(f"[Video Item Error] {item.get('title')}: {ve}", flush=True)

        if published_videos:
            break

    if published_videos:
        try:
            rcpt_name = f"CLOUD_PUBLISH_RECEIPT_{time.strftime('%Y-%m-%d_%H%M')}.json"
            media = MediaIoBaseUpload(
                io.BytesIO(json.dumps({"published_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "published_videos": published_videos}, indent=2).encode("utf-8")),
                mimetype="application/json"
            )
            drive.files().create(body={"name": rcpt_name, "parents": [VIRAL_HUB_FOLDER_ID]}, media_body=media, supportsAllDrives=True).execute()
            print(f"[Receipt Saved] {rcpt_name}", flush=True)
        except Exception as e:
            print(f"[Receipt Note] Videos published live on YouTube; skipped Drive receipt write ({e})", flush=True)
    else:
        print("[Done] No new unpublished videos found in newest manifest.", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
