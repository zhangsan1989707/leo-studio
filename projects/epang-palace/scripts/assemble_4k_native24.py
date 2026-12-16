#!/opt/homebrew/bin/python3.13
"""
Assembles the native 2160-frame (90.000s @ 24.000fps) Cycles PNG sequence in renders/frames_native24/
into BOTH 4K Master Cinema Deliverables WITHOUT any optical-flow minterpolate ghosting/warping:
  1. deliverables/epang_palace_90s_4k_silent.mp4
  2. deliverables/epang_palace_90s_4k_subtitled.mp4
Backs up previous deliverables to deliverables/_backup_minterpolate/ before overwriting,
and automatically syncs all final deliverables + covers + SRT to leo-studio/out/epang-palace/.
"""
import os
import sys
import time
import shutil
import subprocess

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
STUDIO_ROOT = os.path.dirname(os.path.dirname(PROJECT_DIR))
FRAMES_DIR = os.path.join(PROJECT_DIR, "renders", "frames_native24")
AUDIO_DIR = os.path.join(PROJECT_DIR, "audio")
DELIV_DIR = os.path.join(PROJECT_DIR, "deliverables")
BACKUP_DIR = os.path.join(DELIV_DIR, "_backup_minterpolate")
STD_OUT_DIR = os.path.join(STUDIO_ROOT, "out", "epang-palace")
os.makedirs(DELIV_DIR, exist_ok=True)


def verify_all_frames():
    missing = []
    for f in range(1, 2161):
        p = os.path.join(FRAMES_DIR, f"frame_{f:04d}.png")
        if not (os.path.exists(p) and os.path.getsize(p) > 200_000):
            missing.append(f)
    if missing:
        print(f"ERROR: Missing or incomplete {len(missing)} frames (first 10: {missing[:10]})", file=sys.stderr)
        sys.exit(1)
    print("Verified all 2160/2160 native Cycles frames present and valid.", flush=True)


def backup_old_deliverables():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    for fname in ("epang_palace_90s_4k_silent.mp4", "epang_palace_90s_4k_subtitled.mp4"):
        src = os.path.join(DELIV_DIR, fname)
        dst = os.path.join(BACKUP_DIR, fname)
        if os.path.exists(src) and not os.path.exists(dst):
            shutil.copy2(src, dst)
            print(f"Backed up previous {fname} -> {dst}", flush=True)


def sync_to_standard_out():
    os.makedirs(STD_OUT_DIR, exist_ok=True)
    sync_files = [
        "epang_palace_90s_4k_silent.mp4",
        "epang_palace_90s_4k_subtitled.mp4",
        "epang_palace_90s.srt",
        "cover_01_ruins_vs_palace_4k.png",
        "cover_02_main_hall_lowangle_4k.png",
        "cover_03_aerial_panorama_4k.png",
    ]
    for fname in sync_files:
        src = os.path.join(DELIV_DIR, fname)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(STD_OUT_DIR, fname))
    # Default workbench cover thumbnail (cover.png)
    main_cover = os.path.join(DELIV_DIR, "cover_01_ruins_vs_palace_4k.png")
    if os.path.exists(main_cover):
        shutil.copy2(main_cover, os.path.join(STD_OUT_DIR, "cover.png"))
    print(f"SYNCED ALL DELIVERABLES TO STANDARD OUT: {STD_OUT_DIR}", flush=True)


def main():
    t0 = time.time()
    verify_all_frames()
    backup_old_deliverables()

    master_video_only = os.path.join(FRAMES_DIR, "epang_master_90s_4k_native24_video_only.mp4")

    # Pure native 24fps master: ZERO minterpolate, ZERO frame blending, ZERO optical-flow warping!
    vf = (
        "scale=3840:2160:flags=lanczos,"
        "unsharp=5:5:0.42:5:5:0.0,"
        "vignette=PI/6.4,"
        "noise=alls=3:allf=t+u,"
        "fade=t=out:st=88.7:d=1.3"
    )
    print("Encoding native 24fps 4K video-only master (2160 frames, 90.000s)...", flush=True)
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-framerate", "24",
        "-start_number", "1",
        "-i", os.path.join(FRAMES_DIR, "frame_%04d.png"),
        "-vf", vf,
        "-frames:v", "2160",
        "-r", "24",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-profile:v", "high", "-level:v", "5.1",
        "-pix_fmt", "yuv420p",
        master_video_only
    ], check=True)
    print(f"Video-only master ready in {(time.time()-t0)/60:.1f}m -> {master_video_only}", flush=True)

    # 1. Deliverable A: 90s 4K 无旁白纯享电影版
    audio_silent = os.path.join(AUDIO_DIR, "audio_silent_ambient_90s.wav")
    out_silent = os.path.join(DELIV_DIR, "epang_palace_90s_4k_silent.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-i", master_video_only,
        "-i", audio_silent,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
        "-movflags", "+faststart", "-shortest",
        out_silent
    ], check=True)
    print("DELIVERED NATIVE-24FPS SILENT 4K:", out_silent, flush=True)

    # 2. Deliverable B: 90s 4K 带字幕考据版
    audio_narr = os.path.join(AUDIO_DIR, "audio_narrated_subtitled_90s.wav")
    ass_path = os.path.join(AUDIO_DIR, "epang_90s.ass")
    out_sub = os.path.join(DELIV_DIR, "epang_palace_90s_4k_subtitled.mp4")
    ass_esc = ass_path.replace("\\", "/").replace(":", "\\:")
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-i", master_video_only,
        "-i", audio_narr,
        "-vf", f"ass='{ass_esc}'",
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17",
        "-profile:v", "high", "-level:v", "5.1",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
        "-movflags", "+faststart", "-shortest",
        out_sub
    ], check=True)
    print("DELIVERED NATIVE-24FPS SUBTITLED 4K:", out_sub, flush=True)

    # Sync all deliverables + covers + SRT to standard leo-studio/out/epang-palace/
    sync_to_standard_out()

    # Final ffprobe verification
    for path in (out_silent, out_sub):
        res = subprocess.run([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate,nb_frames,duration",
            "-of", "default=noprint_wrappers=1", path
        ], capture_output=True, text=True, check=True)
        print(f"=== FFPROBE {os.path.basename(path)} ===\n{res.stdout.strip()}", flush=True)

    print(f"ALL NATIVE-24FPS 4K DELIVERABLES COMPLETE in {(time.time()-t0)/60:.1f}m", flush=True)


if __name__ == "__main__":
    main()
