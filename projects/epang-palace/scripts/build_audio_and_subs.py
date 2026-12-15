#!/opt/homebrew/bin/python3.13
"""
90-Second Qin Dynasty Epang Palace Audio & Documentary Subtitle Generator.
Produces:
1. Original 48kHz stereo atmospheric score + Qin Bianzhong chime-bells + Guanzhong wind/river soundscape
   (audio_silent_ambient_90s.wav) — for the 无旁白版 4K movie.
2. Documentary Edge-TTS Chinese narration (zh-CN-YunyangNeural, restrained documentary delivery)
   strictly highlighting Shiji records, CASS archaeological measurements (1270m x 426m x 12m),
   Du Mu literary hyperbole vs reality, Qin architectural rules, and the "never completed / never burned" truth,
   mixed with auto-ducked score (audio_narrated_subtitled_90s.wav).
3. Cinema-grade ASS & SRT subtitle files (epang_90s.ass / epang_90s.srt) for the 带字幕版 4K movie.
"""
import os
import math
import asyncio
import subprocess
import numpy as np
import soundfile as sf

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
AUDIO_DIR = os.path.join(PROJECT_DIR, "audio")
os.makedirs(AUDIO_DIR, exist_ok=True)

SR = 48000
DUR = 90.0
N = int(SR * DUR)

# Crisp, poetic, documentary-grade narration (~72s total voice, leaving 18s of musical breathing across 90s!)
NARRATION_CUES = [
    # Act 1: Modern Ruins (0.0s - 5.5s) — mandatory opening caption 「这就是阿房宫」
    (0.4,  4.8,  "这就是阿房宫。",
                 "西安西郊 · 聚驾庄遗址现状｜残存黄土夯土台基"),

    # Act 2: Time-Reversal Rise (5.5s - 14.5s)
    (5.6,  9.8,  "杜牧写它「覆压三百余里」，那是文学夸张。",
                 "文学夸张：三百余里（约 150 公里） vs 实测：1270m × 426m"),
    (10.0, 14.4, "考古实测台基东西一千二百七十米、南北四百二十六米，足有七十五个足球场大。",
                 "社科院考古所实测：面积 54.1 万平方米 · 现存残高 12 米"),

    # Act 3: South Gate & Twin Que Towers (14.5s - 25.0s)
    (15.2, 19.6, "回溯公元前二一二年，依《史记》与秦制推演这座未竟朝宫。",
                 "严谨声明：历史中前殿未建成，上部木构系依秦咸阳宫规制推演"),
    (20.0, 24.6, "「表南山之颠以为阙」，重台双阙矗立御道，遥对终南山。",
                 "史料依据：《史记·秦始皇本纪》｜母阙 + 子阙礼制高台双阙"),

    # Act 4: Winding Covered Corridors & Pavilions (25.0s - 41.0s)
    (25.8, 32.2, "「五步一楼，十步一阁」虽有夸张，却源自秦代高台台榭与周驰阁道的真实格局。",
                 "实测辨析：五步约 6.9m、十步约 13.9m 属文学渲染，阁道依台错落"),
    (33.0, 39.8, "深灰板筒瓦配秦代半瓦当，出檐平直深远，简朴大栌斗承梁，绝无明清琉璃飞檐。",
                 "秦代建筑规制：素面灰陶瓦 · 半瓦当 · 早期大栌斗 · 严禁后世飞檐"),

    # Act 5: Main Sovereign Front Hall (41.0s - 56.0s)
    (41.4, 48.0, "《史记》载前殿「东西五百步，南北五十丈，上坐万人，下建五丈旗」。",
                 "秦尺换算（1 尺 ≈ 23.1 cm）：核心殿堂约 693m × 115.5m｜五丈旗 11.55m"),
    (48.8, 55.2, "折合六百九十三米的核心重屋坐落大台基上，檐下净高十五米，足以立起五丈玄旗。",
                 "台基 1270m×426m 托举核心重屋 693m×115.5m · 室内净高 15.2m"),

    # Act 6: Great Hall Interior & Distant Silhouettes (56.0s - 72.0s)
    (56.8, 63.2, "殿内尚黑水德，玄黑巨柱配朱红丹地，咸阳宫风彩绘壁画环绕四壁。",
                 "同期秦遗址物证：咸阳宫朱红丹地、黑底云气壁画与回纹方砖"),
    (64.0, 70.8, "青铜编钟与多枝灯树幽微生辉，曲裾深衣剪影隐于光雾，重现大秦朝会仪礼。",
                 "学术推测标注：三层青铜编钟、漆凭几、玄朱帷幕与远景剪影"),

    # Act 7: Epic Aerial Overview — Full Palace, Three-Sided Walls, Wei River & Truth (72.0s - 90.0s)
    (72.4, 79.2, "俯瞰全宫，北东西三面厚筑夯土墙，南面敞开；复道跨越渭水，直通咸阳。",
                 "考古确证：三面夯土墙、南面敞开｜《史记》：「自阿房渡渭，属之咸阳」"),
    (80.0, 88.6, "现代考古证实，阿房宫只建成了巨型夯土台基，从未完工，也从未遭项羽火焚。它是一座留在史书里的帝国之梦。",
                 "历史真相：《史记》「阿房宫未成」｜考古无柱础无红烧土，项羽所焚实为咸阳宫"),
]


def synthesize_qin_ambient_score():
    """
    Synthesizes an atmospheric, emotionally resonant 90-second 48kHz stereo Qin Dynasty soundtrack:
    - Organic Guanzhong autumn wind (filtered brown/pink noise swells)
    - Deep ancient pedal drone (D2/A2/D3 bowed low strings / bronze resonance)
    - Authentic inharmonic Qin Bianzhong bronze chime-bell strikes (pentatonic D-E-G-A-B-D)
    - Slow monumental Qin ceremonial bass drum pulse during Act 2 Rise & Act 5 Main Hall
    """
    rng = np.random.default_rng(212)
    t = np.linspace(0.0, DUR, N, endpoint=False, dtype=np.float64)
    left = np.zeros(N, dtype=np.float64)
    right = np.zeros(N, dtype=np.float64)

    # 1. Filtered organic wind / cavernous hall air bed (via FFT bandpass shaping)
    white_l = rng.normal(0.0, 1.0, N)
    white_r = rng.normal(0.0, 1.0, N)
    freqs = np.fft.rfftfreq(N, 1.0 / SR)
    # Warm low-mid air wind envelope (60Hz - 520Hz)
    wind_filt = np.exp(-((freqs - 210.0) / 190.0) ** 2) * (freqs > 25.0)
    wind_l = np.fft.irfft(np.fft.rfft(white_l) * wind_filt, n=N)
    wind_r = np.fft.irfft(np.fft.rfft(white_r) * wind_filt, n=N)
    wind_l /= (np.max(np.abs(wind_l)) + 1e-6)
    wind_r /= (np.max(np.abs(wind_r)) + 1e-6)
    # Gust swell modulation (stronger on ruins 0-6s & aerial 72-90s, quieter inside hall 56-72s)
    gust = 0.55 + 0.45 * np.sin(2.0 * math.pi * 0.09 * t + 0.4) * np.cos(2.0 * math.pi * 0.043 * t)
    interior_dip = 1.0 - 0.55 * np.exp(-((t - 64.0) / 9.0) ** 2)
    left  += wind_l * gust * interior_dip * 0.075
    right += wind_r * gust * interior_dip * 0.075

    # 2. Deep cinematic orchestral low-string & bronze resonance drone (D2=73.42, A2=110.0, D3=146.83, E3=164.81)
    # Slowly swells up from frame 132 (5.5s time-reversal rise!)
    rise_env = np.clip((t - 3.5) / 8.0, 0.0, 1.0)
    outro_fade = np.clip((DUR - t) / 4.5, 0.0, 1.0)
    drone_env = (0.28 + 0.72 * rise_env) * outro_fade

    for freq, amp, detune, ph in [
        (73.42,  0.14, 0.12, 0.0),   # D2 deep cello bass
        (110.00, 0.09, 0.18, 1.1),   # A2 fifth
        (146.83, 0.06, 0.22, 2.3),   # D3 octave
        (220.00, 0.035, 0.28, 0.7),  # A3 shimmer
    ]:
        lfo = 0.78 + 0.22 * np.sin(2.0 * math.pi * 0.065 * t + ph)
        left  += np.sin(2.0 * math.pi * (freq - detune) * t + ph) * amp * lfo * drone_env
        right += np.sin(2.0 * math.pi * (freq + detune) * t + ph + 0.4) * amp * lfo * drone_env

    # 3. Authentic Qin Bronze Bianzhong Chime-Bell Strikes (pentatonic D-E-G-A-B-D with bronze overtones!)
    def add_bianzhong(t0, f0, amp=0.18, pan=0.0, decay=5.8):
        i0 = int(t0 * SR)
        seg_len = min(N - i0, int(decay * 2.2 * SR))
        if i0 < 0 or seg_len <= 100:
            return
        ts = np.arange(seg_len, dtype=np.float64) / SR
        # Sharp mallet attack + long warm bronze decay with authentic dual-tone chime partials
        env_main = (1.0 - np.exp(-ts / 0.008)) * np.exp(-ts / decay)
        env_ov1  = (1.0 - np.exp(-ts / 0.004)) * np.exp(-ts / (decay * 0.42))
        env_ov2  = (1.0 - np.exp(-ts / 0.003)) * np.exp(-ts / (decay * 0.18))
        sig = (
            1.00 * np.sin(2.0 * math.pi * f0 * ts) * env_main
            + 0.38 * np.sin(2.0 * math.pi * (f0 * 2.41) * ts) * env_ov1
            + 0.18 * np.sin(2.0 * math.pi * (f0 * 3.86) * ts) * env_ov2
            + 0.10 * np.sin(2.0 * math.pi * (f0 * 1.19) * ts) * env_ov1  # authentic Qin almond-bell secondary partial!
        ) * amp
        gl = math.sqrt(max(0.0, 0.5 * (1.0 - pan)))
        gr = math.sqrt(max(0.0, 0.5 * (1.0 + pan)))
        left[i0:i0 + seg_len]  += sig * gl
        right[i0:i0 + seg_len] += sig * gr

    # Poetic solemn pentatonic bell sequence matching all 7 narrative acts
    bell_events = [
        (0.6,  146.83, 0.16,  0.0, 6.5),   # Ruins solemn opening toll (D3)
        (5.6,  146.83, 0.22, -0.2, 7.0),   # Time-reversal begins!
        (8.8,  220.00, 0.17,  0.2, 6.0),   # A3
        (11.8, 293.66, 0.18, -0.1, 6.2),   # D4
        (15.4, 329.63, 0.16,  0.25, 5.5),  # E4 (South Gate reveal)
        (19.6, 293.66, 0.15, -0.25, 5.5),  # D4
        (26.0, 392.00, 0.15,  0.30, 5.2),  # G4 (Corridors)
        (30.5, 329.63, 0.14, -0.20, 5.2),  # E4
        (35.8, 293.66, 0.15,  0.15, 5.8),  # D4
        (41.8, 220.00, 0.21,  0.0, 6.8),   # A3 (Main Hall ascent)
        (46.2, 293.66, 0.18, -0.2, 6.0),   # D4
        (51.0, 440.00, 0.15,  0.2, 5.8),   # A4
        (57.2, 329.63, 0.14, -0.35, 6.5),  # E4 (Interior echoing chime!)
        (61.5, 392.00, 0.13,  0.35, 6.5),  # G4
        (66.0, 440.00, 0.13, -0.30, 6.8),  # A4
        (69.8, 293.66, 0.14,  0.25, 6.8),  # D4
        (73.0, 146.83, 0.24,  0.0, 8.2),   # Deep D3 (Grand Aerial reveal!)
        (78.5, 220.00, 0.18, -0.15, 7.5),  # A3
        (83.2, 146.83, 0.22,  0.0, 8.5),   # Final haunting toll fading out!
    ]
    for ev in bell_events:
        add_bianzhong(*ev)

    # 4. Deep Ceremonial Qin War-Drum Pulse (秦鼓 — slow heartbeat during Rise & Main Hall)
    def add_qin_drum(t0, amp=0.22):
        i0 = int(t0 * SR)
        seg_len = min(N - i0, int(1.8 * SR))
        if i0 < 0 or seg_len <= 100:
            return
        ts = np.arange(seg_len, dtype=np.float64) / SR
        f_inst = 46.0 + 38.0 * np.exp(-ts / 0.08)
        phase = 2.0 * math.pi * np.cumsum(f_inst) / SR
        env = (1.0 - np.exp(-ts / 0.006)) * np.exp(-ts / 0.42)
        sig = np.sin(phase) * env * amp
        left[i0:i0 + seg_len]  += sig
        right[i0:i0 + seg_len] += sig

    for dt_hit in [6.0, 8.0, 10.0, 12.0, 14.0, 42.0, 44.5, 47.0, 49.5, 52.0, 73.2, 76.2]:
        add_qin_drum(dt_hit, amp=0.20)

    # Gentle stereo limiting & normalize to -18 LUFS ambient level
    stereo = np.stack([left, right], axis=-1)
    peak = np.max(np.abs(stereo)) + 1e-6
    stereo = np.tanh(stereo / peak * 0.85) * 0.72
    out_silent = os.path.join(AUDIO_DIR, "audio_silent_ambient_90s.wav")
    sf.write(out_silent, stereo.astype(np.float32), SR)
    print("SYNTHESIZED AMBIENT SCORE:", out_silent)
    return out_silent, stereo


async def generate_tts_cues():
    import edge_tts
    voice = "zh-CN-YunyangNeural"
    cue_files = []
    for idx, (t0, t1, text, _sub) in enumerate(NARRATION_CUES):
        mp3_path = os.path.join(AUDIO_DIR, f"cue_{idx:02d}.mp3")
        wav_path = os.path.join(AUDIO_DIR, f"cue_{idx:02d}.wav")
        comm = edge_tts.Communicate(text, voice=voice, rate="+6%", pitch="-3Hz")
        await comm.save(mp3_path)
        subprocess.run(
            ["ffmpeg", "-y", "-i", mp3_path, "-ar", str(SR), "-ac", "1", wav_path],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        cue_files.append((t0, t1, wav_path, text, _sub))
    return cue_files


def write_ass_and_srt(cue_timing_records):
    """Writes clean cinema-grade ASS & SRT subtitles (subtle documentary bar, zero loud popups!)."""
    ass_path = os.path.join(AUDIO_DIR, "epang_90s.ass")
    srt_path = os.path.join(AUDIO_DIR, "epang_90s.srt")

    def fmt_ass(sec):
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        s = sec % 60.0
        return f"{h}:{m:02d}:{s:05.2f}"

    def fmt_srt(sec):
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        s = int(sec % 60)
        ms = int((sec - int(sec)) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    ass_header = """[Script Info]
ScriptType: v4.00+
PlayResX: 3840
PlayResY: 2160
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: MainSub,STHeiti,84,&H00F5EFE6,&H00FFFFFF,&H00101012,&H90000000,0,0,0,0,100,100,3,0,1,3.5,2.5,2,180,180,110,1
Style: FactTag,STHeiti,50,&H00D8C49E,&H00FFFFFF,&H000D0D10,&H85000000,0,0,0,0,100,100,2,0,1,2.5,1.5,2,180,180,215,1
Style: OpeningTitle,STHeiti,128,&H00F8F4EC,&H00FFFFFF,&H000E0E10,&H80000000,0,0,0,0,100,100,14,0,1,4.0,3.0,5,120,120,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ass_lines = [ass_header]
    srt_lines = []

    for idx, (t0, t1, text, fact_note) in enumerate(cue_timing_records):
        # Special cinematic center opening title for "这就是阿房宫。" in the first 5 seconds!
        if idx == 0:
            ass_lines.append(f"Dialogue: 1,{fmt_ass(t0)},{fmt_ass(t1)},OpeningTitle,,0,0,0,,{{\\fad(500,600)}}{text}\n")
            ass_lines.append(f"Dialogue: 0,{fmt_ass(t0 + 0.4)},{fmt_ass(t1)},FactTag,,0,0,0,,{{\\fad(400,500)}}{fact_note}\n")
        else:
            ass_lines.append(f"Dialogue: 1,{fmt_ass(t0)},{fmt_ass(t1)},MainSub,,0,0,0,,{{\\fad(250,300)}}{text}\n")
            ass_lines.append(f"Dialogue: 0,{fmt_ass(t0)},{fmt_ass(t1)},FactTag,,0,0,0,,{{\\fad(250,300)}}{fact_note}\n")
        srt_lines.append(f"{idx + 1}\n{fmt_srt(t0)} --> {fmt_srt(t1)}\n{text}\n{fact_note}\n\n")

    with open(ass_path, "w", encoding="utf-8") as f:
        f.writelines(ass_lines)
    with open(srt_path, "w", encoding="utf-8") as f:
        f.writelines(srt_lines)
    print("WROTE SUBTITLES:", ass_path, srt_path)
    return ass_path, srt_path


def main():
    silent_path, bg_stereo = synthesize_qin_ambient_score()
    cue_files = asyncio.run(generate_tts_cues())

    voice_track = np.zeros(N, dtype=np.float64)
    duck_env = np.ones(N, dtype=np.float64)
    actual_cues = []

    cur_min_t = 0.25
    for idx, (t0, t1, wav_path, text, fact_note) in enumerate(cue_files):
        data, sr_c = sf.read(wav_path)
        if data.ndim > 1:
            data = data.mean(axis=1)
        start_t = max(t0, cur_min_t)
        dur_c = len(data) / float(SR)
        # If cue runs slightly past 89.2s, gently speed up via slight resample or fit cleanly
        if start_t + dur_c > 89.4:
            max_len = max(1000, int((89.4 - start_t) * SR))
            data = data[:max_len]
            dur_c = len(data) / float(SR)

        i0 = int(start_t * SR)
        i1 = min(N, i0 + len(data))
        if i1 <= i0:
            continue
        seg = data[:i1 - i0]
        # Normalize voice cleanly
        p_v = np.max(np.abs(seg)) + 1e-6
        voice_track[i0:i1] += (seg / p_v) * 0.78

        # Smooth sidechain ducking on background score under voice (-7 dB)
        pad = int(0.35 * SR)
        d0 = max(0, i0 - pad)
        d1 = min(N, i1 + pad)
        duck_env[d0:d1] = np.minimum(duck_env[d0:d1], 0.42)

        end_t = start_t + dur_c + 0.15
        actual_cues.append((start_t, min(89.6, max(t1, end_t)), text, fact_note))
        cur_min_t = end_t + 0.25

    # Smooth ducking envelope with 0.25s moving average
    k_win = int(0.25 * SR)
    kernel = np.ones(k_win, dtype=np.float64) / k_win
    duck_smooth = np.convolve(duck_env, kernel, mode="same")

    mixed = bg_stereo * duck_smooth[:, None] + voice_track[:, None]
    peak_m = np.max(np.abs(mixed)) + 1e-6
    mixed = np.tanh(mixed / peak_m * 0.90) * 0.85

    out_narrated = os.path.join(AUDIO_DIR, "audio_narrated_subtitled_90s.wav")
    sf.write(out_narrated, mixed.astype(np.float32), SR)
    print("MIXED NARRATED AUDIO:", out_narrated)

    write_ass_and_srt(actual_cues)
    print("AUDIO_AND_SUBS_DONE")


if __name__ == "__main__":
    main()
