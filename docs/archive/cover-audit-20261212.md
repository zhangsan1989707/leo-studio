# 未发布视频封面批量评分与重做汇总（2026-12-12）

- **扫描范围**：`out/` 下全部未发布视频目录（排除 `已发布/`、`归档/`、`_references/`、`analytics/`、`articles/`、`_samples-20261211/`、`zz-bench/`），共 **68** 条
- **四项全过（4/4）**：**5** 条
- **低分重做（任一项不过）**：**63** 条（全部写入 `out/<slug>/cover-rework-20261212.png`，原封面零覆盖）
- **失败/跳过**：**0** 条
- **分项通过率**：200px可读 `45/68` · 0.3秒懂 `32/68` · 安全区 `42/68` · 真实截图 `55/68`

## 前后对比拼图

- `docs/cover-audit-20261212-collage-1.png`
- `docs/cover-audit-20261212-collage-2.png`
- `docs/cover-audit-20261212-collage-3.png`
- `docs/cover-audit-20261212-collage-4.png`
- `docs/cover-audit-20261212-collage-5.png`
- `docs/cover-audit-20261212-collage-6.png`

## 全量 68 条逐条评分与重做清单

| # | Slug | 原封面规格 | 200px可读 | 0.3秒懂 | 安全区 | 真实截图 | 总分 | 扣分原因 | 处理结果 | 新封面 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `appflowy-notion-alt` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/appflowy-notion-alt/cover-rework-20261212.png` |
| 2 | `artcraft-ai-director` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/artcraft-ai-director/cover-rework-20261212.png` |
| 3 | `bayesian-mindset-update` | 1080×1920 | ❌ | ✅ | ❌ | ✅ | 2/4 | 200px对比度/清晰度偏低(std=39,dyn=113,edge=11.5)；比例1080×1920不符3:4或6:7安全区 | 已重做（channels_psych） | `out/bayesian-mindset-update/cover-rework-20261212.png` |
| 4 | `benjamin-franklin-13-virtues` | 1080×1440 | ✅ | ✅ | ✅ | ❌ | 3/4 | 旧result纯色块模板无真实截图 | 已重做（channels_science） | `out/benjamin-franklin-13-virtues/cover-rework-20261212.png` |
| 5 | `blizzard-mindset-trap` | 1080×1440 | ❌ | ✅ | ✅ | ✅ | 3/4 | 200px对比度/清晰度偏低(std=41,dyn=63,edge=8.7) | 已重做（channels_psych） | `out/blizzard-mindset-trap/cover-rework-20261212.png` |
| 6 | `blue-firework-just-right` | 1280×720 | ❌ | ❌ | ❌ | ✅ | 1/4 | 200px对比度/清晰度偏低(std=29,dyn=51,edge=11.8)；横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_science） | `out/blue-firework-just-right/cover-rework-20261212.png` |
| 7 | `brain-memory-filter-amygdala` | 1080×1260 | ✅ | ✅ | ✅ | ✅ | 4/4 | - | 通过（无需重做） | - |
| 8 | `bridge-expansion-joint` | 1080×1920 | ✅ | ✅ | ❌ | ✅ | 3/4 | 比例1080×1920不符3:4或6:7安全区 | 已重做（channels_science） | `out/bridge-expansion-joint/cover-rework-20261212.png` |
| 9 | `calendar-365-as-1-day` | 1280×720 | ✅ | ❌ | ❌ | ✅ | 2/4 | 横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_psych） | `out/calendar-365-as-1-day/cover-rework-20261212.png` |
| 10 | `cancer-sugar-overdrive` | 1080×1260 | ✅ | ✅ | ✅ | ✅ | 4/4 | - | 通过（无需重做） | - |
| 11 | `crossdesk-remote` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/crossdesk-remote/cover-rework-20261212.png` |
| 12 | `decision-fatigue-trap` | 1080×1440 | ✅ | ✅ | ✅ | ❌ | 3/4 | 旧hook纯色块模板无真实截图 | 已重做（channels_psych） | `out/decision-fatigue-trap/cover-rework-20261212.png` |
| 13 | `dodder-keep-your-roots` | 1280×720 | ❌ | ❌ | ❌ | ✅ | 1/4 | 200px对比度/清晰度偏低(std=35,dyn=104,edge=8.5)；横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_psych） | `out/dodder-keep-your-roots/cover-rework-20261212.png` |
| 14 | `dopamine-baseline-trap` | 1080×1920 | ❌ | ✅ | ❌ | ✅ | 2/4 | 200px对比度/清晰度偏低(std=38,dyn=108,edge=10.0)；比例1080×1920不符3:4或6:7安全区 | 已重做（channels_psych） | `out/dopamine-baseline-trap/cover-rework-20261212.png` |
| 15 | `dsh-go-mobile` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/dsh-go-mobile/cover-rework-20261212.png` |
| 16 | `dsh-tutorial-pro` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/dsh-tutorial-pro/cover-rework-20261212.png` |
| 17 | `earth-magnetic-shield` | 1080×1920 | ✅ | ✅ | ❌ | ✅ | 3/4 | 比例1080×1920不符3:4或6:7安全区 | 已重做（channels_science） | `out/earth-magnetic-shield/cover-rework-20261212.png` |
| 18 | `feynman-learning-method` | 1080×1440 | ✅ | ✅ | ✅ | ❌ | 3/4 | 旧result纯色块模板无真实截图 | 已重做（channels_science） | `out/feynman-learning-method/cover-rework-20261212.png` |
| 19 | `finger-trap-white-bear` | 1280×720 | ❌ | ❌ | ❌ | ✅ | 1/4 | 200px对比度/清晰度偏低(std=36,dyn=90,edge=10.8)；横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_psych） | `out/finger-trap-white-bear/cover-rework-20261212.png` |
| 20 | `fish-speech-voice-clone` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/fish-speech-voice-clone/cover-rework-20261212.png` |
| 21 | `flower-clock-your-hour` | 1280×720 | ❌ | ❌ | ❌ | ✅ | 1/4 | 200px对比度/清晰度偏低(std=31,dyn=48,edge=10.1)；横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_psych） | `out/flower-clock-your-hour/cover-rework-20261212.png` |
| 22 | `fountain-pen-ink-bleed` | 1280×720 | ❌ | ❌ | ❌ | ✅ | 1/4 | 200px对比度/清晰度偏低(std=33,dyn=64,edge=11.4)；横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_science） | `out/fountain-pen-ink-bleed/cover-rework-20261212.png` |
| 23 | `genoffice-ai-office` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/genoffice-ai-office/cover-rework-20261212.png` |
| 24 | `gigabit-wifi-trap` | 1080×1440 | ✅ | ✅ | ✅ | ❌ | 3/4 | 旧hook纯色块模板无真实截图 | 已重做（channels_science） | `out/gigabit-wifi-trap/cover-rework-20261212.png` |
| 25 | `go-board-hindsight-fog` | 1280×720 | ❌ | ❌ | ❌ | ✅ | 1/4 | 200px对比度/清晰度偏低(std=30,dyn=32,edge=8.9)；横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_psych） | `out/go-board-hindsight-fog/cover-rework-20261212.png` |
| 26 | `huang-third-hearing-1dollar` | 1080×1260 | ✅ | ✅ | ✅ | ✅ | 4/4 | - | 通过（无需重做） | - |
| 27 | `hyperframes-ai-editor` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/hyperframes-ai-editor/cover-rework-20261212.png` |
| 28 | `hypit-viral-cloner` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/hypit-viral-cloner/cover-rework-20261212.png` |
| 29 | `jupiter-silent-shield` | 1080×1920 | ✅ | ✅ | ❌ | ✅ | 3/4 | 比例1080×1920不符3:4或6:7安全区 | 已重做（channels_science） | `out/jupiter-silent-shield/cover-rework-20261212.png` |
| 30 | `kite-and-string-physics` | 1280×720 | ❌ | ❌ | ❌ | ✅ | 1/4 | 200px对比度/清晰度偏低(std=31,dyn=45,edge=8.3)；横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_science） | `out/kite-and-string-physics/cover-rework-20261212.png` |
| 31 | `life-4000-weeks` | 1280×720 | ✅ | ❌ | ❌ | ✅ | 2/4 | 横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_psych） | `out/life-4000-weeks/cover-rework-20261212.png` |
| 32 | `life-weeks-original` | 1080×1440 | ❌ | ✅ | ✅ | ✅ | 3/4 | 200px对比度/清晰度偏低(std=42,dyn=68,edge=10.1) | 已重做（channels_science） | `out/life-weeks-original/cover-rework-20261212.png` |
| 33 | `life_peak_full_zh` | 1080×1440 | ✅ | ✅ | ✅ | ❌ | 3/4 | 旧hook纯色块模板无真实截图 | 已重做（channels_psych） | `out/life_peak_full_zh/cover-rework-20261212.png` |
| 34 | `liveportrait-photo-alive` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/liveportrait-photo-alive/cover-rework-20261212.png` |
| 35 | `lyra2-photo-to-3d-world` | 1080×1440 | ✅ | ✅ | ✅ | ❌ | 3/4 | 旧hook纯色块模板无真实截图 | 已重做（channels_science） | `out/lyra2-photo-to-3d-world/cover-rework-20261212.png` |
| 36 | `melatonin-heart-failure-alert` | 1080×1260 | ✅ | ✅ | ✅ | ✅ | 4/4 | - | 通过（无需重做） | - |
| 37 | `midnight-wakeup-trap` | 1080×1440 | ✅ | ✅ | ✅ | ❌ | 3/4 | 旧hook纯色块模板无真实截图 | 已重做（channels_psych） | `out/midnight-wakeup-trap/cover-rework-20261212.png` |
| 38 | `naval-ravikant-8-rules` | 1080×1440 | ✅ | ✅ | ✅ | ❌ | 3/4 | 旧result纯色块模板无真实截图 | 已重做（channels_psych） | `out/naval-ravikant-8-rules/cover-rework-20261212.png` |
| 39 | `open-autoglm-phone` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/open-autoglm-phone/cover-rework-20261212.png` |
| 40 | `opendesign-ai-studio` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/opendesign-ai-studio/cover-rework-20261212.png` |
| 41 | `opengym-fitness-app` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/opengym-fitness-app/cover-rework-20261212.png` |
| 42 | `openmanus-ai-agent` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/openmanus-ai-agent/cover-rework-20261212.png` |
| 43 | `pale-blue-dot-012px` | 1080×1920 | ✅ | ✅ | ❌ | ✅ | 3/4 | 比例1080×1920不符3:4或6:7安全区 | 已重做（channels_science） | `out/pale-blue-dot-012px/cover-rework-20261212.png` |
| 44 | `paper-fold-42-moon` | 1280×720 | ❌ | ❌ | ❌ | ✅ | 1/4 | 200px对比度/清晰度偏低(std=41,dyn=96,edge=8.9)；横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_science） | `out/paper-fold-42-moon/cover-rework-20261212.png` |
| 45 | `poteto-lauren-prompts` | 1080×1440 | ✅ | ✅ | ✅ | ❌ | 3/4 | 旧result纯色块模板无真实截图 | 已重做（channels_science） | `out/poteto-lauren-prompts/cover-rework-20261212.png` |
| 46 | `refuse-qr-ordering-psychology` | 1080×1440 | ✅ | ✅ | ✅ | ✅ | 4/4 | - | 通过（无需重做） | - |
| 47 | `saturn-v-first-stage` | 1280×720 | ❌ | ❌ | ❌ | ✅ | 1/4 | 200px对比度/清晰度偏低(std=34,dyn=72,edge=11.2)；横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_science） | `out/saturn-v-first-stage/cover-rework-20261212.png` |
| 48 | `screenpipe-pc-memory` | 无 | ❌ | ❌ | ❌ | ❌ | 0/4 | 缺少封面文件 | 已重做（channels_science） | `out/screenpipe-pc-memory/cover-rework-20261212.png` |
| 49 | `self-cognition-curve` | 1080×1440 | ❌ | ✅ | ✅ | ✅ | 3/4 | 200px对比度/清晰度偏低(std=48,dyn=103,edge=9.4) | 已重做（channels_science） | `out/self-cognition-curve/cover-rework-20261212.png` |
| 50 | `six-human-keys` | 1080×1440 | ❌ | ✅ | ✅ | ✅ | 3/4 | 200px对比度/清晰度偏低(std=46,dyn=95,edge=10.0) | 已重做（channels_science） | `out/six-human-keys/cover-rework-20261212.png` |
| 51 | `sleep-synaptic-pruning` | 1080×1920 | ❌ | ✅ | ❌ | ✅ | 2/4 | 200px对比度/清晰度偏低(std=37,dyn=97,edge=10.2)；比例1080×1920不符3:4或6:7安全区 | 已重做（channels_science） | `out/sleep-synaptic-pruning/cover-rework-20261212.png` |
| 52 | `spotlight_effect_full_zh` | 1080×1440 | ✅ | ✅ | ✅ | ❌ | 3/4 | 旧hook纯色块模板无真实截图 | 已重做（channels_psych） | `out/spotlight_effect_full_zh/cover-rework-20261212.png` |
| 53 | `starlight-400-years` | 1280×720 | ❌ | ❌ | ❌ | ✅ | 1/4 | 200px对比度/清晰度偏低(std=32,dyn=71,edge=13.6)；横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_science） | `out/starlight-400-years/cover-rework-20261212.png` |
| 54 | `stratosphere-10000m` | 1080×1920 | ❌ | ✅ | ❌ | ✅ | 2/4 | 200px对比度/清晰度偏低(std=37,dyn=95,edge=10.3)；比例1080×1920不符3:4或6:7安全区 | 已重做（channels_science） | `out/stratosphere-10000m/cover-rework-20261212.png` |
| 55 | `tea-seven-infusions` | 1280×720 | ❌ | ❌ | ❌ | ✅ | 1/4 | 200px对比度/清晰度偏低(std=35,dyn=85,edge=8.7)；横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_psych） | `out/tea-seven-infusions/cover-rework-20261212.png` |
| 56 | `tesla-spacex-merger-collapse` | 1080×1440 | ✅ | ✅ | ✅ | ❌ | 3/4 | 旧hook纯色块模板无真实截图 | 已重做（channels_science） | `out/tesla-spacex-merger-collapse/cover-rework-20261212.png` |
| 57 | `trendradar-finance-monitor` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/trendradar-finance-monitor/cover-rework-20261212.png` |
| 58 | `unlimited-ocr-baidu` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/unlimited-ocr-baidu/cover-rework-20261212.png` |
| 59 | `ups-three-right-turns` | 1280×720 | ❌ | ❌ | ❌ | ✅ | 1/4 | 200px对比度/清晰度偏低(std=32,dyn=51,edge=13.2)；横屏16:9小图标题偏小难0.3秒懂；比例1280×720不符3:4或6:7安全区 | 已重做（channels_science） | `out/ups-three-right-turns/cover-rework-20261212.png` |
| 60 | `v2-sample-5-oss-alts` | 1080×1440 | ✅ | ✅ | ✅ | ❌ | 3/4 | 旧result纯色块模板无真实截图 | 已重做（channels_science） | `out/v2-sample-5-oss-alts/cover-rework-20261212.png` |
| 61 | `voicestudio-local-ai` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/voicestudio-local-ai/cover-rework-20261212.png` |
| 62 | `vorssaint-mac-utils` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/vorssaint-mac-utils/cover-rework-20261212.png` |
| 63 | `water-drop-hot-oil` | 1080×1920 | ❌ | ✅ | ❌ | ✅ | 2/4 | 200px对比度/清晰度偏低(std=38,dyn=108,edge=10.3)；比例1080×1920不符3:4或6:7安全区 | 已重做（channels_science） | `out/water-drop-hot-oil/cover-rework-20261212.png` |
| 64 | `watermarks-remover-ai` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/watermarks-remover-ai/cover-rework-20261212.png` |
| 65 | `whale-fall-100-years` | 1080×1920 | ✅ | ✅ | ❌ | ✅ | 3/4 | 比例1080×1920不符3:4或6:7安全区 | 已重做（channels_science） | `out/whale-fall-100-years/cover-rework-20261212.png` |
| 66 | `wood-wide-web-fungi` | 1080×1920 | ❌ | ✅ | ❌ | ✅ | 2/4 | 200px对比度/清晰度偏低(std=37,dyn=117,edge=9.0)；比例1080×1920不符3:4或6:7安全区 | 已重做（channels_science） | `out/wood-wide-web-fungi/cover-rework-20261212.png` |
| 67 | `wordcraft-rust-word` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/wordcraft-rust-word/cover-rework-20261212.png` |
| 68 | `worldmonitor-global-intel` | 1080×1440 | ✅ | ❌ | ✅ | ✅ | 3/4 | 旧stars模板(星数占主视觉违反新规) | 已重做（channels_science） | `out/worldmonitor-global-intel/cover-rework-20261212.png` |
