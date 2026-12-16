#!/opt/homebrew/bin/python3.13
"""
Assembles the 5 Cycles Metal GPU render chunks into BOTH 90-Second Native 4K (3840x2160, 24fps)
Master Cinema Deliverables:
1. deliverables/epang_palace_90s_4k_silent.mp4     (无旁白纯享电影版: 4K 24fps + 48kHz 秦代氛围原声)
2. deliverables/epang_palace_90s_4k_subtitled.mp4  (带字幕考据版: 4K 24fps + 纪录片旁白混音 + 烧录考据字幕)

Each chunk is smoothly converted to silky 24fps via motion-compensated optical flow interpolation
(`minterpolate`), upscaled/mastered cleanly to native 3840x2160 Lanczos with subtle micro-contrast
sharpening, 35mm cinema vignette & organic film grain, concatenated to an exact 2160-frame (90.00s)
master, and encoded with H.264 High Profile CRF 17 + 48kHz 256kbps AAC stereo.
"""
import os
import glob
import time
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
FRAMES_ROOT = os.path.join(PROJECT_DIR, "renders", "frames_4k")
AUDIO_DIR = os.path.join(PROJECT_DIR, "audio")
DELIV_DIR = os.path.join(PROJECT_DIR, "deliverables")
os.makedirs(DELIV_DIR, exist_ok=True)

# Exact frame counts summing to 2160 frames @ 24.000 fps = 90.000 seconds!
# (chunk_name, target_output_frames_at_24fps)
CHUNK_SPECS = [
    ("act1",  128),  # 0.000s - 5.333s  (22 Cycles frames -> 128 frames)
    ("act2",  170),  # 5.333s - 12.417s (57 Cycles frames -> 170 frames)
    ("act35", 998),  # 12.417s - 54.000s (167 Cycles frames -> 998 frames)
    ("act6",  444),  # 54.000s - 72.500s (55 Cycles frames -> 444 frames)
    ("act7",  420),  # 72.500s - 90.000s (69 Cycles frames -> 420 frames)
]


def build_chunk_mp4(spec):
    name, target_frames = spec
    t0 = time.time()
    src_dir = os.path.join(FRAMES_ROOT, name)
    pngs = sorted(glob.glob(os.path.join(src_dir, "f_*.png")))
    if not pngs:
        raise FileNotFoundError(f"No rendered PNGs in {src_dir}")

    seq_dir = os.path.join(FRAMES_ROOT, f"_seq_{name}")
    os.makedirs(seq_dir, exist_ok=True)
    for old in glob.glob(os.path.join(seq_dir, "*.png")):
        os.remove(old)
    for i, p in enumerate(pngs):
        os.symlink(p, os.path.join(seq_dir, f"img_{i:04d}.png"))

    out_seg = os.path.join(FRAMES_ROOT, f"seg_{name}_4k24.mp4")
    if os.path.exists(out_seg) and os.path.getsize(out_seg) > 1_000_000:
        print(f"[{name}] REUSING existing {out_seg}", flush=True)
        return out_seg
    target_dur = target_frames / 24.0
    # Slight pad on input fps calculation (N-1 intervals span target_dur so last frame hits end cleanly)
    eff_fps = max(1.0, (len(pngs) - 1) / target_dur)

    vf = (
        f"minterpolate=fps=24:mi_mode=mci:mc_mode=obmc:me_mode=bidir:me=epzs:vsbmc=1:mb_size=16,"
        f"scale=3840:2160:flags=lanczos,"
        f"unsharp=5:5:0.42:5:5:0.0,"
        f"vignette=PI/6.4,"
        f"noise=alls=3:allf=t+u"
    )
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-framerate", f"{eff_fps:.6f}",
        "-i", os.path.join(seq_dir, "img_%04d.png"),
        "-vf", vf,
        "-frames:v", str(target_frames),
        "-r", "24",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-profile:v", "high", "-level:v", "5.1",
        "-pix_fmt", "yuv420p",
        out_seg
    ]
    print(f"[{name}] Encoding {len(pngs)} Cycles frames -> {target_frames} frames ({target_dur:.2f}s @ 4K 24fps)...", flush=True)
    subprocess.run(cmd, check=True)
    print(f"[{name}] DONE in {time.time()-t0:.1f}s -> {out_seg}", flush=True)
    return out_seg


def main():
    t_all = time.time()
    # Encode all 5 chunks concurrently across Apple M5 CPU cores!
    with ThreadPoolExecutor(max_workers=5) as ex:
        segs = list(ex.map(build_chunk_mp4, CHUNK_SPECS))

    concat_txt = os.path.join(FRAMES_ROOT, "concat_list.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        for s in segs:
            f.write(f"file '{s}'\n")

    master_video_raw = os.path.join(FRAMES_ROOT, "epang_master_90s_4k_raw.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-f", "concat", "-safe", "0", "-i", concat_txt,
        "-c:v", "copy", master_video_raw
    ], check=True)

    # Lock exact 90.000s (2160 frames @ 24fps) with gentle cinema fade-to-black at 88.7s-90.0s
    master_video_only = os.path.join(FRAMES_ROOT, "epang_master_90s_4k_video_only.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-i", master_video_raw,
        "-vf", "tpad=stop_mode=clone:stop_duration=1.5,fade=t=out:st=88.7:d=1.3",
        "-frames:v", "2160", "-r", "24",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-profile:v", "high", "-level:v", "5.1", "-pix_fmt", "yuv420p",
        master_video_only
    ], check=True)
    print(f"LOCKED 90.00s (2160f) MASTER DONE in {time.time()-t_all:.1f}s", flush=True)

    # 1. Deliverable A: 90s 4K 无旁白纯享电影版 (Silent Narration + Atmospheric Qin Score)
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
    print("DELIVERED SILENT 4K MOVIE:", out_silent, flush=True)

    # 2. Deliverable B: 90s 4K 带字幕考据版 (Narrated + Burned-in Cinema ASS Subtitles)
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
    print("DELIVERED SUBTITLED 4K MOVIE:", out_sub, flush=True)

    shutil.copy2(os.path.join(AUDIO_DIR, "epang_90s.srt"), os.path.join(DELIV_DIR, "epang_palace_90s.srt"))
    print(f"ALL_4K_VIDEOS_DELIVERED in {time.time()-t_all:.1f}s", flush=True)


if __name__ == "__main__":
    main()
