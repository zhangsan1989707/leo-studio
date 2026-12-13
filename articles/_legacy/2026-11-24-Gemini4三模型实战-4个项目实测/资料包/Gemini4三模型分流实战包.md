# Gemini 4 三模型分流实战包（2026 年 11 月版）

> 配套文章：《我把Gemini 4三个新模型塞进4个项目，最贵的反而把我坑惨了》
> 关键词回复：**Gemini4**

---

## 一、可直接复用的三级任务路由代码（`model_router.py`）

把下面这段代码放进你的 Python 自动化流水线或 Agent 脚本里，别再全局写死一个模型名：

```python
from dataclasses import dataclass
from typing import Dict

@dataclass(frozen=True)
class ModelConfig:
    model: str
    thinking_level: str
    note: str

GEMINI_ROUTES: Dict[str, ModelConfig] = {
    "fast_batch": ModelConfig(
        model="gemini-4-hydrogen",
        thinking_level="low",
        note="高频琐碎、文案改写、格式清洗、无历史包袱的单文件小改",
    ),
    "daily_dev": ModelConfig(
        model="gemini-4-neon",
        thinking_level="high",
        note="日常主力开发、多文件组件修改、带规范文档的工程任务",
    ),
    "hard_debug": ModelConfig(
        model="gemini-4-neon",
        thinking_level="xhigh",
        note="复杂 Bug 排查、带大量历史暗坑的核心流水线改造",
    ),
    "architect_fallback": ModelConfig(
        model="gemini-4-carbon",
        thinking_level="high",
        note="Neon 连续两轮未解决的架构级难题，人工切 Carbon 兜底",
    ),
}

def pick_model(task_type: str, has_legacy_constraints: bool = False) -> ModelConfig:
    """
    核心护栏：只要项目目录存在 HANDOFF.md / PROJECT_RULES.md / CLAUDE.md
    这类写满历史踩坑红线的文档，强制跳过 Hydrogen，避免小模型“帮倒忙”。
    """
    if has_legacy_constraints and task_type == "fast_batch":
        return GEMINI_ROUTES["daily_dev"]
    return GEMINI_ROUTES.get(task_type, GEMINI_ROUTES["daily_dev"])
```

---

## 二、防 AI “帮倒忙”红线写法模板（放进 `HANDOFF.md` / `CLAUDE.md`）

实测发现，把踩坑记录写成“背景故事”，小模型会直接忽略；必须写成**编号红线 + 禁止动作 + 验收门槛**，放在 Prompt 最顶部（顺便吃满缓存）：

```markdown
## 严禁修改的历史踩坑红线（改动前必读）

1. 【配音锁声纹】调用 TTS 克隆必须传入固定参考音频，声纹相似度必须 >= 0.70，禁止为了简化代码去掉参考音频参数。
2. 【防卡死看门狗】本地 MPS 跑长文本会卡死，禁止删除 subprocess 看门狗与自动降级 CPU 逻辑。
3. 【音画防漂移】FFmpeg 拼接禁止使用 concat demuxer（会累计丢帧 1.8 秒），必须保留 concat 滤镜按帧切分。
4. 【备份隔离】旧版本产物目录（如 v1_calm/）只读，新实验输出必须写进独立目录，禁止原地覆盖。
```

---

## 三、12 月 1 日调价前后成本测算与缓存优化清单

### 1. 官方标准价对照（每百万 Token）

| 模型 | 11 月 30 日前 | 12 月 1 日起 | 缓存输入价 | 建议日常占比 |
| :--- | :--- | :--- | :--- | :--- |
| Gemini 4 Hydrogen | \$1.50 / \$7.50 | \$1.50 / \$7.50 | — | 20% |
| Gemini 4 Neon | \$3.00 / \$15.00 | \$3.00 / \$15.00 | \$0.15 | 75% |
| Gemini 4 Carbon | \$2.00 / \$10.00（促销） | **\$4.00 / \$20.00** | \$0.10（促销期） | 5% |

### 2. 吃满 Neon \$0.15 缓存红利的 4 条实操原则

1. **前缀冻结**：把 `CLAUDE.md`、`PROJECT_RULES.md`、目录地图和红线清单永远放在 System / 第一条 User 消息最前面，不要每轮微调字眼。
2. **动态内容放最后**：把本次报错日志、git diff、当前修改需求放在消息末尾。
3. **同一项目尽量复用会话前缀**：连续修改同一个项目时，保持相同前缀结构，14 轮连续迭代的缓存命中率可以稳定在 85% 以上。
4. **12 月 1 日前自查**：全局搜索仓库里的 `gemini-4-carbon`，确保它只出现在手动兜底入口，不要留在定时任务或批处理脚本里。
