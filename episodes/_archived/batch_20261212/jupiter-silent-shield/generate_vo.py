#!/opt/homebrew/bin/python3.13
"""Synthesize warm Chinese narrator voiceover for jupiter-silent-shield via Edge-TTS."""

import asyncio
import json
import subprocess
from pathlib import Path

import edge_tts

EP_DIR = Path(__file__).resolve().parent
VO_DIR = EP_DIR / "vo_clips"
VO_DIR.mkdir(parents=True, exist_ok=True)

VOICE = "zh-CN-YunxiNeural"
RATE = "+4%"

BEATS = [
    {
        "id": "b01",
        "chapter": "宇宙尺度 · 01",
        "headline": "如果没有木星，地球活不到今天",
        "narration": "你每天醒来，阳光刚好，平安无事。但很少有人知道，四十五亿年来，一直有一颗沉默的巨星替地球挡着枪。",
        "sub": "四十五亿年来，一颗沉默的巨星\n一直在替地球挡下来自深空的撞击",
        "highlight": "沉默的巨星",
    },
    {
        "id": "b02",
        "chapter": "引力屏障 · 02",
        "headline": "318 倍地球质量的「清道夫」",
        "narration": "木星的质量，是地球的三百一十八倍。它就像太阳系的引力盾牌，把无数冲向内太阳系的彗星，提前吸进自己怀里。",
        "sub": "木星质量是地球的 318 倍\n把冲向内太阳系的彗星提前吸进怀里",
        "highlight": "318 倍",
    },
    {
        "id": "b03",
        "chapter": "1994 真实记录 · 03",
        "headline": "苏梅克-列维九号彗星撞击",
        "narration": "人类亲眼见证过最震撼的一次，发生在1994年7月。苏梅克列维九号彗星，被木星的潮汐力硬生生撕成二十一块碎片。",
        "sub": "1994年7月 · 苏梅克-列维九号彗星\n被木星潮汐力撕成 21 块碎片",
        "highlight": "21 块碎片",
    },
    {
        "id": "b04",
        "chapter": "连续六天撞击 · 04",
        "headline": "每秒 60 公里的致命连环撞",
        "narration": "它们排成一列珍珠，以每秒六十公里的速度，连续六天，一头砸进木星南半球。",
        "sub": "以每秒 60 公里的速度\n连续六天，接连撞入木星南半球",
        "highlight": "60 公里",
    },
    {
        "id": "b05",
        "chapter": "毁灭级能量 · 05",
        "headline": "一个伤疤，装得下整个地球",
        "narration": "最大的一块碎片，释放的能量相当于六万亿吨TNT，约为全球核武库总和的六百倍。留下的黑色伤疤，比整个地球还大。",
        "sub": "单次撞击能量 ≈ 6 万亿吨 TNT\n留下的黑色伤疤，直径超过整个地球",
        "highlight": "超过整个地球",
    },
    {
        "id": "b06",
        "chapter": "如果撞向地球 · 06",
        "headline": "它替我们接下了这一击",
        "narration": "如果当年这串彗星没有被木星拦下，而是撞在地球上，足以在几天之内改写整个人类文明。",
        "sub": "如果当年没有木星拦下这一击\n足以在几天内改写整个人类文明",
        "highlight": "改写整个人类文明",
    },
    {
        "id": "b07",
        "chapter": "沉默的守护 · 07",
        "headline": "满身坑洼，却从不邀功",
        "narration": "可木星什么也没说。它只是带着满身伤痕，继续安静地绕着太阳公转，把晴朗的天空留给了几亿公里外的地球。",
        "sub": "它带着满身伤痕，继续安静公转\n把晴朗的天空留给了几亿公里外的我们",
        "highlight": "满身伤痕",
    },
    {
        "id": "b08",
        "chapter": "生活里的木星 · 08",
        "headline": "哪有什么理所当然的晴天",
        "narration": "生活里也是这样。那些你以为理所当然的风平浪静，往往是因为有人站在你看不见的轨道上，默默替你接住了陨石。",
        "sub": "你以为理所当然的风平浪静\n往往是有人在暗处，替你接住了陨石",
        "highlight": "替你接住了陨石",
    },
    {
        "id": "b09",
        "chapter": "致替你挡过风的人 · 09",
        "headline": "今晚，发一句晚安吧",
        "narration": "父母藏起来的体检单，伴侣咽回去的委屈，朋友不动声色的托底。今晚，给那个替你挡过风的人，发一句晚安吧。",
        "sub": "今晚，给那个替你挡过风的人\n发一句晚安吧",
        "highlight": "发一句晚安吧",
    },
]


def probe_dur(p: Path) -> float:
    out = subprocess.check_output(
        ["/opt/homebrew/bin/ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(p)],
        text=True,
    ).strip()
    return float(out)


async def synth_all():
    timeline = []
    cur_t = 0.35  # 0.35s clean breath-in
    for b in BEATS:
        mp3 = VO_DIR / f"{b['id']}.mp3"
        comm = edge_tts.Communicate(b["narration"], voice=VOICE, rate=RATE)
        await comm.save(str(mp3))
        dur = probe_dur(mp3)
        pad = 0.55 if b["id"] in ("b06", "b07", "b08") else (1.4 if b["id"] == "b09" else 0.32)
        entry = {
            **b,
            "audio": str(mp3),
            "audio_dur": round(dur, 3),
            "start_sec": round(cur_t, 3),
            "end_sec": round(cur_t + dur + pad, 3),
        }
        timeline.append(entry)
        cur_t += dur + pad
        print(f"  ✓ {b['id']} ({dur:.2f}s) -> [{entry['start_sec']:.2f}s .. {entry['end_sec']:.2f}s]")

    out_json = EP_DIR / "vo_timeline.json"
    out_json.write_text(json.dumps({"total_sec": round(cur_t, 3), "beats": timeline}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {out_json} (total={cur_t:.2f}s)")


if __name__ == "__main__":
    asyncio.run(synth_all())
