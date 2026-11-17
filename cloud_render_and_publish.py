#!/usr/bin/env python3
"""
Lotus Path V22.8 — Auto-Fetch Latest Renderer From Google Drive + Multi-Batch Catch-Up Queue (Up to 3 Long + 3 Short Per Run)
+ Deep Calm Natural Voiceover (en-US-AndrewNeural + Warm Chest EQ)
+ 8 Varied Cinema Camera Animations & 6 Varied Scene Transitions
+ 100% True 1.0x Normal Speed for Shorts (Zero atempo/setpts Speed-Up)
+ Public-Only YouTube Channel Inventory Check + GitHub Credit-Saver Pre-Check (--check-only)
+ Shorts Thumbnail Processing-Wait + 9:16 Primary API Thumbnail + 1.2s Poster Fix
"""

import os
import io
import re
import sys
import glob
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

from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

RENDERER_VERSION = "22.8"
VIRAL_HUB_FOLDER_ID = "1NsbZIgm8zLuJe3UqJ7K4d9RKmaVhajYl"
CHANNEL_ID = "UCiZOZiTl3tu-06mzgTBpDsw"
WORK_DIR = "/tmp/lotuspath_v22_8"
os.makedirs(WORK_DIR, exist_ok=True)

# Catch-up limits: if GitHub Actions only triggers once a day while all 3 8-hour schedules ran,
# publish up to 3 Long + 3 Short videos (all 3 batches) in a single run!
MAX_LONG_PER_RUN = int(os.environ.get("MAX_LONG_PER_RUN", "3"))
MAX_SHORT_PER_RUN = int(os.environ.get("MAX_SHORT_PER_RUN", "3"))
MANIFEST_LOOKBACK_LIMIT = int(os.environ.get("MANIFEST_LOOKBACK_LIMIT", "8"))

CANONICAL_TOPIC_SLUGS = [
    "akkosa", "bahiya", "sallatha", "sona", "madhupindika", "magandiya",
    "sabbasava", "alagaddupama", "kakacupama", "chappanakopama", "mallika",
    "angulimala", "kisagotami", "culapanthaka", "rohini", "khujjuttara",
    "patacara", "sigalovada", "karaniya", "mangala", "ratana", "kalama",
    "vyagghapajja", "parabhava", "vasala", "samannaphala", "mahaparinibbana",
    "satipatthana", "anapanasati", "dhammacakkappavattana", "anattalakkhana",
    "dvedhavitakka", "vitakkasanthana", "sedaka", "kodhana",
]


def get_drive_client_only():
    sa_info = json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"])
    drive_creds = service_account.Credentials.from_service_account_info(
        sa_info, scopes=["https://www.googleapis.com/auth/drive"]
    )
    return build("drive", "v3", credentials=drive_creds)


def bootstrap_latest_renderer_from_drive():
    """
    Automatically checks V8_INFINITE_REACH_VIRAL_HUB in Google Drive for the newest
    *_PERFECT_cloud_render_and_publish.py script and executes it so future audio,
    animation, or publishing upgrades in Drive take effect automatically without
    needing manual GitHub commits.
    """
    if os.environ.get("LOTUSPATH_DRIVE_BOOTSTRAPPED") == "1":
        return

    try:
        drive = get_drive_client_only()
        q = (
            f"'{VIRAL_HUB_FOLDER_ID}' in parents "
            f"and name contains 'PERFECT_cloud_render_and_publish.py' "
            f"and trashed = false"
        )
        files = drive.files().list(
            q=q, orderBy="modifiedTime desc", pageSize=1, fields="files(id, name, modifiedTime)"
        ).execute().get("files", [])
        if not files:
            return

        latest = files[0]
        raw_bytes = drive.files().get_media(fileId=latest["id"]).execute()
        code_text = raw_bytes.decode("utf-8", errors="replace")
        if "def main(" not in code_text or "GOOGLE_SERVICE_ACCOUNT_JSON" not in code_text:
            return

        latest_path = "/tmp/latest_drive_cloud_render_and_publish.py"
        with open(latest_path, "w", encoding="utf-8") as f:
            f.write(code_text)

        try:
            with open(os.path.abspath(__file__), "r", encoding="utf-8") as cur_f:
                cur_text = cur_f.read()
        except Exception:
            cur_text = ""

        if cur_text.strip() != code_text.strip():
            print(
                f"[Drive Auto-Update] Found newer renderer in Drive: {latest['name']} "
                f"(ID: {latest['id']}, modified: {latest.get('modifiedTime')}). Launching latest version...",
                flush=True
            )
            env = dict(os.environ)
            env["LOTUSPATH_DRIVE_BOOTSTRAPPED"] = "1"
            res = subprocess.run([sys.executable, latest_path] + sys.argv[1:], env=env)
            sys.exit(res.returncode)
        else:
            print(
                f"[Drive Auto-Update] Already running newest Drive renderer: {latest['name']} (v{RENDERER_VERSION}).",
                flush=True
            )
    except Exception as be:
        print(f"[Drive Auto-Update Note] Continuing with local script ({be})", flush=True)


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


def extract_sutta_code(title_str):
    m = re.search(r"\b(SN|MN|DN|AN|Ud|Dhp|Snp|Thag|Thig|Iti|Kp)\s*\d+(?:\.\d+)?\b", title_str or "", re.IGNORECASE)
    return m.group(0).upper().replace(" ", "") if m else None


def extract_topic_slugs(text_str):
    low = (text_str or "").lower()
    found = set()
    for slug in CANONICAL_TOPIC_SLUGS:
        if re.search(r"\b" + re.escape(slug) + r"\b", low):
            found.add(slug)
    return found


def get_existing_channel_state(youtube):
    titles = set()
    sutta_codes = set()
    topic_slugs = set()
    video_map = {}

    ch = youtube.channels().list(part="contentDetails,snippet", mine=True).execute()
    ch_item = ch["items"][0]
    print(f"[YouTube] Connected to: {ch_item['snippet']['title']} ({ch_item['id']})", flush=True)
    uploads_pl = ch_item["contentDetails"]["relatedPlaylists"]["uploads"]

    all_video_ids = []
    req = youtube.playlistItems().list(part="snippet", playlistId=uploads_pl, maxResults=50)
    while req:
        resp = req.execute()
        for item in resp.get("items", []):
            all_video_ids.append(item["snippet"]["resourceId"]["videoId"])
        req = youtube.playlistItems().list_next(req, resp)

    public_count = 0
    non_public_count = 0
    for i in range(0, len(all_video_ids), 50):
        batch_ids = all_video_ids[i:i + 50]
        vresp = youtube.videos().list(part="snippet,status", id=",".join(batch_ids)).execute()
        for v in vresp.get("items", []):
            vid_id = v["id"]
            t = v["snippet"]["title"]
            desc = v["snippet"].get("description", "")
            privacy = v.get("status", {}).get("privacyStatus", "unknown")
            upload_status = v.get("status", {}).get("uploadStatus", "unknown")
            code = extract_sutta_code(t) or extract_sutta_code(desc)

            if privacy == "public" and upload_status == "processed":
                public_count += 1
                titles.add(t)
                video_map[vid_id] = t
                if code:
                    sutta_codes.add(code)
                topic_slugs.update(extract_topic_slugs(t))
                print(f"  [PUBLIC LIVE] {vid_id} | Code={code} | {t}", flush=True)
            else:
                non_public_count += 1
                print(f"  [NON-PUBLIC ({privacy}/{upload_status}) — NOT BLOCKING] {vid_id} | Code={code} | {t}", flush=True)

    print(
        f"[YouTube] Channel Summary: {public_count} PUBLIC live videos, {non_public_count} non-public skipped "
        f"(Live Public Sutta codes: {sorted(sutta_codes)}, Live Topic Slugs: {sorted(topic_slugs)}).",
        flush=True
    )
    return titles, sutta_codes, topic_slugs, video_map


def extract_manifest_items(data):
    if data.get("videos"):
        return data["videos"]
    items = []
    if isinstance(data.get("long_video"), dict):
        lv = dict(data["long_video"])
        lv.setdefault("format", "16:9 Long")
        items.append(lv)
    if isinstance(data.get("short_video"), dict):
        sv = dict(data["short_video"])
        sv.setdefault("format", "9:16 Short")
        items.append(sv)
    return items


def check_has_unpublished_work(drive, existing_titles, existing_sutta_codes, existing_topic_slugs):
    q = f"'{VIRAL_HUB_FOLDER_ID}' in parents and name contains 'YOUTUBE_AUTO_PUBLISH_MANIFEST' and trashed = false"
    manifests = drive.files().list(
        q=q, orderBy="modifiedTime desc", pageSize=MANIFEST_LOOKBACK_LIMIT, fields="files(id, name)"
    ).execute().get("files", [])
    unpublished_count = 0
    seen_codes = set()
    for mf in manifests:
        data = json.loads(drive.files().get_media(fileId=mf["id"]).execute().decode("utf-8"))
        for item in extract_manifest_items(data):
            title = sanitize_title(item.get("title", ""))
            sutta_code = extract_sutta_code(title) or extract_sutta_code(item.get("sutta_code", ""))
            item_slugs = extract_topic_slugs(title)
            if item.get("canonical_story_slug"):
                item_slugs.add(item["canonical_story_slug"].lower().strip())
            if item.get("topic_slug"):
                item_slugs.add(item["topic_slug"].lower().strip())
            overlapping_slugs = item_slugs.intersection(existing_topic_slugs)
            dedup_key = sutta_code or title
            if (
                title
                and dedup_key not in seen_codes
                and title not in existing_titles
                and not (sutta_code and sutta_code in existing_sutta_codes)
                and not overlapping_slugs
            ):
                seen_codes.add(dedup_key)
                unpublished_count += 1
                print(f"[Pre-Check] Unpublished video #{unpublished_count} queued in {mf['name']}: {title} ({sutta_code})", flush=True)
    if unpublished_count > 0:
        print(f"[Pre-Check] Total unpublished videos queued across recent manifests: {unpublished_count}", flush=True)
        return True
    print("[Pre-Check] All videos in newest manifests are already public on YouTube. Skipping FFmpeg install to save GitHub credits!", flush=True)
    return False


def cleanup_temp_job_files(job_name):
    for pattern in [f"{job_name}_*", f"{job_name}.ass"]:
        for p in glob.glob(os.path.join(WORK_DIR, pattern)):
            try:
                os.remove(p)
            except Exception:
                pass


def load_bold_font(size_px):
    from PIL import ImageFont
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for c in candidates:
        if os.path.exists(c):
            try:
                return ImageFont.truetype(c, size_px)
            except Exception:
                pass
    return ImageFont.load_default()


def build_most_ctr_premium_thumbnail(src_img_path, out_jpg_path, hook_lines=None, render_text_overlay=True, is_vertical=False):
    from PIL import Image, ImageDraw, ImageEnhance
    target_w, target_h = (1080, 1920) if is_vertical else (1920, 1080)
    with Image.open(src_img_path) as im:
        im = im.convert("RGB")
        src_w, src_h = im.size
        scale = max(target_w / src_w, target_h / src_h)
        new_w, new_h = int(src_w * scale), int(src_h * scale)
        im = im.resize((new_w, new_h), Image.Resampling.LANCZOS)
        left = (new_w - target_w) // 2
        top = int((new_h - target_h) * 0.35) if (not is_vertical and src_h > src_w) else (new_h - target_h) // 2
        im = im.crop((left, top, left + target_w, top + target_h))

        im = ImageEnhance.Color(im).enhance(1.22)
        im = ImageEnhance.Contrast(im).enhance(1.16)
        im = ImageEnhance.Sharpness(im).enhance(1.28)

        if render_text_overlay and hook_lines:
            overlay = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
            odraw = ImageDraw.Draw(overlay)
            if not is_vertical:
                for x in range(int(target_w * 0.62)):
                    alpha = int(155 * ((1.0 - (x / (target_w * 0.62))) ** 1.45))
                    odraw.line([(x, 0), (x, target_h)], fill=(8, 14, 22, alpha))
            else:
                for y in range(int(target_h * 0.48)):
                    prog = 1.0 - (y / (target_h * 0.48))
                    alpha = int(165 * (prog ** 1.35))
                    odraw.line([(0, y), (target_w, y)], fill=(8, 14, 22, alpha))
            im = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")

            draw = ImageDraw.Draw(im)
            font_size = 124 if not is_vertical else 112
            font = load_bold_font(font_size)
            x_base = 88 if not is_vertical else 74
            y_base = int(target_h * 0.26) if not is_vertical else int(target_h * 0.15)
            line_step = int(font_size * 1.18)

            for idx, line in enumerate(hook_lines[:3]):
                line_str = line.upper().strip()
                y_pos = y_base + idx * line_step
                fill_col = (250, 247, 240) if idx == 0 else (255, 209, 102)
                for dx, dy in [(7, 7), (5, 5), (-4, 4), (4, -4), (0, 6)]:
                    draw.text((x_base + dx, y_pos + dy), line_str, font=font, fill=(8, 10, 14))
                draw.text((x_base, y_pos), line_str, font=font, fill=fill_col)

        im.save(out_jpg_path, "JPEG", quality=92, optimize=True)
        if os.path.getsize(out_jpg_path) > 1800000:
            im.save(out_jpg_path, "JPEG", quality=82, optimize=True)
    return out_jpg_path


def wait_for_video_processing(youtube, vid_id, max_wait_sec=90):
    start_t = time.time()
    while (time.time() - start_t) < max_wait_sec:
        try:
            resp = youtube.videos().list(part="processingDetails,status", id=vid_id).execute()
            items = resp.get("items", [])
            if items:
                proc_status = items[0].get("processingDetails", {}).get("processingStatus", "")
                if proc_status in ("succeeded", "failed", "terminated"):
                    print(f"[Processing Check] {vid_id} status={proc_status} ({time.time() - start_t:.1f}s)", flush=True)
                    return proc_status == "succeeded"
        except Exception as pe:
            print(f"[Processing Check Note] {vid_id}: {pe}", flush=True)
        time.sleep(5.0)
    print(f"[Processing Check] {vid_id} timed out after {max_wait_sec}s, proceeding with thumbnail set.", flush=True)
    return False


def upload_thumbnail_with_retry(youtube, vid_id, primary_jpg_path, fallback_jpg_path=None, is_vertical=False):
    wait_for_video_processing(youtube, vid_id, max_wait_sec=90 if is_vertical else 45)

    paths_to_try = [primary_jpg_path]
    if fallback_jpg_path and os.path.exists(fallback_jpg_path) and fallback_jpg_path != primary_jpg_path:
        paths_to_try.append(fallback_jpg_path)

    for p_idx, candidate_path in enumerate(paths_to_try):
        for attempt in range(1, 4):
            try:
                youtube.thumbnails().set(
                    videoId=vid_id,
                    media_body=MediaFileUpload(candidate_path, mimetype="image/jpeg")
                ).execute()
                print(
                    f"[MOST-CTR PREMIUM THUMBNAIL SET SUCCESS] https://youtu.be/{vid_id} -> "
                    f"{os.path.basename(candidate_path)} ({os.path.getsize(candidate_path):,} bytes)",
                    flush=True
                )
                return True
            except Exception as te:
                print(f"[Thumbnail Attempt {attempt}/3 on path #{p_idx+1} Note] ({vid_id}): {te}", flush=True)
                time.sleep(3.0)
    return False


def extract_images_from_doc_ids(drive, doc_ids_list, is_vertical, prefix="scene"):
    from PIL import Image
    if isinstance(doc_ids_list, str):
        doc_ids_list = [doc_ids_list]
    if not doc_ids_list:
        return []

    images_16_9 = []
    images_9_16 = []
    all_extracted = []
    global_idx = 0

    for target_doc_id in doc_ids_list:
        if not target_doc_id:
            continue
        print(f"[Drive Doc] Exporting {prefix} visuals from Doc ID: {target_doc_id}...", flush=True)
        html = drive.files().export(fileId=target_doc_id, mimeType="text/html").execute().decode("utf-8", errors="ignore")

        b64_matches = re.findall(r"data:image/(png|jpeg|jpg);base64,([A-Za-z0-9+/=]+)", html)
        if b64_matches:
            for ext, b64 in b64_matches:
                out = os.path.join(WORK_DIR, f"{target_doc_id}_{prefix}_{global_idx:02d}.jpg")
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
                    out = os.path.join(WORK_DIR, f"{target_doc_id}_{prefix}_{global_idx:02d}.jpg")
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
    print(f"[Drive Doc] Verified {prefix} Pool: {len(chosen)} {'9:16 vertical' if is_vertical else '16:9 widescreen'} frames.", flush=True)
    return chosen


def render_single_camera_shot(img_path, out_mp4, shot_dur, mode_idx, w, h, sw, sh, shot_style="wide"):
    """
    V22.8: 8 Varied Cinema Camera Animations + subtle vignette framing so every scene
    feels alive, smooth, and visually distinct.
    """
    frames = max(20, int(shot_dur * 30))
    if shot_style == "close":
        z = f"1.16+0.10*(on/{frames})"
        x = f"iw/2-(iw/zoom/2)+cos(on/22)*18"
        y = f"ih/2.25-(ih/zoom/2)+sin(on/26)*10"
    elif shot_style == "action_sweep":
        z = f"1.11+0.05*sin(on/20)"
        x = f"(iw-iw/zoom)*(on/{frames})"
        y = f"ih/2-(ih/zoom/2)+sin(on/20)*12"
    else:
        mode = mode_idx % 8
        if mode == 0:
            z = f"1.04+0.12*(on/{frames})"
            x = f"iw/2-(iw/zoom/2)+sin(on/26)*14"
            y = f"ih/2-(ih/zoom/2)"
        elif mode == 1:
            z = "1.12"
            x = f"(iw-iw/zoom)*(on/{frames})"
            y = f"ih/2-(ih/zoom/2)+cos(on/28)*10"
        elif mode == 2:
            z = f"1.16-0.12*(on/{frames})"
            x = f"iw/2-(iw/zoom/2)"
            y = f"ih/2-(ih/zoom/2)+sin(on/24)*10"
        elif mode == 3:
            z = f"1.10+0.06*(on/{frames})"
            x = f"(iw-iw/zoom)*(0.2+0.6*(on/{frames}))"
            y = f"(ih-ih/zoom)*(0.75-0.5*(on/{frames}))"
        elif mode == 4:
            z = "1.12"
            x = f"(iw-iw/zoom)*(1-on/{frames})"
            y = f"ih/2-(ih/zoom/2)+sin(on/28)*10"
        elif mode == 5:
            z = f"1.15-0.07*(on/{frames})"
            x = f"(iw-iw/zoom)*(0.8-0.6*(on/{frames}))"
            y = f"(ih-ih/zoom)*(0.25+0.5*(on/{frames}))"
        elif mode == 6:
            z = f"1.08+0.05*sin(3.14159*(on/{frames}))"
            x = f"iw/2-(iw/zoom/2)+cos(on/30)*10"
            y = f"ih/2-(ih/zoom/2)+sin(on/30)*10"
        else:
            z = f"1.11+0.04*(on/{frames})"
            x = f"iw/2-(iw/zoom/2)+sin(3.14159*(on/{frames}))*24"
            y = f"(ih-ih/zoom)*(0.7-0.4*(on/{frames}))"

    vf = (
        f"scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps=30,"
        f"eq=saturation=1.10:contrast=1.05,"
        f"vignette=PI/5.5,"
        f"format=yuv420p"
    )
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", img_path,
        "-vf", vf, "-t", f"{shot_dur:.3f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "19", out_mp4
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def render_pure_natural_cinema_clip(frame_paths, out_mp4, seg_dur, scene_idx, w, h, sw, sh):
    xfade_dur = 0.40
    target_beat = 2.20
    num_beats = max(2, min(6, int(round(seg_dur / target_beat))))
    beat_dur = round((seg_dur + (num_beats - 1) * xfade_dur) / num_beats, 3)

    styles = ["wide", "action_sweep", "wide", "close", "wide", "action_sweep"]
    beat_files = []
    for b_i in range(num_beats):
        f_path = frame_paths[b_i % len(frame_paths)]
        st = styles[(scene_idx + b_i) % len(styles)]
        b_mp4 = f"{out_mp4}_beat_{b_i}.mp4"
        render_single_camera_shot(f_path, b_mp4, beat_dur, scene_idx * 3 + b_i, w, h, sw, sh, shot_style=st)
        beat_files.append(b_mp4)

    curr_v = beat_files[0]
    curr_len = beat_dur
    transitions = ["dissolve", "smoothleft", "fade", "smoothup", "smoothright", "smoothdown"]
    for b_i in range(1, len(beat_files)):
        next_v = beat_files[b_i]
        merged_v = f"{out_mp4}_xf_{b_i}.mp4"
        offset = max(0.25, round(curr_len - xfade_dur, 3))
        tr = transitions[(scene_idx + b_i) % len(transitions)]
        try:
            subprocess.run([
                "ffmpeg", "-y", "-i", curr_v, "-i", next_v,
                "-filter_complex", f"[0:v][1:v]xfade=transition={tr}:duration={xfade_dur}:offset={offset},format=yuv420p[v]",
                "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "19", merged_v
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            subprocess.run([
                "ffmpeg", "-y", "-i", curr_v, "-i", next_v,
                "-filter_complex", f"[0:v][1:v]xfade=transition=fade:duration={xfade_dur}:offset={offset},format=yuv420p[v]",
                "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "19", merged_v
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        curr_v = merged_v
        curr_len = offset + beat_dur

    subprocess.run([
        "ffmpeg", "-y", "-i", curr_v,
        "-vf", f"fade=t=in:st=0:d=0.15,fade=t=out:st={max(0.1, seg_dur-0.15):.2f}:d=0.15,format=yuv420p",
        "-t", f"{seg_dur:.3f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "19", out_mp4
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def render_living_flow_scene_clip(frame_paths, out_mp4, seg_dur, scene_idx, w, h, sw, sh, clip_mode=None, is_vertical=False):
    render_pure_natural_cinema_clip(frame_paths, out_mp4, seg_dur, scene_idx, w, h, sw, sh)
    if len(frame_paths) >= 3:
        return "3-Keyframe Varied Cinema Clip (.mp4) [1.0x_normal_speed]"
    return "Multi-Angle Varied Cinema Clip (.mp4) [1.0x_normal_speed]"


async def synthesize_voice(text, out_wav, voice, rate, pitch):
    import edge_tts
    clean_text = re.sub(r"\s+", " ", (text or "").replace("<", "").replace(">", "")).strip()
    mp3 = out_wav + ".mp3"

    kwargs_attempt1 = {}
    if rate and rate not in ("+0%", "-0%", "0%"):
        kwargs_attempt1["rate"] = rate
    if pitch and pitch not in ("+0Hz", "-0Hz", "0Hz"):
        kwargs_attempt1["pitch"] = pitch

    attempts = [
        (voice, kwargs_attempt1, 0.2),
        (voice, {}, 1.0),
        ("en-US-AndrewNeural", {"rate": "-5%", "pitch": "-3Hz"}, 1.5),
        ("en-US-ChristopherNeural", {"rate": "-5%"}, 2.0),
        ("en-GB-RyanNeural", {"rate": "-5%"}, 2.5),
        ("en-US-JennyNeural", {"rate": "-4%"}, 3.0),
    ]

    last_err = None
    for att_idx, (cand_voice, cand_kwargs, delay_s) in enumerate(attempts, start=1):
        try:
            if os.path.exists(mp3):
                os.remove(mp3)
            if delay_s > 0.3:
                await asyncio.sleep(delay_s)
            comm = edge_tts.Communicate(clean_text, cand_voice, **cand_kwargs)
            await comm.save(mp3)
            if os.path.exists(mp3) and os.path.getsize(mp3) > 512:
                break
        except Exception as e:
            last_err = e
            print(f"  [TTS Retry {att_idx}/6] ({cand_voice} {cand_kwargs}): {e}", flush=True)

    if not (os.path.exists(mp3) and os.path.getsize(mp3) > 512):
        raise RuntimeError(f"TTS failed after 6 attempts for '{clean_text[:40]}...': {last_err}")

    warm_eq_af = (
        "highpass=f=75,"
        "equalizer=f=180:width_type=o:width=1.2:g=2.5,"
        "equalizer=f=3200:width_type=o:width=1.5:g=-1.5,"
        "acompressor=threshold=-20dB:ratio=2.5:attack=10:release=80,"
        "loudnorm=I=-15:TP=-1.5:LRA=9"
    )
    fallback_af = "acompressor=threshold=-18dB:ratio=3:attack=5:release=50,loudnorm=I=-14:TP=-1.5:LRA=11"

    try:
        subprocess.run([
            "ffmpeg", "-y", "-i", mp3,
            "-af", warm_eq_af,
            "-ar", "48000", "-ac", "2", out_wav
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        subprocess.run([
            "ffmpeg", "-y", "-i", mp3,
            "-af", fallback_af,
            "-ar", "48000", "-ac", "2", out_wav
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    dur = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", out_wav
    ]).decode("utf-8").strip()
    return float(dur)


def generate_natural_cinema_soundscape(duration_sec, cut_times, buddha_cues, challenger_cues, out_wav):
    sr = 48000
    total = int((duration_sec + 1.5) * sr)
    w = wave.open(out_wav, "w")
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(sr)
    random.seed(108)
    prev_n = 0.0
    prev_b = 0.0
    buf = bytearray()
    end_bell_t = max(0.0, duration_sec - 3.5)

    for i in range(total):
        t = i / sr
        bowl = (
            math.exp(-t * 0.68) * (
                0.28 * math.sin(2 * math.pi * 108 * t)
                + 0.16 * math.sin(2 * math.pi * 216 * t)
                + 0.10 * math.sin(2 * math.pi * 324 * t)
                + 0.18 * math.sin(2 * math.pi * 54 * t)
            )
            if t < 7.0 else 0.0
        )
        if t >= end_bell_t:
            dt_end = t - end_bell_t
            bowl += math.exp(-dt_end * 0.85) * 0.16 * (
                0.55 * math.sin(2 * math.pi * 432 * dt_end)
                + 0.45 * math.sin(2 * math.pi * 216 * dt_end)
            )

        lfo = 0.78 + 0.22 * math.sin(2 * math.pi * 0.10 * t)
        drone = lfo * (
            0.12 * math.sin(2 * math.pi * 108 * t)
            + 0.08 * math.sin(2 * math.pi * 162 * t)
            + 0.06 * math.sin(2 * math.pi * 216 * t)
            + 0.04 * math.sin(2 * math.pi * 324 * t)
        )

        raw_r = random.uniform(-1.0, 1.0)
        prev_n = 0.95 * prev_n + 0.05 * raw_r
        prev_b = 0.988 * prev_b + 0.012 * raw_r
        breeze = (prev_n * 0.05) + (prev_b * 0.08)

        cues = 0.0
        for bt in buddha_cues:
            dt = t - bt
            if 0.0 <= dt < 3.2:
                cues += math.exp(-dt * 1.35) * 0.16 * math.sin(2 * math.pi * 432.0 * dt)
        for ct in challenger_cues:
            dt = t - ct
            if 0.0 <= dt < 0.8:
                cues += math.exp(-dt * 4.8) * 0.18 * math.sin(2 * math.pi * 65.0 * dt)

        whoosh = 0.0
        for ct in cut_times:
            dt = t - ct
            if -0.18 <= dt <= 0.26:
                whoosh += math.exp(-((dt / 0.11) ** 2)) * prev_n * 0.12

        fade = min(1.0, max(0.0, ((total / sr) - t) / 1.2))
        vl = (bowl + drone + breeze + cues + whoosh) * fade * 0.42
        vr = (bowl * 0.96 + drone * 1.04 - breeze * 0.85 + cues + whoosh) * fade * 0.42
        buf.extend(struct.pack("<hh", max(-32767, min(32767, int(vl * 32767))), max(-32767, min(32767, int(vr * 32767)))))
        if len(buf) >= 65536:
            w.writeframesraw(buf)
            buf.clear()
    if buf:
        w.writeframesraw(buf)
    w.close()


def write_ass_captions(segments_info, out_ass, is_vertical, total_duration=54.0, hook_lines=None, cover_dur=1.20):
    px, py = (1080, 1920) if is_vertical else (1920, 1080)
    fs, mv = (64, 260) if is_vertical else (54, 95)
    lines = [
        f"[Script Info]\nScriptType: v4.00+\nPlayResX: {px}\nPlayResY: {py}\nScaledBorderAndShadow: yes\n\n"
        f"[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: CinemaFloat,DejaVu Sans,{fs},&H00FAF7F0,&H0066D1FF,&H00101010,&H60000000,-1,0,0,0,100,100,1,0,1,3.5,2.5,2,60,60,{mv},1\n"
        f"Style: ShortTopHook,DejaVu Sans,78,&H00FAF7F0,&H0066D1FF,&H00080A0E,&H80000000,-1,0,0,0,100,100,2,0,1,5.0,4.0,8,50,50,120,1\n\n"
        f"[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    ]

    def fmt(s):
        return f"{int(s//3600)}:{int((s%3600)//60):02d}:{s%60:05.2f}"

    if is_vertical and hook_lines:
        l1 = hook_lines[0].upper().strip() if len(hook_lines) > 0 else ""
        l2 = hook_lines[1].upper().strip() if len(hook_lines) > 1 else ""
        hook_ass_text = r"{\c&H00FAF7F0&}" + l1 + (r"\N{\c&H0066D1FF&}" + l2 if l2 else "")
        lines.append(f"Dialogue: 1,{fmt(cover_dur)},{fmt(max(cover_dur + 0.5, total_duration))},ShortTopHook,,0,0,0,,{hook_ass_text}\n")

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


async def render_item(job_name, script_segments, images_pool, clip_frames_pool, out_mp4, is_vertical, cover_jpg_path=None, hook_lines=None, multi_keyframe_indices=None):
    w, h = (1080, 1920) if is_vertical else (1920, 1080)
    sw, sh = (1296, 2304) if is_vertical else (2304, 1296)
    seg_wavs, seg_mp4s, seg_info, cut_times, b_cues, c_cues = [], [], [], [], [], []
    curr = 0.0
    cover_dur = 1.20 if (is_vertical and cover_jpg_path and os.path.exists(cover_jpg_path)) else 0.0

    scene_imgs = images_pool[1:] if len(images_pool) > len(script_segments) else images_pool
    pad_amount = 0.32 if is_vertical else 0.42
    mk_map = {}
    if multi_keyframe_indices:
        for pair_idx, s_idx in enumerate(multi_keyframe_indices):
            mk_map[s_idx] = [pair_idx * 2, pair_idx * 2 + 1]

    if cover_dur > 0.0:
        cover_frames = int(cover_dur * 30)
        cover_mp4 = os.path.join(WORK_DIR, f"{job_name}_cover_intro.mp4")
        cover_wav = os.path.join(WORK_DIR, f"{job_name}_cover_intro.wav")
        subprocess.run([
            "ffmpeg", "-y", "-loop", "1", "-i", cover_jpg_path,
            "-vf", (
                f"scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
                f"zoompan=z='1.0+0.03*(on/{cover_frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={cover_frames}:s={w}x{h}:fps=30,"
                f"format=yuv420p"
            ),
            "-t", f"{cover_dur:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", cover_mp4
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run([
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
            "-t", f"{cover_dur:.3f}", cover_wav
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        seg_mp4s.append(cover_mp4)
        seg_wavs.append(cover_wav)
        curr += cover_dur

    for idx, seg in enumerate(script_segments):
        text = seg.get("caption_1to1") or seg.get("narration") or seg.get("text") or ""
        if not text:
            continue
        actor = seg.get("voice_actor") or seg.get("voice") or "Host"
        if "Buddha" in actor or "Ryan" in actor:
            voice = "en-GB-RyanNeural"
            rate = "-6%"
            pitch = "-4Hz"
            b_cues.append(curr)
        elif "Challenger" in actor or "Kali" in actor or "Guy" in actor or "Bharadvaja" in actor or "Bahiya" in actor:
            voice = "en-US-GuyNeural"
            rate = "-4%"
            pitch = "-2Hz"
            c_cues.append(curr)
        elif "Jenny" in actor:
            voice = "en-US-JennyNeural"
            rate = "-4%"
            pitch = "-1Hz"
        else:
            voice = "en-US-AndrewNeural"
            rate = "-5%"
            pitch = "-3Hz"

        wav = os.path.join(WORK_DIR, f"{job_name}_{idx}.wav")
        dur = await synthesize_voice(text, wav, voice, rate, pitch)
        seg_dur = dur + pad_amount
        pad_wav = os.path.join(WORK_DIR, f"{job_name}_{idx}_pad.wav")
        subprocess.run(["ffmpeg", "-y", "-i", wav, "-af", f"apad=pad_dur={pad_amount}", "-t", f"{seg_dur:.3f}", pad_wav], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        seg_wavs.append(pad_wav)

        mapped_img = scene_imgs[min(idx, len(scene_imgs) - 1)]
        frame_paths = [mapped_img]
        clip_pair = seg.get("video_clip_pair") or mk_map.get(idx)
        if clip_pair and clip_frames_pool:
            for c_i in clip_pair:
                if 0 <= c_i < len(clip_frames_pool):
                    frame_paths.append(clip_frames_pool[c_i])

        clip_mode = seg.get("clip_mode") or seg.get("motion_style")
        scene_mp4 = os.path.join(WORK_DIR, f"{job_name}_generated_video_clip_{idx:02d}.mp4")
        applied_mode = render_living_flow_scene_clip(frame_paths, scene_mp4, seg_dur, idx, w, h, sw, sh, clip_mode=clip_mode, is_vertical=is_vertical)
        print(f"  [Scene {idx+1}/{len(script_segments)}] {applied_mode} -> {os.path.basename(scene_mp4)} ({len(frame_paths)} AI keyframes, {seg_dur:.1f}s)", flush=True)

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
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", vlist, "-c", "copy", raw_v], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", alist, "-c", "copy", full_a], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    print(f"  [1.0x Natural Speed Lock] Keeping exact 1.0x video and voiceover duration ({curr:.1f}s) with zero time-stretching.", flush=True)

    bed_a = os.path.join(WORK_DIR, f"{job_name}_bed.wav")
    ass_p = os.path.join(WORK_DIR, f"{job_name}.ass")
    generate_natural_cinema_soundscape(curr, cut_times[:-1], b_cues, c_cues, bed_a)
    write_ass_captions(seg_info, ass_p, is_vertical, total_duration=curr, hook_lines=hook_lines, cover_dur=cover_dur)

    duck_filter = (
        f"[0:v]ass='{ass_p}'[vout];"
        f"[1:a]asplit=2[vmain][vsc];"
        f"[2:a]volume=0.30[bed];"
        f"[bed][vsc]sidechaincompress=threshold=0.03:ratio=4:attack=25:release=350[ducked_bed];"
        f"[vmain][ducked_bed]amix=inputs=2:duration=first:dropout_transition=2[aout]"
    )
    fallback_filter = (
        f"[0:v]ass='{ass_p}'[vout];"
        f"[1:a]volume=1.0[va];[2:a]volume=0.28[ba];"
        f"[va][ba]amix=inputs=2:duration=first:dropout_transition=2[aout]"
    )

    def run_final_encode(filter_graph):
        cmd = [
            "ffmpeg", "-y", "-i", raw_v, "-i", full_a, "-i", bed_a,
            "-filter_complex", filter_graph,
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
        ]
        if is_vertical:
            mid_t = curr * 0.50
            q1_t = curr * 0.25
            q3_t = curr * 0.75
            cmd += [
                "-force_key_frames",
                f"00:00:00.000,00:00:00.500,00:00:01.000,00:00:01.200,00:00:{q1_t:05.2f},00:00:{mid_t:05.2f},00:00:{q3_t:05.2f}"
            ]
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", out_mp4]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    try:
        run_final_encode(duck_filter)
    except Exception as fe:
        print(f"[Audio Ducking Fallback] Using safe amix ({fe})", flush=True)
        run_final_encode(fallback_filter)


def verify_audio_stream(mp4_path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_name", "-of", "default=noprint_wrappers=1:nokey=1", mp4_path
    ]).decode().strip()
    if not out:
        raise RuntimeError(f"PRE-FLIGHT HALT: Missing audio stream in {mp4_path}")


async def main():
    bootstrap_latest_renderer_from_drive()

    check_only = "--check-only" in sys.argv
    print(
        f"=== LOTUS PATH V{RENDERER_VERSION} AUTO-DRIVE-SYNC + MULTI-BATCH CATCH-UP "
        f"(UP TO {MAX_LONG_PER_RUN} LONG + {MAX_SHORT_PER_RUN} SHORT PER RUN) ===",
        flush=True
    )
    drive, youtube = get_clients()
    existing_titles, existing_sutta_codes, existing_topic_slugs, video_map = get_existing_channel_state(youtube)

    if check_only:
        has_work = check_has_unpublished_work(drive, existing_titles, existing_sutta_codes, existing_topic_slugs)
        gh_out = os.environ.get("GITHUB_OUTPUT")
        if gh_out:
            with open(gh_out, "a", encoding="utf-8") as f:
                f.write(f"has_work={'true' if has_work else 'false'}\n")
        return

    q = f"'{VIRAL_HUB_FOLDER_ID}' in parents and name contains 'YOUTUBE_AUTO_PUBLISH_MANIFEST' and trashed = false"
    raw_manifests = drive.files().list(
        q=q, orderBy="modifiedTime desc", pageSize=MANIFEST_LOOKBACK_LIMIT, fields="files(id, name, modifiedTime)"
    ).execute().get("files", [])
    print(f"[Drive] Found recent manifests (newest first): {[m['name'] for m in raw_manifests]}", flush=True)

    # First pass: collect unique unpublished items from newest manifests first (so if the same batch
    # has V22_5, V22_6, V22_7 manifests, we pick the newest manifest version for that Sutta/video),
    # then reverse so we publish in chronological order (Batch 1 -> Batch 2 -> Batch 3)!
    queued_tasks = []
    queued_sutta_codes = set()
    queued_titles = set()
    queued_slugs = set()

    for mf in raw_manifests:
        try:
            data = json.loads(drive.files().get_media(fileId=mf["id"]).execute().decode("utf-8"))
        except Exception as me:
            print(f"[Manifest Read Note] {mf['name']}: {me}", flush=True)
            continue

        for item in extract_manifest_items(data):
            fmt_str = (item.get("format") or "") + " " + (item.get("aspect_ratio") or "") + " " + (item.get("type") or "")
            is_vert = "9:16" in fmt_str or "short" in fmt_str.lower()
            title = sanitize_title(item.get("title", ""))
            sutta_code = extract_sutta_code(title) or extract_sutta_code(item.get("sutta_code", ""))
            item_slugs = extract_topic_slugs(title)
            if item.get("canonical_story_slug"):
                item_slugs.add(item["canonical_story_slug"].lower().strip())
            if item.get("topic_slug"):
                item_slugs.add(item["topic_slug"].lower().strip())

            overlapping_live = item_slugs.intersection(existing_topic_slugs)
            if not title or title in existing_titles or (sutta_code and sutta_code in existing_sutta_codes) or overlapping_live:
                print(
                    f"[Skip Duplicate — Already Public on Channel] {title} "
                    f"(Code: {sutta_code}, Overlapping Topic Slugs: {sorted(overlapping_live)}) [from {mf['name']}]",
                    flush=True
                )
                continue

            if title in queued_titles or (sutta_code and sutta_code in queued_sutta_codes) or item_slugs.intersection(queued_slugs):
                continue

            queued_titles.add(title)
            if sutta_code:
                queued_sutta_codes.add(sutta_code)
            queued_slugs.update(item_slugs)
            queued_tasks.append((mf["name"], data, item, is_vert, title, sutta_code, item_slugs))

    # Reverse so older unpublished scheduled batches publish first, followed by the newest batch
    queued_tasks.reverse()
    print(f"[Queue] Found {len(queued_tasks)} unique unpublished video(s) ready to render and publish in this run.", flush=True)

    published_videos = []
    published_long_count = 0
    published_short_count = 0

    for task_idx, (mf_name, data, item, is_vert, title, sutta_code, item_slugs) in enumerate(queued_tasks, start=1):
        try:
            if is_vert and published_short_count >= MAX_SHORT_PER_RUN:
                print(f"[Cap Reached] Already published {published_short_count} Shorts in this run; deferring {title}.", flush=True)
                continue
            if not is_vert and published_long_count >= MAX_LONG_PER_RUN:
                print(f"[Cap Reached] Already published {published_long_count} Long videos in this run; deferring {title}.", flush=True)
                continue

            segs = (
                item.get("multi_voice_script_and_rapid_cuts")
                or item.get("multi_voice_segments")
                or item.get("scenes")
                or []
            )
            if not segs:
                print(f"[Skip] No script segments for {title} in {mf_name}", flush=True)
                continue

            doc_ids_list = (
                item.get("doc_ids")
                or item.get("visual_doc_ids")
                or ([item["doc_id"]] if item.get("doc_id") else (data.get("short_doc_ids") if is_vert else data.get("long_doc_ids")))
            )
            pool = extract_images_from_doc_ids(drive, doc_ids_list, is_vert, prefix=f"t{task_idx}_scene")
            if not pool:
                print(f"[Error] Empty image pool for {title} in {mf_name}", flush=True)
                continue

            clip_doc_ids = item.get("video_clip_doc_ids") or []
            clip_frames_pool = extract_images_from_doc_ids(drive, clip_doc_ids, is_vert, prefix=f"t{task_idx}_videoclip") if clip_doc_ids else []

            base_slot = item.get("slot") or item.get("id") or item.get("video_id_slug") or ("short_video" if is_vert else "long_video")
            slot_name = f"{base_slot}_{task_idx}"
            thumb_src = pool[0]
            hook_lines = item.get("thumbnail_text_lines") or (["STOP HELPING", "YOUR ENEMY"] if is_vert else ["GUARD YOUR", "OWN BALANCE"])
            render_overlay = item.get("render_ctr_text_overlay", True)
            mk_indices = item.get("multi_keyframe_scene_indices")

            if is_vert:
                thumb_vert_jpg = os.path.join(WORK_DIR, f"{slot_name}_most_ctr_vert_9x16.jpg")
                thumb_api_16x9_jpg = os.path.join(WORK_DIR, f"{slot_name}_most_ctr_api_16x9.jpg")
                build_most_ctr_premium_thumbnail(
                    thumb_src, thumb_vert_jpg, hook_lines=hook_lines, render_text_overlay=render_overlay, is_vertical=True
                )
                build_most_ctr_premium_thumbnail(
                    thumb_src, thumb_api_16x9_jpg, hook_lines=hook_lines, render_text_overlay=render_overlay, is_vertical=False
                )
                cover_for_video = thumb_vert_jpg
                primary_api_thumb = thumb_vert_jpg
                fallback_api_thumb = thumb_api_16x9_jpg
            else:
                thumb_16x9_jpg = os.path.join(WORK_DIR, f"{slot_name}_most_ctr_16x9.jpg")
                build_most_ctr_premium_thumbnail(
                    thumb_src, thumb_16x9_jpg, hook_lines=hook_lines, render_text_overlay=render_overlay, is_vertical=False
                )
                cover_for_video = None
                primary_api_thumb = thumb_16x9_jpg
                fallback_api_thumb = None

            out_mp4 = os.path.join(WORK_DIR, f"{slot_name}.mp4")
            print(
                f"[Rendering {task_idx}/{len(queued_tasks)} from {mf_name}] {title} "
                f"({'9:16 Short (1.0x Normal Speed)' if is_vert else '16:9 Long'}) with {len(pool)} scenes + {len(clip_frames_pool)} AI video-clip motion frames...",
                flush=True
            )
            await render_item(
                slot_name, segs, pool, clip_frames_pool, out_mp4, is_vert,
                cover_jpg_path=cover_for_video, hook_lines=hook_lines, multi_keyframe_indices=mk_indices
            )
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

            upload_thumbnail_with_retry(
                youtube, vid_id, primary_api_thumb,
                fallback_jpg_path=fallback_api_thumb, is_vertical=is_vert
            )

            if not is_vert:
                published_long_count += 1
            else:
                published_short_count += 1

            existing_titles.add(title)
            if sutta_code:
                existing_sutta_codes.add(sutta_code)
            existing_topic_slugs.update(item_slugs)
            published_videos.append({
                "slot": slot_name,
                "manifest": mf_name,
                "title": title,
                "video_id": vid_id,
                "url": f"https://youtu.be/{vid_id}"
            })
            cleanup_temp_job_files(slot_name)
        except Exception as ve:
            print(f"[Video Item Error] {item.get('title')} ({mf_name}): {ve}", flush=True)

    if published_videos:
        print(f"[Done] Successfully published {len(published_videos)} video(s): {[v['url'] for v in published_videos]}", flush=True)
    else:
        print("[Done] No new unpublished videos found in newest manifests.", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
