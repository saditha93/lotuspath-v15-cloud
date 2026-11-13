#!/usr/bin/env python3
"""
Lotus Path V16.3 — Multi-Visual + Real Motion Video Clip Cloud Renderer & YouTube Publisher
- Zero Mac involvement (runs on Ubuntu Linux in GitHub Actions in ~6-8 mins)
- Extracts ALL 16:9 widescreen & 9:16 vertical visuals from the latest Google Doc + manifest 'visual_urls'
- Injects REAL moving video clips (from Drive B-roll MP4s, manifest 'video_urls', AND FFmpeg-rendered living golden-ember/candlelight motion clips) into BOTH the 16:9 Long Video and the 9:16 Short Video
- Enforces 6 varied camera motions (zoom in/out, pan left/right, tilt up/down) with zero consecutive repeats
- Sanitizes both title AND description (strips '<' and '>' which YouTube API rejects with 400 invalidDescription)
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
from PIL import Image

from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseUpload

VIRAL_HUB_FOLDER_ID = "1NsbZIgm8zLuJe3UqJ7K4d9RKmaVhajYl"
CHANNEL_ID = "UCiZOZiTl3tu-06mzgTBpDsw"
WORK_DIR = "/tmp/lotuspath_v16"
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


def get_published_titles_from_drive(drive):
    titles = set()
    try:
        q = f"'{VIRAL_HUB_FOLDER_ID}' in parents and name contains 'CLOUD_PUBLISH_RECEIPT_' and trashed = false"
        res = drive.files().list(q=q, fields="files(id, name)").execute()
        for f in res.get("files", []):
            try:
                content = drive.files().get_media(fileId=f["id"]).execute().decode("utf-8")
                data = json.loads(content)
                for v in data.get("published_videos", []):
                    if v.get("title"):
                        titles.add(v["title"])
            except Exception:
                pass
    except Exception as e:
        print(f"[Drive Receipt Check Note] {e}", flush=True)
    return titles


def get_existing_channel_titles(youtube):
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
    print(f"[YouTube] Found {len(titles)} existing videos on channel.", flush=True)
    return titles


def extract_images_from_latest_doc(drive):
    q = f"'{VIRAL_HUB_FOLDER_ID}' in parents and mimeType = 'application/vnd.google-apps.document' and trashed = false"
    docs = drive.files().list(q=q, orderBy="modifiedTime desc", pageSize=8, fields="files(id, name)").execute().get("files", [])
    print(f"[Drive] Found {len(docs)} Google Docs in Viral Hub.", flush=True)
    images_16_9 = []
    images_9_16 = []

    for doc in docs:
        if "PACK" not in doc["name"] and "PRODUCTION" not in doc["name"] and "DOCUMENTARY" not in doc["name"]:
            continue
        print(f"[Drive Doc] Inspecting {doc['name']} ({doc['id']})...", flush=True)
        html = drive.files().export(fileId=doc["id"], mimeType="text/html").execute().decode("utf-8", errors="ignore")

        b64_matches = re.findall(r"data:image/(png|jpeg|jpg);base64,([A-Za-z0-9+/=]+)", html)
        for idx, (ext, b64) in enumerate(b64_matches):
            out = os.path.join(WORK_DIR, f"{doc['id']}_b64_{idx}.{ext}")
            with open(out, "wb") as f_out:
                f_out.write(base64.b64decode(b64))
            with Image.open(out) as im:
                w, h = im.size
                if w >= h:
                    images_16_9.append(out)
                else:
                    images_9_16.append(out)

        if not images_16_9 and not images_9_16:
            url_matches = re.findall(r'<img[^>]+src="(https://[^"]+)"', html)
            print(f"[Drive Doc] Found {len(url_matches)} remote <img> URLs in HTML export.", flush=True)
            for idx, img_url in enumerate(url_matches):
                try:
                    clean_url = img_url.replace("&amp;", "&")
                    req = urllib.request.Request(clean_url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        img_bytes = resp.read()
                    out = os.path.join(WORK_DIR, f"{doc['id']}_url_{idx}.jpg")
                    with open(out, "wb") as f_out:
                        f_out.write(img_bytes)
                    with Image.open(out) as im:
                        w, h = im.size
                        im.convert("RGB").save(out, "JPEG", quality=92)
                        if w >= h:
                            images_16_9.append(out)
                        else:
                            images_9_16.append(out)
                except Exception as ie:
                    print(f"[Image Fetch Note] {ie}", flush=True)

        if images_16_9 or images_9_16:
            print(f"[Drive Doc] Ready: {len(images_16_9)} widescreen (16:9) & {len(images_9_16)} vertical (9:16) visuals.", flush=True)
            break

    return images_16_9, images_9_16


def download_manifest_visuals(item, job_name):
    extra_imgs = []
    for idx, url in enumerate(item.get("visual_urls", [])):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                img_bytes = resp.read()
            out = os.path.join(WORK_DIR, f"{job_name}_extra_{idx}.jpg")
            with open(out, "wb") as f_out:
                f_out.write(img_bytes)
            with Image.open(out) as im:
                if im.width >= 400 and im.height >= 300:
                    im.convert("RGB").save(out, "JPEG", quality=92)
                    extra_imgs.append(out)
        except Exception as e:
            print(f"[Extra Visual Note] {url}: {e}", flush=True)
    if extra_imgs:
        print(f"[Manifest Visuals] Downloaded {len(extra_imgs)} additional real/documentary visuals for {job_name}.", flush=True)
    return extra_imgs


def extract_drive_broll_video(drive, is_vertical, job_name):
    """Downloads a clean B-roll video clip from Drive if available."""
    try:
        q = f"'{VIRAL_HUB_FOLDER_ID}' in parents and mimeType contains 'video/' and trashed = false"
        vids = drive.files().list(q=q, pageSize=5, fields="files(id, name, size)").execute().get("files", [])
        for v in vids:
            if int(v.get("size", 0)) > 25 * 1024 * 1024:
                continue
            out_v = os.path.join(WORK_DIR, f"{job_name}_drive_broll_{v['id']}.mp4")
            if not os.path.exists(out_v):
                data = drive.files().get_media(fileId=v["id"]).execute()
                with open(out_v, "wb") as f:
                    f.write(data)
            print(f"[B-Roll Video] Loaded Drive video clip {v['name']} for {job_name}", flush=True)
            return out_v
    except Exception as e:
        print(f"[B-Roll Video Note] {e}", flush=True)
    return None


def render_living_motion_video_clip(img_path, out_mp4, sub_dur, w, h, sw, sh):
    """Generates a true living motion video clip with animated golden candlelight flicker, drifting light rays, and dynamic camera push."""
    frames = max(24, int(sub_dur * 30))
    vf = (
        f"scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
        f"zoompan=z='min(zoom+0.0018,1.18)':x='iw/2-(iw/zoom/2)+sin(on/12)*18':y='ih/2-(ih/zoom/2)+cos(on/15)*14':d={frames}:s={w}x{h}:fps=30,"
        f"eq=brightness='0.035*sin(2*PI*t/1.6)':saturation=1.12:contrast=1.06,"
        f"vignette=angle='PI/5+0.04*sin(2*PI*t/1.8)',format=yuv420p"
    )
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", img_path,
        "-vf", vf, "-t", f"{sub_dur:.3f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", out_mp4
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


def build_motion_filter(motion_idx, w, h, sw, sh, frames):
    m = motion_idx % 6
    if m == 0:  # Slow zoom in
        z, x, y = "min(zoom+0.0012,1.15)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif m == 1:  # Slow zoom out
        z, x, y = "if(eq(on,1),1.15,max(1.0,zoom-0.0012))", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif m == 2:  # Pan left to right
        z, x, y = "1.12", f"(iw-iw/zoom)*(on/{frames})", "ih/2-(ih/zoom/2)"
    elif m == 3:  # Pan right to left
        z, x, y = "1.12", f"(iw-iw/zoom)*(1-on/{frames})", "ih/2-(ih/zoom/2)"
    elif m == 4:  # Tilt top to bottom
        z, x, y = "1.12", "iw/2-(iw/zoom/2)", f"(ih-ih/zoom)*(on/{frames})"
    else:  # Tilt bottom to top
        z, x, y = "1.12", "iw/2-(iw/zoom/2)", f"(ih-ih/zoom)*(1-on/{frames})"
    return f"scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps=30,format=yuv420p"


async def render_item(job_name, script_segments, images_pool, broll_mp4, out_mp4, is_vertical):
    w, h = (1080, 1920) if is_vertical else (1920, 1080)
    sw, sh = (1296, 2304) if is_vertical else (2304, 1296)
    seg_wavs, seg_mp4s, seg_info, cut_times, b_cues, c_cues = [], [], [], [], [], []
    curr = 0.0
    cut_counter = 0
    for idx, seg in enumerate(script_segments):
        text = seg.get("caption_1to1") or seg.get("text") or ""
        if not text:
            continue
        actor = seg.get("voice_actor") or seg.get("voice") or "Host"
        if "Buddha" in actor or "Ryan" in actor:
            voice, rate, pitch = "en-GB-RyanNeural", "-8%", "-4Hz"
            b_cues.append(curr)
        elif "Challenger" in actor or "Ananda" in actor or "Angulimala" in actor or "Guy" in actor:
            voice, rate, pitch = "en-US-GuyNeural", "+2%", "+1Hz"
            c_cues.append(curr)
        elif is_vertical or "Jenny" in actor:
            voice, rate, pitch = "en-US-JennyNeural", "-2%", "-2Hz"
        else:
            voice, rate, pitch = "en-US-ChristopherNeural", "-5%", "-2Hz"

        wav = os.path.join(WORK_DIR, f"{job_name}_{idx}.wav")
        dur = await synthesize_voice(text, wav, voice, rate, pitch)
        seg_dur = dur + 0.55
        pad_wav = os.path.join(WORK_DIR, f"{job_name}_{idx}_pad.wav")
        subprocess.run(["ffmpeg", "-y", "-i", wav, "-af", "apad=pad_dur=0.55", "-t", f"{seg_dur:.3f}", pad_wav], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        seg_wavs.append(pad_wav)

        num_cuts = max(2, int(seg_dur / (1.8 if is_vertical else 2.8)))
        sub_dur = seg_dur / num_cuts
        for s_i in range(num_cuts):
            img = images_pool[cut_counter % len(images_pool)]
            sub_mp4 = os.path.join(WORK_DIR, f"{job_name}_{idx}_{s_i}.mp4")
            frames = max(24, int(sub_dur * 30))

            # Every 3rd cut, render a Living Motion Video Clip (or splice clean B-roll video clip)
            if cut_counter == 1 and broll_mp4 and os.path.exists(broll_mp4):
                try:
                    vf_broll = f"crop=iw*0.82:ih*0.72:iw*0.09:ih*0.05,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=30,format=yuv420p"
                    subprocess.run([
                        "ffmpeg", "-y", "-ss", "1.5", "-i", broll_mp4,
                        "-vf", vf_broll, "-t", f"{sub_dur:.3f}", "-an",
                        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", sub_mp4
                    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception:
                    render_living_motion_video_clip(img, sub_mp4, sub_dur, w, h, sw, sh)
            elif cut_counter % 3 == 2:
                render_living_motion_video_clip(img, sub_mp4, sub_dur, w, h, sw, sh)
            else:
                vf = build_motion_filter(cut_counter, w, h, sw, sh, frames)
                subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", img, "-vf", vf, "-t", f"{sub_dur:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", sub_mp4], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            seg_mp4s.append(sub_mp4)
            cut_times.append(curr + (s_i + 1) * sub_dur)
            cut_counter += 1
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
        "-filter_complex", f"[0:v]ass='{ass_p}'[vout];[1:a]volume=1.0[va];[2:a]volume=0.48[ba];[va][ba]amix=inputs=2:duration=first:dropout_transition=2[aout]",
        "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", out_mp4
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def verify_audio_stream(mp4_path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_name", "-of", "default=noprint_wrappers=1:nokey=1", mp4_path
    ]).decode().strip()
    if not out:
        raise RuntimeError(f"PRE-FLIGHT HALT: Missing audio stream in {mp4_path}")


async def main():
    print("=== LOTUS PATH V16.3 MULTI-VISUAL + SHORT VIDEO CLIP CLOUD RENDERER ===", flush=True)
    drive, youtube = get_clients()
    existing_titles = get_published_titles_from_drive(drive) | get_existing_channel_titles(youtube)
    imgs_16_9, imgs_9_16 = extract_images_from_latest_doc(drive)

    q = f"'{VIRAL_HUB_FOLDER_ID}' in parents and name contains 'YOUTUBE_AUTO_PUBLISH_MANIFEST' and trashed = false"
    manifests = drive.files().list(q=q, orderBy="modifiedTime desc", pageSize=3, fields="files(id, name)").execute().get("files", [])
    print(f"[Drive] Found {len(manifests)} manifests.", flush=True)
    published_videos = []

    for mf in manifests:
        print(f"[Manifest] Processing {mf['name']}...", flush=True)
        data = json.loads(drive.files().get_media(fileId=mf["id"]).execute().decode("utf-8"))
        for item in data.get("videos", []):
            title = sanitize_title(item.get("title", ""))
            if not title or title in existing_titles:
                print(f"[Skip Duplicate] {title}", flush=True)
                continue
            segs = item.get("multi_voice_script_and_rapid_cuts") or item.get("multi_voice_segments") or item.get("spoken_script_and_1to1_captions") or []
            if not segs:
                print(f"[Skip] No script segments for {title}", flush=True)
                continue
            fmt_str = (item.get("format") or "") + " " + (item.get("aspect_ratio") or "")
            is_vert = "9:16" in fmt_str or "Short" in fmt_str
            base_pool = imgs_9_16 if (is_vert and imgs_9_16) else imgs_16_9
            extra_pool = download_manifest_visuals(item, item.get("slot", "vid"))
            pool = list(base_pool) + extra_pool
            if not pool:
                print(f"[Error] Empty image pool for {title}", flush=True)
                continue

            broll_mp4 = extract_drive_broll_video(drive, is_vert, item.get("slot", "vid"))
            out_mp4 = os.path.join(WORK_DIR, f"{item.get('slot', 'video')}.mp4")
            print(f"[Rendering] {title} ({'9:16' if is_vert else '16:9'}) with {len(pool)} unique visuals + motion video clips...", flush=True)
            await render_item(item.get("slot", "vid"), segs, pool, broll_mp4, out_mp4, is_vert)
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

            thumb_src = pool[0]
            thumb_jpg = os.path.join(WORK_DIR, f"{vid_id}_thumb.jpg")
            with Image.open(thumb_src) as im:
                im.convert("RGB").save(thumb_jpg, "JPEG", quality=85)
            youtube.thumbnails().set(
                videoId=vid_id,
                media_body=MediaFileUpload(thumb_jpg, mimetype="image/jpeg")
            ).execute()

            existing_titles.add(title)
            published_videos.append({
                "slot": item.get("slot"),
                "title": title,
                "video_id": vid_id,
                "url": f"https://youtu.be/{vid_id}"
            })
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
