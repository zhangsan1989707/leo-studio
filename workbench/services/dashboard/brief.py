"""每日发布简报（今日已发 / 明日推荐）、增长洞察与推荐屏蔽模块。"""

from __future__ import annotations

import logging

from .store import *  # noqa: F401,F403

_logger = logging.getLogger(__name__)
from .store import (
    _median_or_none,
    _normalize_category,
    _safe_int,
    _safe_num,
)
from .tomorrow_planner import (
    build_s15_tomorrow_intelligence,
    classify_episode_for_platform,
    load_exact_date_decisions,
)


# ---------------------------------------------------------------------------
# Daily Publishing Brief: Today Published & Tomorrow Recommended
# ---------------------------------------------------------------------------

_WEEKDAYS_CN = "一二三四五六日"


def _load_winning_weights() -> dict[str, Any]:
    if WINNING_WEIGHTS_FILE.is_file():
        try:
            data = json.loads(WINNING_WEIGHTS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"track_bonus": {}, "boost_keywords": {}, "penalty_keywords": {}}


def _bjt_date_from_str(dt_str: str, *, assume_bjt: bool = False) -> str:
    """将本地时间戳或 BJT 日期字符串统一解析为 YYYY-MM-DD（北京时间）。"""
    s = (dt_str or "").strip()
    if not s:
        return ""
    if assume_bjt:
        return s[:10] if len(s) >= 10 and s[4] == "-" else ""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            dt = datetime.strptime(s[:19], fmt)
            local_tz = datetime.now().astimezone().tzinfo
            return dt.replace(tzinfo=local_tz).astimezone(BJT_TZ).strftime("%Y-%m-%d")
        except ValueError:
            continue
    try:
        dt_iso = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt_iso.tzinfo is None:
            dt_iso = dt_iso.replace(tzinfo=datetime.now().astimezone().tzinfo)
        return dt_iso.astimezone(BJT_TZ).strftime("%Y-%m-%d")
    except ValueError:
        pass
    return s[:10] if len(s) >= 10 and s[4] == "-" else ""


def _bjt_date_from_ts(ts: Any) -> str:
    n = _safe_num(ts)
    if n is None or n <= 0:
        return ""
    if n > 1e11:
        n = n / 1000.0
    try:
        return datetime.fromtimestamp(n, tz=BJT_TZ).strftime("%Y-%m-%d")
    except (OverflowError, OSError, ValueError):
        return ""


def _score_text_weights(text: str, track: str, weights: dict[str, Any]) -> tuple[float, list[str]]:
    """按 config/winning_weights.json 给标题/主题/赛道打分并返回命中词。"""
    low = (text or "").lower()
    score = 0.0
    hits: list[str] = []
    t_bonus = (weights.get("track_bonus") or {}).get(track)
    if isinstance(t_bonus, (int, float)):
        score += float(t_bonus)
        if t_bonus > 0:
            hits.append(f"赛道加权 +{int(t_bonus)}")
    for kw, w in (weights.get("boost_keywords") or {}).items():
        if kw and kw.lower() in low and isinstance(w, (int, float)):
            score += float(w)
            hits.append(f"命中「{kw}」+{int(w)}")
    for kw, w in (weights.get("penalty_keywords") or {}).items():
        if kw and kw.lower() in low and isinstance(w, (int, float)):
            score += float(w)
            hits.append(f"降权词「{kw}」{int(w)}")
    return score, hits


_MP_VIRAL_CRISIS_RE = re.compile(r"比.{1,16}(更狠|更糟|更可怕|更致命|更危险)")
_MP_CRISIS_KEYWORDS = (
    "死线", "倒计时", "叫停", "警报", "卡死", "失控", "点名", "封杀",
    "突发", "暴跌", "暴涨", "认栽", "连夜", "紧急", "崩盘", "彻底",
)
_MP_BIGTECH_ENTITIES = (
    "谷歌", "google", "openai", "英伟达", "黄仁勋", "美国", "微软", "苹果",
    "马斯克", "deepseek", "claude", "量子", "芯片", "算力", "电荒", "rsa",
    "特斯拉", "机器人", "meta", "华为", "字节", "阿里", "腾讯",
)
_DY_PROVEN_KEYWORDS = (
    "万星", "开源", "神器", "平替", "免费", "接管", "一键", "本地",
    "隐私", "盯盘", "ppt", "复刻", "github", "mcp", "agent", "白嫖",
)
_WX_SCENE_KEYWORDS = (
    "为什么", "灯塔", "超市", "大桥", "大脑", "睡眠", "人体", "收银",
    "电梯", "日常", "从不", "偏要", "深夜", "家里", "地铁", "飞机",
)
_WX_DISTILL_KEYWORDS = (
    "灯塔", "逆风", "起飞", "伤口", "细胞", "眼泪", "后悔药", "失眠",
    "半夜", "25号宇宙", "老鼠天堂", "安静房间", "月球", "最速降线", "黄金角",
    "扎根", "只剩最后", "静音", "夜路", "从不", "安静下来", "走远",
)
_WX_BREAK_KEYWORDS = (
    "自然", "nature", "science", "黄仁勋", "马斯克", "巴菲特", "伯克希尔",
    "英伟达", "谷歌", "openai", "claude", "anthropic", "meta", "苹果",
    "突破", "首次", "突发", "认栽", "小行星", "诺贝尔", "中科院", "反转", "发布",
)
_WX_ABSTRACT_PENALTY = ("旁观者效应", "煤气灯效应", "螃蟹效应", "心理学效应")

_AIHOT_CACHE_DIR = ROOT_DIR / "episodes" / ".aihot_cache"


def _load_realtime_hot_topics(limit: int = 12) -> list[dict[str, Any]]:
    """无阻塞读取本地实时热点缓存（episodes/.aihot_cache/hot_topics.json & selected_items.json）。"""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for fname, tag in (("hot_topics.json", "实时热榜"), ("selected_items.json", "精选快讯")):
        p = _AIHOT_CACHE_DIR / fname
        if not p.is_file():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            items = (data.get("items") or (data.get("data") or {}).get("items") or []) if isinstance(data, dict) else []
            if not isinstance(items, list):
                continue
            for raw in items:
                if not isinstance(raw, dict):
                    continue
                title = str(raw.get("title") or "").strip()
                if not title or title in seen:
                    continue
                seen.add(title)
                en_tokens = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9._-]{2,}", title)]
                cn_entities = [k for k in _MP_BIGTECH_ENTITIES + _WX_BREAK_KEYWORDS if k in title.lower()]
                out.append({
                    "title": title,
                    "tag": tag,
                    "sourceCount": int(raw.get("sourceCount") or raw.get("signalCount") or 1),
                    "keywords": list(dict.fromkeys(en_tokens + cn_entities)),
                    "summary": str(raw.get("summary") or raw.get("reason") or "").strip()[:80],
                })
                if len(out) >= limit:
                    return out
        except Exception:
            continue
    return out


def _compute_platform_growth_stats(all_items: list[dict[str, Any]]) -> dict[str, Any]:
    """从全平台实测作品实时提取各平台核心增长杠杆指标，供洞察卡片与推荐引擎动态引用。"""
    dy_items = [x for x in all_items if x.get("platform") == "douyin"]
    wx_items = [x for x in all_items if x.get("platform") == "wechat_channels"]
    mp_items = [x for x in all_items if x.get("platform") == "wechat_mp"]
    tt_items = [x for x in all_items if x.get("platform") == "toutiao"]

    def _cat_fpk(items: list[dict[str, Any]], cat_name: str) -> tuple[int, int, int, float | None]:
        sub = [x for x in items if x.get("category") == cat_name]
        v = sum(int(x["views"]) for x in sub if x.get("views") is not None)
        f = sum(int(x["followersGain"]) for x in sub if x.get("followersGain") is not None)
        fpk = round((f / v) * 1000.0, 2) if v > 0 and any(x.get("followersGain") is not None for x in sub) else None
        return len(sub), v, f, fpk

    # Douyin
    dy_tot_fol = sum(int(x["followersGain"]) for x in dy_items if x.get("followersGain") is not None)
    dy_tool_n, dy_tool_v, dy_tool_f, dy_tool_fpk = _cat_fpk(dy_items, "开源工具")
    dy_sci_n, dy_sci_v, dy_sci_f, dy_sci_fpk = _cat_fpk(dy_items, "科普百科")
    dy_tool_fol_share = round((dy_tool_f / dy_tot_fol) * 100.0, 1) if dy_tot_fol > 0 else None
    dy_med_bounce = _median_or_none([x.get("twoSecBounce") for x in dy_items])
    dy_tool_likes = sum(int(x["likes"]) for x in dy_items if x.get("category") == "开源工具" and x.get("likes") is not None)
    dy_tool_collects = sum(int(x["collects"]) for x in dy_items if x.get("category") == "开源工具" and x.get("collects") is not None)
    dy_tool_cl_ratio = round(dy_tool_collects / dy_tool_likes, 2) if dy_tool_likes > 0 else None

    # WeChat Channels
    wx_views_items = [x for x in wx_items if x.get("views") is not None]
    wx_top = max(wx_views_items, key=lambda x: int(x["views"])) if wx_views_items else None
    wx_med_comp = _median_or_none([x.get("completionRate") for x in wx_items])
    wx_share_rates = [
        round((int(x["shares"]) / int(x["views"])) * 100.0, 2)
        for x in wx_items
        if x.get("views") and int(x["views"]) > 0 and x.get("shares") is not None
    ]
    wx_med_share = _median_or_none(wx_share_rates)
    wx_high_comp = [x for x in wx_items if x.get("completionRate") is not None and float(x["completionRate"]) >= 15.0]

    # WeChat MP
    mp_views_items = [x for x in mp_items if x.get("views") is not None]
    mp_tot_v = sum(int(x["views"]) for x in mp_views_items)
    mp_sorted_v = sorted(mp_views_items, key=lambda x: int(x["views"]), reverse=True)
    mp_top2_share = round((sum(int(x["views"]) for x in mp_sorted_v[:2]) / mp_tot_v) * 100.0, 1) if mp_tot_v > 0 and len(mp_sorted_v) >= 2 else None
    mp_deep = [x for x in mp_views_items if x.get("category") == "深度热点"]
    mp_tools = [x for x in mp_views_items if x.get("category") in ("工具实测", "开源工具")]
    mp_deep_med_v = _median_or_none([x.get("views") for x in mp_deep])
    mp_tools_med_v = _median_or_none([x.get("views") for x in mp_tools])
    mp_deep_v_sum = sum(int(x["views"]) for x in mp_deep)
    mp_deep_sh_sum = sum(int(x["shares"]) for x in mp_deep if x.get("shares") is not None)
    mp_tools_v_sum = sum(int(x["views"]) for x in mp_tools)
    mp_tools_sh_sum = sum(int(x["shares"]) for x in mp_tools if x.get("shares") is not None)
    mp_deep_sr = round((mp_deep_sh_sum / mp_deep_v_sum) * 100.0, 2) if mp_deep_v_sum > 0 else None
    mp_tools_sr = round((mp_tools_sh_sum / mp_tools_v_sum) * 100.0, 2) if mp_tools_v_sum > 0 else None

    return {
        "douyin": {
            "count": len(dy_items),
            "totalFollowersGain": dy_tot_fol,
            "toolCount": dy_tool_n,
            "toolFpk": dy_tool_fpk,
            "toolFolShare": dy_tool_fol_share,
            "toolCollectLikeRatio": dy_tool_cl_ratio,
            "sciCount": dy_sci_n,
            "sciFpk": dy_sci_fpk,
            "medianBounce": dy_med_bounce,
        },
        "wechat_channels": {
            "count": len(wx_items),
            "viewsCount": len(wx_views_items),
            "topTitle": (wx_top.get("title") or "")[:22] if wx_top else "",
            "topViews": int(wx_top["views"]) if wx_top else None,
            "medianComp": wx_med_comp,
            "medianShareRate": wx_med_share,
            "highCompCount": len(wx_high_comp),
        },
        "wechat_mp": {
            "count": len(mp_items),
            "viewsCount": len(mp_views_items),
            "top2Share": mp_top2_share,
            "deepCount": len(mp_deep),
            "deepMedViews": mp_deep_med_v,
            "deepShareRate": mp_deep_sr,
            "toolsCount": len(mp_tools),
            "toolsMedViews": mp_tools_med_v,
            "toolsShareRate": mp_tools_sr,
        },
        "toutiao": {
            "count": len(tt_items),
            "viewsCount": sum(1 for x in tt_items if x.get("views") is not None),
            "totalViews": sum(int(x["views"]) for x in tt_items if x.get("views") is not None),
            "medianViews": _median_or_none([x.get("views") for x in tt_items]),
            "medianCtr": _median_or_none([x.get("coverCtr") for x in tt_items]),
            "totalRevenueYuan": round(sum(float(x["revenueYuan"]) for x in tt_items if x.get("revenueYuan") is not None), 2) if any(x.get("revenueYuan") is not None for x in tt_items) else None,
            "medianRpm": _median_or_none([x.get("rpm") for x in tt_items]),
        },
    }


def _build_platform_insights(
    all_items: list[dict[str, Any]],
    platforms: list[dict[str, Any]],
    active_filter: str,
) -> list[dict[str, Any]]:
    """按三平台真实数据生成「平台增长杠杆」洞察卡，直接透明呈现看板建议背后的依据。"""
    gs = _compute_platform_growth_stats(all_items)
    plat_lookup = {p["id"]: p for p in platforms}
    insights: list[dict[str, Any]] = []

    # 1. Douyin
    if active_filter in ("all", "douyin"):
        dy = gs["douyin"]
        pm = plat_lookup.get("douyin", {"shortName": "抖音", "color": "#5ac8fa"})
        if dy["toolFpk"] is not None and dy["sciFpk"] is not None:
            ratio = round(dy["toolFpk"] / dy["sciFpk"], 1) if dy["sciFpk"] > 0 else None
            headline = f"开源工具贡献 {dy['toolFolShare']}% 涨粉，核心卡点在 2 秒跳出率"
            metric_tag = f"工具千粉 {dy['toolFpk']} vs 科普 {dy['sciFpk']}"
            finding = (
                f"开源工具（{dy['toolCount']}条）千粉 {dy['toolFpk']}，是科普百科（{dy['sciFpk']}）的 {ratio} 倍"
                + (f"，藏赞比达 {dy['toolCollectLikeRatio']}" if dy["toolCollectLikeRatio"] is not None else "")
                + (f"；当前中位 2 秒跳出率 {dy['medianBounce']}%（红线 ≤30%）。" if dy["medianBounce"] is not None else "。")
            )
        else:
            headline = "聚焦开源工具/万星神器，压低前 2 秒跳出率"
            metric_tag = f"共追踪 {dy['count']} 条"
            finding = "同步抖音创作者后台完整播放、涨粉与 2 秒跳出率后，将自动计算类目涨粉倍率。"
        insights.append({
            "platform": "douyin",
            "name": pm["shortName"],
            "color": pm["color"],
            "headline": headline,
            "metricTag": metric_tag,
            "finding": finding,
            "action": "推荐引擎已对抖音「开源工具/万星神器」重加权，对「科普百科」降权改推视频号；前 2 秒必出运行结果。",
        })

    # 2. WeChat Channels
    if active_filter in ("all", "wechat_channels"):
        wx = gs["wechat_channels"]
        pm = plat_lookup.get("wechat_channels", {"shortName": "视频号", "color": "#34c78a"})
        wx_winners = sorted(
            [x for x in all_items if x.get("platform") == "wechat_channels" and x.get("views") is not None and int(x["views"]) >= 1300],
            key=lambda x: int(x["views"]),
            reverse=True,
        )
        if wx["topViews"] is not None:
            headline = "「实时热点突发」冲高播 + 「蒸馏视觉散文」稳高赞高转发"
            metric_tag = f"破千爆款 {len(wx_winners)} 条 · 最高 {wx['topViews']:,}"
            top_refs = "、".join(f"《{(x.get('title') or '')[:12]}》{int(x['views']):,}" for x in wx_winners[:3])
            finding = (
                f"数据起量最好两类：{top_refs}；实时大人物/资本突发最容易冲 3k–7k 播，蒸馏视觉散文（如灯塔 3,505 播/22 转发/104 赞）互动与转化最稳。"
            )
        else:
            headline = "实时热点冲高播 + 爆款蒸馏稳互动，避开抽象概念说教"
            metric_tag = f"本地 {wx['count']} 条"
            finding = "从视频号助手粘贴最新播放、完播率与转发数据后，将自动校准高播与蒸馏模型。"
        insights.append({
            "platform": "wechat_channels",
            "name": pm["shortName"],
            "color": pm["color"],
            "headline": headline,
            "metricTag": metric_tag,
            "finding": finding,
            "action": "按 Growth OS 动态决策排期：优先在 12:00 推实时热点/大人物突发，或 19:30–21:00 推爆款蒸馏/视觉散文（不强行凑更）。",
        })

    # 3. WeChat MP
    if active_filter in ("all", "wechat_mp"):
        mp = gs["wechat_mp"]
        pm = plat_lookup.get("wechat_mp", {"shortName": "公众号", "color": "#f5c518"})
        if mp["deepMedViews"] is not None and mp["toolsMedViews"] is not None:
            mult = round(mp["deepMedViews"] / mp["toolsMedViews"], 1) if mp["toolsMedViews"] > 0 else None
            headline = "早间精品路线，停发纯工具配置文，字数压至 1800–2600 字"
            metric_tag = f"热点中位 {int(mp['deepMedViews'])}读 vs 工具 {int(mp['toolsMedViews'])}读"
            finding = (
                f"大厂危机/深度热点中位阅读是工具实测类的 {mult} 倍"
                + (f"（头部 2 篇贡献 {mp['top2Share']}% 流量）" if mp["top2Share"] is not None else "")
                + "；纯开发工具近 30 天 0 篇破圈，4000+ 长文拖累完读率与流量主底部广告曝光。"
            )
        else:
            headline = "早间精品路线，聚焦大众实体危机与高完读短深文"
            metric_tag = f"共追踪 {mp['count']} 篇"
            finding = "同步公众号后台阅读与转发数据后，将自动校准大众实体危机类与国内大厂争议类表现。"
        insights.append({
            "platform": "wechat_mp",
            "name": pm["shortName"],
            "color": pm["color"],
            "headline": headline,
            "metricTag": metric_tag,
            "finding": finding,
            "action": "按 Growth OS 决策在 08:00–09:00 BJT 推送（60%大众实体危机 + 30%国内大厂争议 + 10%零代码避坑，1800–2600字）；纯工具改发抖音，同人物 14 天最多 1 篇。",
        })

    # 4. Toutiao (Leohang 独立账号)
    if active_filter in ("all", "toutiao"):
        tt = gs["toutiao"]
        pm = plat_lookup.get("toutiao", {"shortName": "头条", "color": "#ef4444"})
        if tt["viewsCount"] > 0:
            headline = "独立原创 + 首发激励，核心抓点击率（CTR）与单篇收益"
            metric_tag = (
                f"中位 {int(tt['medianViews'])}读 · CTR {tt['medianCtr']}%"
                if tt["medianViews"] is not None and tt["medianCtr"] is not None
                else f"累计 {tt['totalViews']:,} 读"
            )
            finding = (
                f"已追踪 {tt['count']} 篇头条文章，累计阅读 {tt['totalViews']:,}"
                + (f"，累计创作收益 ¥{tt['totalRevenueYuan']}" if tt["totalRevenueYuan"] is not None else "")
                + (f"（中位 RPM ¥{tt['medianRpm']}/千读）。" if tt["medianRpm"] is not None else "。")
            )
        else:
            headline = "独立目录物理隔离，吃满原创 + 头条首发收益"
            metric_tag = f"已入库 {tt['count']} 篇"
            finding = "与公众号严格不发重复文章；发布后点击「导入/录入快照」或「补录指标」填入阅读、点击率与收益即可自动追踪。"
        insights.append({
            "platform": "toutiao",
            "name": pm["shortName"],
            "color": pm["color"],
            "headline": headline,
            "metricTag": metric_tag,
            "finding": finding,
            "action": "按 Growth OS 决策节奏发布独立原创长文（勾选原创+头条首发+AI声明）+ 微头条联动，零标题党零导流。",
        })

    return insights


def _load_growth_daily_decisions(
    decision_date: str,
    db_path: Path | None = None,
) -> dict[str, dict[str, Any]]:
    """从 Growth OS SQLite 读取当日动态发布决策与资源约束（不兜底硬编码 2 条）。"""
    import sqlite3

    default_plat_hard_max = 1
    default_global_max = 4
    try:
        try:
            from workbench.services.growth.schemas.resource_constraints import (
                DEFAULT_PLATFORM_CONSTRAINT,
                DEFAULT_RESOURCE_CONSTRAINTS,
            )
        except ModuleNotFoundError:
            # 工作台运行时 sys.path 不含仓库根目录，回退到 services.*（与 routes/inspiration.py 一致）
            from services.growth.schemas.resource_constraints import (
                DEFAULT_PLATFORM_CONSTRAINT,
                DEFAULT_RESOURCE_CONSTRAINTS,
            )
        default_plat_hard_max = int(DEFAULT_PLATFORM_CONSTRAINT.get("hard_max", 1))
        default_global_max = int(DEFAULT_RESOURCE_CONSTRAINTS.get("global_daily_max", 4))
    except Exception as exc:
        _logger.warning("Growth resource_constraints 加载失败，降级为硬编码默认值: %s", exc)

    target_db = db_path or (ROOT_DIR / "data" / "growth.sqlite3")
    rows_by_plat: dict[str, dict[str, Any]] = {}
    if target_db.is_file():
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(f"file:{target_db}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            cur = conn.execute(
                """
                SELECT decision_id, decision_date, platform, recommended_count,
                       decision_action, rationale_summary, resource_constraints_json,
                       status, updated_at
                FROM daily_publish_decisions
                WHERE decision_date = ?
                """,
                (decision_date,),
            )
            for r in cur.fetchall():
                rows_by_plat[str(r["platform"])] = dict(r)

            cur_latest = conn.execute(
                """
                SELECT d.decision_id, d.decision_date, d.platform, d.recommended_count,
                       d.decision_action, d.rationale_summary, d.resource_constraints_json,
                       d.status, d.updated_at
                FROM daily_publish_decisions d
                INNER JOIN (
                    SELECT platform, MAX(decision_date) AS max_date
                    FROM daily_publish_decisions
                    GROUP BY platform
                ) m ON d.platform = m.platform AND d.decision_date = m.max_date
                """
            )
            for r in cur_latest.fetchall():
                pid = str(r["platform"])
                if pid not in rows_by_plat:
                    row_dict = dict(r)
                    row_dict["_is_latest_fallback"] = True
                    rows_by_plat[pid] = row_dict
        except Exception:
            rows_by_plat = {}
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    out: dict[str, dict[str, Any]] = {}
    for pid in ("douyin", "wechat_channels", "wechat_mp", "toutiao"):
        row = rows_by_plat.get(pid)
        if not row:
            out[pid] = {
                "decisionId": "",
                "decisionDate": decision_date,
                "recommendedCount": 0,
                "decisionAction": "hold_zero",
                "decisionStatus": "uninitialized",
                "rationaleSummary": "尚未生成 Growth OS 发布决策，默认零发观望（不兜底硬编码配额）。",
                "hardMax": default_plat_hard_max,
                "softTargetMin": 0,
                "globalDailyMax": default_global_max,
                "allowZeroPublish": True,
                "enabled": True,
                "decisionSource": "growth_os_missing",
            }
            continue

        rc_raw = row.get("resource_constraints_json") or "{}"
        try:
            rc = json.loads(rc_raw) if isinstance(rc_raw, str) else (rc_raw if isinstance(rc_raw, dict) else {})
        except Exception:
            rc = {}
        plat_rc = (rc.get("platforms") or {}).get(pid) or {}
        hard_max = int(plat_rc.get("hard_max", default_plat_hard_max))
        soft_min = int(plat_rc.get("soft_target_min", 0))
        global_max = int(rc.get("global_daily_max", default_global_max))
        allow_zero = bool(rc.get("allow_zero_publish", True))
        enabled = bool(plat_rc.get("enabled", True))
        rec_cnt = max(0, int(row.get("recommended_count") or 0))
        action = str(row.get("decision_action") or ("hold_zero" if rec_cnt == 0 else "publish"))
        if action == "hold_zero":
            rec_cnt = 0
        out[pid] = {
            "decisionId": str(row.get("decision_id") or ""),
            "decisionDate": str(row.get("decision_date") or decision_date),
            "recommendedCount": rec_cnt,
            "decisionAction": action,
            "decisionStatus": str(row.get("status") or "proposed"),
            "rationaleSummary": str(row.get("rationale_summary") or "").strip(),
            "hardMax": hard_max,
            "softTargetMin": soft_min,
            "globalDailyMax": global_max,
            "allowZeroPublish": allow_zero,
            "enabled": enabled,
            "decisionSource": "growth_os_latest" if row.get("_is_latest_fallback") else "growth_os",
        }
    return out


def _load_growth_opportunities_summary(
    db_path: Path | None = None,
    min_score: float = 60.0,
    limit: int = 3,
    ref_date_str: str = "",
) -> dict[str, Any]:
    """只读查询 Growth OS 达标增长机会数量、头部标题及各平台最高机会分。

    明确区分：真实 0 条机会 (dataStatus='ok') vs 库文件缺失 ('db_missing') vs 表/列缺失 ('schema_missing') vs 数据库读取异常 ('error')。
    """
    import sqlite3

    target_db = db_path or (ROOT_DIR / "data" / "growth.sqlite3")
    if not target_db.is_file():
        return {
            "qualifiedCount": 0,
            "topTitles": [],
            "topScoreByPlatform": {},
            "dataStatus": "db_missing",
            "errorMessage": f"Growth OS 数据库文件不存在：{target_db.name}",
        }
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"file:{target_db}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT title, target_platform, overall_score, expires_at
            FROM content_opportunities
            WHERE status IN ('candidate', 'approved')
              AND COALESCE(overall_score, 0) >= ?
            ORDER BY overall_score DESC, created_at DESC
            """,
            (float(min_score),),
        ).fetchall()
        valid_rows: list[dict[str, Any]] = []
        top_score_by_plat: dict[str, float] = {}
        for r in rows:
            exp_at = str(r["expires_at"] or "").strip()
            if exp_at and ref_date_str and exp_at[:10] < ref_date_str[:10]:
                continue
            valid_rows.append(dict(r))
            plat = str(r["target_platform"] or "").strip()
            sc = float(r["overall_score"] or 0.0)
            if plat and sc > top_score_by_plat.get(plat, -1.0):
                top_score_by_plat[plat] = sc
        top_titles = [str(r["title"]).strip() for r in valid_rows[: int(limit)] if r.get("title")]
        return {
            "qualifiedCount": len(valid_rows),
            "topTitles": top_titles,
            "topScoreByPlatform": top_score_by_plat,
            "dataStatus": "ok",
            "errorMessage": "",
        }
    except sqlite3.OperationalError as exc:
        msg = str(exc)
        is_schema = "no such table" in msg.lower() or "no such column" in msg.lower()
        status = "schema_missing" if is_schema else "error"
        _logger.warning("Growth opportunities query failed (%s): %s", status, msg)
        return {
            "qualifiedCount": 0,
            "topTitles": [],
            "topScoreByPlatform": {},
            "dataStatus": status,
            "errorMessage": f"增长机会表读取失败（{msg}）",
        }
    except Exception as exc:
        msg = str(exc)
        _logger.warning("Growth opportunities query failed (error): %s", msg)
        return {
            "qualifiedCount": 0,
            "topTitles": [],
            "topScoreByPlatform": {},
            "dataStatus": "error",
            "errorMessage": f"增长机会数据库异常（{msg}）",
        }
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _load_growth_applied_playbook_rules(
    db_path: Path | None = None,
    limit_per_platform: int = 3,
) -> dict[str, list[dict[str, Any]]]:
    """只读查询 Growth OS 已采纳（applied）的实验 Playbook 规则，按平台严格隔离。

    兼容 0001 正式库：当 experiment_conclusions / experiment_evaluations 表不存在或库缺失时，
    静默返回空映射，不抛异常、不写库。
    """
    import sqlite3

    target_db = db_path or (ROOT_DIR / "data" / "growth.sqlite3")
    if not target_db.is_file():
        return {}
    safe_limit = max(1, min(int(limit_per_platform), 10))
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"file:{target_db}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        table_cnt = conn.execute(
            """
            SELECT COUNT(*) FROM sqlite_master
            WHERE type = 'table'
              AND name IN ('experiments', 'experiment_conclusions', 'experiment_evaluations')
            """
        ).fetchone()[0]
        if table_cnt < 3:
            return {}
        rows = conn.execute(
            """
            SELECT c.conclusion_id, c.experiment_id, c.verdict, c.confidence_level,
                   c.summary, c.recommended_action, c.applied_at,
                   e.platform, e.name AS experiment_name, e.variable_name, e.primary_metric,
                   ev.obs_window, ev.relative_lift, ev.statistical_summary_json
            FROM experiment_conclusions c
            JOIN experiments e ON e.experiment_id = c.experiment_id
            LEFT JOIN experiment_evaluations ev ON ev.evaluation_id = c.evaluation_id
            WHERE c.adoption_status = 'applied'
            ORDER BY c.applied_at DESC, c.conclusion_id ASC
            """
        ).fetchall()
        by_plat: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            pid = str(r["platform"] or "").strip()
            if not pid:
                continue
            bucket = by_plat.setdefault(pid, [])
            if len(bucket) >= safe_limit:
                continue
            lift_ratio: float | None = None
            raw_summary = r["statistical_summary_json"]
            if raw_summary:
                try:
                    parsed = json.loads(raw_summary)
                    if isinstance(parsed, dict) and parsed.get("lift_ratio") is not None:
                        lift_ratio = float(parsed["lift_ratio"])
                except Exception:
                    lift_ratio = None
            if lift_ratio is None and r["relative_lift"] is not None:
                try:
                    lift_ratio = round(1.0 + float(r["relative_lift"]), 4)
                except Exception:
                    lift_ratio = None
            bucket.append({
                "conclusionId": str(r["conclusion_id"] or ""),
                "experimentId": str(r["experiment_id"] or ""),
                "experimentName": str(r["experiment_name"] or ""),
                "variableName": str(r["variable_name"] or ""),
                "primaryMetric": str(r["primary_metric"] or ""),
                "verdict": str(r["verdict"] or ""),
                "confidenceLevel": str(r["confidence_level"] or ""),
                "recommendedAction": str(r["recommended_action"] or "").strip(),
                "summary": str(r["summary"] or "").strip(),
                "obsWindow": str(r["obs_window"]) if r["obs_window"] else None,
                "liftRatio": lift_ratio,
                "appliedAt": str(r["applied_at"]) if r["applied_at"] else None,
            })
        return by_plat
    except Exception as exc:
        _logger.warning("Growth applied playbook rules query failed: %s", exc)
        return {}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


_DEFAULT_PLAT_META: dict[str, dict[str, str]] = {
    "douyin": {"shortName": "抖音", "color": "#5ac8fa"},
    "wechat_channels": {"shortName": "视频号", "color": "#34c78a"},
    "wechat_mp": {"shortName": "公众号", "color": "#f5c518"},
    "toutiao": {"shortName": "头条", "color": "#ef4444"},
}


def _load_growth_ready_to_evaluate_experiments(
    db_path: Path | None = None,
    obs_window: str = "t_72h",
    active_filter: str = "all",
    plat_lookup: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """只读查询 Growth OS 样本已达标、尚未完成正式评估的运行中受控实验（S1.3.6）。

    严格复用 `snapshot_eligibility.py` 统一准入规则，与 `auto_bind_experiment_snapshots()`
    和 `evaluate_experiment()` 保持 100% 口径一致；对缺失库或 0001 兼容库静默降级返回 []，绝不写库。
    """
    import sqlite3

    target_db = db_path or (ROOT_DIR / "data" / "growth.sqlite3")
    if not target_db.is_file():
        return []

    try:
        try:
            from workbench.services.growth.services.snapshot_eligibility import (
                PlatformMetricPolicyError,
                validate_experiment_snapshot_for_binding,
                validate_platform_primary_metric,
            )
        except ModuleNotFoundError:
            # 工作台运行时 sys.path 不含仓库根目录，回退到 services.*（与 routes/inspiration.py 一致）
            from services.growth.services.snapshot_eligibility import (
                PlatformMetricPolicyError,
                validate_experiment_snapshot_for_binding,
                validate_platform_primary_metric,
            )
    except Exception as exc:
        _logger.warning("Growth ready-to-evaluate import failed: %s", exc)
        return []

    win = str(obs_window or "t_72h").strip() or "t_72h"
    filt = str(active_filter or "all").strip() or "all"
    lookup = plat_lookup or {}
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"file:{target_db}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        table_cnt = conn.execute(
            """
            SELECT COUNT(*) FROM sqlite_master
            WHERE type = 'table'
              AND name IN (
                  'experiments',
                  'experiment_assignments',
                  'experiment_evaluations',
                  'publication_metrics_snapshots',
                  'content_publications'
              )
            """
        ).fetchone()[0]
        if table_cnt < 5:
            return []

        if filt != "all":
            exp_rows = conn.execute(
                """
                SELECT experiment_id, name, platform, variable_name, primary_metric,
                       min_sample_per_arm, actual_started_at, start_at, migrated_from_version
                FROM experiments
                WHERE status = 'running' AND platform = ?
                ORDER BY COALESCE(actual_started_at, start_at, created_at) ASC, experiment_id ASC
                """,
                (filt,),
            ).fetchall()
        else:
            exp_rows = conn.execute(
                """
                SELECT experiment_id, name, platform, variable_name, primary_metric,
                       min_sample_per_arm, actual_started_at, start_at, migrated_from_version
                FROM experiments
                WHERE status = 'running'
                ORDER BY COALESCE(actual_started_at, start_at, created_at) ASC, experiment_id ASC
                """
            ).fetchall()

        ready_items: list[dict[str, Any]] = []
        for exp_row in exp_rows:
            exp = dict(exp_row)
            exp_id = str(exp.get("experiment_id") or "")
            exp_plat = str(exp.get("platform") or "").strip()
            primary_metric = str(exp.get("primary_metric") or "").strip()
            if not exp_id or not exp_plat or not primary_metric:
                continue

            try:
                validate_platform_primary_metric(exp_plat, primary_metric)
            except PlatformMetricPolicyError:
                continue

            has_formal = conn.execute(
                """
                SELECT 1 FROM experiment_evaluations
                WHERE experiment_id = ? AND obs_window = ? AND is_interim = 0
                LIMIT 1
                """,
                (exp_id, win),
            ).fetchone()
            if has_formal is not None:
                continue

            assign_rows = conn.execute(
                """
                SELECT arm, pub_id, obs_snapshot_id
                FROM experiment_assignments
                WHERE experiment_id = ?
                  AND assignment_status = 'observed_valid'
                  AND obs_snapshot_id IS NOT NULL
                  AND pub_id IS NOT NULL
                """,
                (exp_id,),
            ).fetchall()
            control_valid_n = 0
            treatment_valid_n = 0
            for a in assign_rows:
                arm = str(a["arm"] or "").strip()
                if arm not in ("control", "treatment"):
                    continue
                try:
                    validate_experiment_snapshot_for_binding(
                        conn,
                        exp=exp,
                        pub_id=str(a["pub_id"]),
                        obs_snapshot_id=int(a["obs_snapshot_id"]),
                        expected_obs_window=win,
                    )
                except ValueError:
                    continue
                if arm == "control":
                    control_valid_n += 1
                else:
                    treatment_valid_n += 1

            min_sample = max(1, int(exp.get("min_sample_per_arm") or 5))
            if control_valid_n >= min_sample and treatment_valid_n >= min_sample:
                pm = lookup.get(exp_plat) or _DEFAULT_PLAT_META.get(exp_plat) or {"shortName": exp_plat, "color": "#94a3b8"}
                ready_items.append({
                    "experimentId": exp_id,
                    "name": str(exp.get("name") or exp_id),
                    "platform": exp_plat,
                    "platformName": str(pm.get("shortName") or pm.get("name") or exp_plat),
                    "platformColor": str(pm.get("color") or "#94a3b8"),
                    "variableName": str(exp.get("variable_name") or ""),
                    "primaryMetric": primary_metric,
                    "obsWindow": win,
                    "minSamplePerArm": min_sample,
                    "controlValidN": control_valid_n,
                    "treatmentValidN": treatment_valid_n,
                })
        return ready_items
    except Exception as exc:
        _logger.warning("Growth ready-to-evaluate query failed: %s", exc)
        return []
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


_DECISION_ACTION_PRIORITY: dict[str, int] = {
    "scale_up": 3,
    "publish": 2,
    "scale_down": 1,
    "hold_zero": 0,
    "global_capped": 0,
}


def _apply_global_quota_cap(
    decisions_by_plat: dict[str, dict[str, Any]],
    platform_order: list[str],
    global_daily_max: int,
    platform_priority_scores: dict[str, float] | None = None,
) -> tuple[dict[str, dict[str, Any]], int, int, int]:
    """强制执行全局配额优先于平台配额：按决策优先级与机会质量分分配，而非单纯依赖平台顺序。

    排序键（降序）：
    1. decisionAction 优先级（scale_up > publish > scale_down）
    2. 平台最高达标机会分（platform_priority_scores）
    3. 平台保底软目标（softTargetMin）
    4. platform_order 索引（仅作完全并列时的确定性平手决胜）
    """
    gmax = max(0, int(global_daily_max))
    budget = gmax
    scores = platform_priority_scores or {}
    order_idx = {pid: idx for idx, pid in enumerate(platform_order)}

    raw_by_plat: dict[str, int] = {}
    for pid in platform_order:
        src = decisions_by_plat.get(pid) or {}
        hard_max = max(0, int(src.get("hardMax", 1) or 0))
        raw_rec = max(0, int(src.get("recommendedCount") or 0))
        if str(src.get("decisionAction") or "") == "hold_zero" or hard_max == 0:
            raw_rec = 0
        else:
            raw_rec = min(raw_rec, hard_max)
        raw_by_plat[pid] = raw_rec

    def _rank_key(pid: str) -> tuple[int, float, int, int]:
        src = decisions_by_plat.get(pid) or {}
        act_prio = _DECISION_ACTION_PRIORITY.get(str(src.get("decisionAction") or ""), 0)
        opp_score = float(scores.get(pid, src.get("priorityScore") or 0.0))
        soft_min = max(0, int(src.get("softTargetMin") or 0))
        return (act_prio, opp_score, soft_min, -order_idx.get(pid, 999))

    alloc_order = sorted(platform_order, key=_rank_key, reverse=True)
    eff_by_plat: dict[str, int] = {pid: 0 for pid in platform_order}
    for pid in alloc_order:
        raw_rec = raw_by_plat[pid]
        if raw_rec <= 0 or budget <= 0:
            continue
        eff = min(raw_rec, budget)
        eff_by_plat[pid] = eff
        budget -= eff

    capped: dict[str, dict[str, Any]] = {}
    raw_total = 0
    effective_total = 0
    for pid in platform_order:
        src = dict(decisions_by_plat.get(pid) or {})
        raw_rec = raw_by_plat[pid]
        eff_rec = eff_by_plat[pid]
        raw_total += raw_rec
        effective_total += eff_rec
        delta = raw_rec - eff_rec
        src["rawRecommendedCount"] = raw_rec
        src["recommendedCount"] = eff_rec
        src["globalDailyMax"] = gmax
        src["globalCapped"] = delta > 0
        src["globalCappedDelta"] = delta
        if delta > 0:
            cap_note = f"受全局日上限（{gmax} 条）与机会优先级约束，原建议 {raw_rec} 条已缩减为 {eff_rec} 条"
            old_rationale = str(src.get("rationaleSummary") or "").strip()
            src["rationaleSummary"] = f"{cap_note}；{old_rationale}" if old_rationale else cap_note
            if eff_rec == 0:
                src["decisionAction"] = "global_capped"
        capped[pid] = src
    return capped, raw_total, effective_total, max(0, raw_total - effective_total)


def _compute_platform_publish_status(
    *,
    pid: str,
    name: str,
    color: str,
    dec: dict[str, Any],
    pub_cnt: int,
    draft_cnt: int,
    sched_cnt: int,
    ready_cnt: int,
    window_text: str = "",
) -> dict[str, Any]:
    """统一后端状态计算器：输出完整状态码、视觉色阶、文案与脚注，前端只渲染不再二次判断。

    hardMax 业务语义（与 resource_constraints.py 一致）：
    - hardMax >= 0 始终表示平台日发布硬上限；
    - hardMax == 0 表示今日禁止发布（上限为 0），任何实发 pub_cnt >= 1 均触发 over_cap 超上限警告。
    """
    unit = "篇" if pid in ("wechat_mp", "toutiao") else "条"
    hard_max = max(0, int(dec.get("hardMax", 1) or 0))
    rec_cnt = min(max(0, int(dec.get("recommendedCount") or 0)), hard_max)
    raw_rec_cnt = max(0, int(dec.get("rawRecommendedCount", rec_cnt) or 0))
    global_max = max(0, int(dec.get("globalDailyMax", 4) or 0))
    dec_action = str(dec.get("decisionAction") or ("hold_zero" if rec_cnt == 0 else "publish"))
    global_capped = bool(dec.get("globalCapped", False))
    global_capped_delta = max(0, int(dec.get("globalCappedDelta", 0) or 0))
    rationale = str(dec.get("rationaleSummary") or "").strip()

    sched_total = draft_cnt + sched_cnt
    total_today = pub_cnt + sched_total
    remaining = max(0, rec_cnt - pub_cnt)
    over_cap = max(0, pub_cnt - hard_max)

    if pub_cnt > hard_max:
        st_code = "over_cap"
        st_tone = "danger"
        if hard_max == 0:
            st_label = f"超上限（已发 {pub_cnt} / 禁发上限 0{unit}）"
            st_expl = f"今日平台日上限为 0{unit}（禁止发布），但检测到实际已发布 {pub_cnt}{unit}，请勿继续补发。"
        else:
            st_label = f"超上限（已发 {pub_cnt} / 上限 {hard_max}{unit}）"
            st_expl = f"今日实际已发布 {pub_cnt}{unit}，超过平台日上限 {hard_max}{unit}（超出 {over_cap}{unit}），请勿继续补发。"
        pct = 100
    elif global_capped and rec_cnt == 0 and pub_cnt == 0:
        st_code = "global_capped"
        st_tone = "hold"
        st_label = "全局受限 · 暂缓"
        st_expl = rationale or f"受全局日上限（{global_max} 条）约束，今日暂缓发布。"
        pct = 0
    elif rec_cnt == 0 or dec_action == "hold_zero":
        st_code = "hold_zero"
        st_tone = "hold"
        if pub_cnt > 0:
            st_label = f"已实发 {pub_cnt}{unit} · 建议 0{unit}"
            st_expl = f"今日策略为暂缓发布（建议 0{unit}），但检测到已实发 {pub_cnt}{unit}。"
            pct = 100
        else:
            st_label = f"暂缓发布 · 建议 0{unit}"
            st_expl = rationale or "当前无达标内容机会或受产能约束，今日暂缓发布。"
            pct = 0
    elif pub_cnt >= rec_cnt:
        st_code = "done"
        st_tone = "done"
        st_label = f"今日已实发 {pub_cnt}/{rec_cnt}{unit}"
        st_expl = f"今日建议发布 {rec_cnt}{unit}，已实际发布 {pub_cnt}{unit}，今日发布目标已完成。"
        pct = 100
    elif pub_cnt == 0 and sched_total > 0:
        st_code = "draft_pending"
        st_tone = "warn"
        if draft_cnt > 0 and sched_cnt == 0:
            st_label = f"草稿待发布 {draft_cnt} · 实发 0"
            st_expl = f"已有 {draft_cnt}{unit}推入草稿箱，尚未实际群发（不计入今日实发完成量）。"
        else:
            st_label = f"已排/定时 {sched_total} · 实发 0"
            st_expl = f"已有 {sched_total}{unit}处于定时/草稿待发布状态，尚未实际发布（不计入今日实发完成量）。"
        pct = 0
    elif 0 < pub_cnt < rec_cnt:
        st_code = "partial"
        st_tone = "warn"
        st_label = f"已实发 {pub_cnt}/{rec_cnt}{unit} · 待发 {remaining}{unit}"
        st_expl = f"今日已实发 {pub_cnt}{unit}，距离建议量 {rec_cnt}{unit} 还差 {remaining}{unit}。"
        pct = min(99, max(1, round((pub_cnt / rec_cnt) * 100))) if rec_cnt > 0 else 0
    else:
        st_code = "pending"
        st_tone = "todo"
        st_label = f"待发 {rec_cnt}{unit} · 上限 {hard_max}{unit}"
        st_expl = f"今日建议发布 {rec_cnt}{unit}（平台日上限 {hard_max}{unit}），当前可发库存 {ready_cnt}{unit}。"
        pct = 0

    foot_parts = [f"建议 {rec_cnt}", f"可发库存 {ready_cnt}", f"日上限 {hard_max}"]
    if st_code in ("hold_zero", "global_capped") and rationale:
        foot_parts.append(rationale)
    elif window_text:
        foot_parts.append(window_text)
    foot_text = " · ".join(foot_parts)

    return {
        "platform": pid,
        "name": name,
        "color": color,
        "unit": unit,
        "count": total_today,
        "publishedTodayCount": pub_cnt,
        "draftTodayCount": draft_cnt,
        "scheduledTodayCount": sched_total,
        "remainingCount": remaining,
        "overCapCount": over_cap,
        "readyInventoryCount": ready_cnt,
        "status": st_code,
        "statusTone": st_tone,
        "statusLabel": st_label,
        "statusExplanation": st_expl,
        "progressPct": pct,
        "quotaFootText": foot_text,
        "recommendedCount": rec_cnt,
        "rawRecommendedCount": raw_rec_cnt,
        "globalCapped": global_capped,
        "globalCappedDelta": global_capped_delta,
        "hardMax": hard_max,
        "globalDailyMax": global_max,
        "decisionAction": dec_action,
        "decisionStatus": str(dec.get("decisionStatus") or "proposed"),
        "decisionDate": str(dec.get("decisionDate") or ""),
        "rationaleSummary": rationale,
        "decisionSource": str(dec.get("decisionSource") or "growth_os"),
    }


def _build_daily_publishing_brief(
    *,
    platforms: list[dict[str, Any]],
    all_items: list[dict[str, Any]],
    episodes: list[dict[str, Any]],
    articles: list[dict[str, Any]],
    ideas: list[dict[str, Any]],
    categories: list[dict[str, Any]],
    active_filter: str,
    growth_db_path: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """生成首页核心模块：「今天发了什么」与「下一步发什么」（统一消费 Growth OS 决策与资源约束）。"""
    now_bjt = datetime.now(BJT_TZ)
    tomorrow_bjt_dt = now_bjt + timedelta(days=1)
    today_bjt = now_bjt.strftime("%Y-%m-%d")
    tomorrow_bjt = tomorrow_bjt_dt.strftime("%Y-%m-%d")
    today_local = datetime.now().strftime("%Y-%m-%d")
    weights = _load_winning_weights()
    plat_lookup = {p["id"]: p for p in platforms}
    cat_lookup = {c["name"]: c for c in categories}
    ep_by_slug = {e["dirSlug"]: e for e in episodes}
    schedules = list_schedules()
    ws_meta_dismiss = load_workspace_meta()
    tt_articles = list_toutiao_articles_for_dashboard(ws_meta_dismiss)

    # ---------------- 1. 今天发了什么 (todayPublished) ----------------
    today_items: list[dict[str, Any]] = []
    seen_today: set[tuple[str, str]] = set()

    def _add_today(rec: dict[str, Any]) -> None:
        key = (rec["platform"], rec.get("slug") or rec["id"])
        if key in seen_today:
            return
        seen_today.add(key)
        today_items.append(rec)

    # 1a. 公众号：今日已发布 / 今日定时待发 / 已推草稿箱（严格按北京时间，线上真实记录为最高权威）
    future_cutoff_bjt = (now_bjt + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M")
    mp_meta = plat_lookup.get("wechat_mp", {"shortName": "公众号", "color": "#f5c518"})
    mp_live_by_slug = {
        str(it.get("slug")): it
        for it in all_items
        if it.get("platform") == "wechat_mp" and it.get("slug")
    }
    for art in articles:
        am = art.get("meta") or {}
        status = str(am.get("status") or "draft")
        live_it = mp_live_by_slug.get(art["slug"])
        live_pub_bjt = _bjt_date_from_str(str((live_it or {}).get("publishedAt") or ""), assume_bjt=True)
        pub_raw = str(am.get("publishedAtBjt") or "").strip()
        pub_bjt = _bjt_date_from_str(pub_raw, assume_bjt=True)
        push_bjt = _bjt_date_from_str(str(am.get("pushedAtBjt") or ""), assume_bjt=True)
        sched_at_raw = str(am.get("scheduledAtBjt") or "").strip()
        sched_at_bjt = _bjt_date_from_str(sched_at_raw, assume_bjt=True)
        sched_bjt = str(art.get("scheduleDateBjt") or "").strip()
        # 线上真实发布时间（live_pub_bjt）为最高权威；绝不凭定时到点自动转正
        is_pub_today = False
        is_sched_today = False
        if live_pub_bjt:
            is_pub_today = (live_pub_bjt == today_bjt)
        elif status == "scheduled":
            is_sched_today = bool(sched_at_bjt and sched_at_bjt == today_bjt)
        elif status == "published":
            is_future_local = (
                len(pub_raw) >= 16
                and pub_raw[4] == "-"
                and pub_raw[10] == " "
                and pub_raw[:16] > future_cutoff_bjt
            )
            if is_future_local:
                is_sched_today = (pub_bjt == today_bjt)
            else:
                is_pub_today = (pub_bjt == today_bjt or sched_bjt == today_bjt)
        is_push_today = (
            (not is_pub_today)
            and (not is_sched_today)
            and (not live_pub_bjt)
            and (status == "draft_pushed" and (sched_bjt == today_bjt or (not sched_bjt and push_bjt == today_bjt)))
        )
        if is_pub_today or is_sched_today or is_push_today:
            cat = _normalize_category(art.get("track"), art.get("title", ""))
            m = am.get("metrics") or {}
            views = (live_it or {}).get("views")
            if views is None:
                views = _safe_int(m.get("views7d") if m.get("views7d") is not None else m.get("views48h"))
            if is_pub_today:
                rec_st = "published"
                rec_lbl = "已发布"
                rec_time = str((live_it or {}).get("publishedAt") or pub_raw or f"{today_bjt} {art.get('scheduleSlotBjt') or ''}").strip()
            elif is_sched_today:
                rec_st = "scheduled"
                rec_lbl = "今日定时待发"
                rec_time = str(sched_at_raw or pub_raw or today_bjt).strip()
            else:
                rec_st = "draft_pushed"
                rec_lbl = "已推草稿箱"
                rec_time = str(am.get("pushedAtBjt") or f"{today_bjt} {art.get('scheduleSlotBjt') or ''}").strip()
            _add_today({
                "platform": "wechat_mp",
                "platformName": mp_meta["shortName"],
                "platformColor": mp_meta["color"],
                "id": f"mp_{art['slug']}",
                "slug": art["slug"],
                "linkType": "article",
                "title": (live_it or {}).get("title") or art.get("title") or art["slug"],
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "publishedAt": rec_time,
                "status": rec_st,
                "statusLabel": rec_lbl,
                "coverUrl": (art.get("build") or {}).get("coverUrl") or (live_it or {}).get("coverUrl"),
                "views": views if is_pub_today else None,
                "likes": (live_it or {}).get("likes") if is_pub_today else None,
                "interactions": (live_it or {}).get("interactions") if is_pub_today else None,
            })

    def _is_toutiao_weitoutiao(rec: dict[str, Any]) -> bool:
        if rec.get("platform") != "toutiao":
            return False
        ctype = str(rec.get("contentType") or "").strip().lower()
        tdesc = str(rec.get("typeDesc") or "").strip()
        title = str(rec.get("title") or "").strip()
        return (
            ctype == "weitoutiao"
            or tdesc == "微头条"
            or bool(rec.get("isGeneratedFromArticle"))
            or title.startswith("[微头条]")
        )

    # 1b. 统一作品列表中今日发布的条目（全平台，含公众号未关联本地草稿的今日线上文章）
    for it in all_items:
        pid = it["platform"]
        pub_at = str(it.get("publishedAt") or it.get("publishedDate") or "").strip()
        if not pub_at:
            continue
        # 快照与本地记录的 publishedAt 均为北京时间，直接按 BJT 解析，避免在 PST 时区被二次 +16h
        bjt_d = _bjt_date_from_str(pub_at, assume_bjt=True)
        if bjt_d != today_bjt:
            continue
        # 若带有精确时分且明显晚于当前北京时间，说明是平台时区偏移导致的异常未来时间戳，不计入今日已发
        if len(pub_at) >= 16 and pub_at[4] == "-" and pub_at[10] == " " and pub_at[:16] > future_cutoff_bjt:
            continue
        pm = plat_lookup.get(pid, {"shortName": pid, "color": "#94a3b8"})
        is_wtt = _is_toutiao_weitoutiao(it)
        _add_today({
            "platform": pid,
            "platformName": pm["shortName"],
            "platformColor": pm["color"],
            "id": it["id"],
            "slug": it.get("slug") or "",
            "linkType": it.get("linkType") or "",
            "contentType": "weitoutiao" if is_wtt else (str(it.get("contentType") or "article") if pid == "toutiao" else ""),
            "countsTowardQuota": (not is_wtt),
            "title": it.get("title") or it["id"],
            "category": it.get("category") or "其他",
            "categoryColor": it.get("categoryColor") or "#94a3b8",
            "publishedAt": pub_at,
            "status": "published",
            "statusLabel": "微头条 · 已发布" if is_wtt else "已发布",
            "coverUrl": it.get("coverUrl"),
            "views": it.get("views"),
            "likes": it.get("likes"),
            "interactions": it.get("interactions"),
        })

    # 1c. 抖音定时队列中今天待触发/已触发的任务
    dy_meta = plat_lookup.get("douyin", {"shortName": "抖音", "color": "#5ac8fa"})
    for job in schedules:
        st = str(job.get("status") or "")
        if st not in ("scheduled", "triggered"):
            continue
        job_bjt = _bjt_date_from_ts(job.get("scheduledTs")) or _bjt_date_from_str(str(job.get("scheduledAt") or ""))
        if job_bjt != today_bjt:
            continue
        slug = str(job.get("slug") or "")
        ep = ep_by_slug.get(slug)
        title = (ep.get("title") if ep else None) or slug or "抖音定时任务"
        cat = _normalize_category(ep.get("contentTrack") if ep else "", title, ep.get("pipeline", "") if ep else "")
        _add_today({
            "platform": "douyin",
            "platformName": dy_meta["shortName"],
            "platformColor": dy_meta["color"],
            "id": f"sched_{job.get('id')}",
            "slug": slug,
            "linkType": "episode" if ep else "",
            "title": title,
            "category": cat,
            "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
            "publishedAt": str(job.get("scheduledAt") or ""),
            "status": "published" if st == "triggered" else "scheduled",
            "statusLabel": "定时已发" if st == "triggered" else "今日定时待发",
            "coverUrl": (ep.get("render") or {}).get("coverUrl") if ep else None,
            "views": None,
            "likes": None,
            "interactions": None,
        })

    # 1c2. 抖音 & 微信视频号：本地手动标记为「已定时」且预定在今天的剧集（绝不计入今日实发）
    wx_meta_plat = plat_lookup.get("wechat_channels", {"shortName": "视频号", "color": "#34c78a"})
    for ep in episodes:
        ep_slug = ep["dirSlug"]
        ep_plats = ((ep.get("meta") or {}).get("platforms") or {})
        for ep_key, dash_pid, p_meta in (
            ("douyin", "douyin", dy_meta),
            ("wechat", "wechat_channels", wx_meta_plat),
        ):
            pm_ep = ep_plats.get(ep_key) or {}
            if not bool(pm_ep.get("scheduled")) or bool(pm_ep.get("published")):
                continue
            sched_raw = str(pm_ep.get("scheduledAt") or "").strip()
            sched_bjt = _bjt_date_from_str(sched_raw, assume_bjt=True)
            if not (sched_bjt and sched_bjt == today_bjt):
                continue
            title = ep.get("title") or ep_slug
            cat = _normalize_category(ep.get("contentTrack"), title, ep.get("pipeline", ""))
            _add_today({
                "platform": dash_pid,
                "platformName": p_meta["shortName"],
                "platformColor": p_meta["color"],
                "id": f"{'dy' if dash_pid == 'douyin' else 'wx'}_sched_{ep_slug}",
                "slug": ep_slug,
                "linkType": "episode",
                "title": title,
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "publishedAt": sched_raw,
                "status": "scheduled",
                "statusLabel": "今日定时待发",
                "coverUrl": (ep.get("render") or {}).get("coverUrl"),
                "views": None,
                "likes": None,
                "interactions": None,
            })

    # 1d. 头条号：今日已发布 / 今日定时待发文章（独立目录 toutiao_articles/）
    # 铁律：绝不因定时时间已到就自动算作已发布，必须以头条线上真实发布记录为准
    tt_meta_plat = plat_lookup.get("toutiao", {"shortName": "头条", "color": "#ef4444"})
    tt_live_by_slug = {
        str(it.get("slug")): it
        for it in all_items
        if it.get("platform") == "toutiao" and it.get("slug") and not _is_toutiao_weitoutiao(it)
    }
    for art in tt_articles:
        tm = art.get("meta") or {}
        status = str(tm.get("status") or "draft")
        live_it = tt_live_by_slug.get(art["slug"])
        live_pub_bjt = _bjt_date_from_str(str((live_it or {}).get("publishedAt") or ""), assume_bjt=True)
        pub_raw = str(tm.get("publishedAtBjt") or "").strip()
        pub_bjt = _bjt_date_from_str(pub_raw, assume_bjt=True)
        sched_raw = str(tm.get("scheduledAtBjt") or "").strip()
        sched_bjt = _bjt_date_from_str(sched_raw, assume_bjt=True)
        tt_ctype = str(tm.get("contentType") or "article").strip().lower()
        is_local_wtt = (tt_ctype == "weitoutiao")

        is_tt_pub_today = False
        is_tt_sched_today = False
        if live_pub_bjt:
            is_tt_pub_today = (live_pub_bjt == today_bjt)
        elif status == "scheduled":
            # 仅当定时在今天时以 scheduled 展示（不计入今日实发）；定时在明天/未来或时间待核实时不计入今天
            is_tt_sched_today = bool(sched_bjt and sched_bjt == today_bjt)
        elif status == "published":
            # 兜底：若本地手动填了未来时间戳，降级按定时处理，绝不提前计入实发
            is_future_local = (
                len(pub_raw) >= 16
                and pub_raw[4] == "-"
                and pub_raw[10] == " "
                and pub_raw[:16] > future_cutoff_bjt
            )
            if is_future_local:
                is_tt_sched_today = (pub_bjt == today_bjt)
            else:
                is_tt_pub_today = (pub_bjt == today_bjt)

        if is_tt_pub_today or is_tt_sched_today:
            cat = _normalize_category(art.get("track"), art.get("title", ""))
            m = tm.get("metrics") or {}
            views = (live_it or {}).get("views")
            if views is None:
                views = _safe_int(m.get("views"))
            if is_tt_pub_today:
                rec_status = "published"
                rec_label = "微头条 · 已发布" if is_local_wtt else "已发布"
                rec_time = str((live_it or {}).get("publishedAt") or pub_raw or today_bjt).strip()
            else:
                rec_status = "scheduled"
                rec_label = "今日定时待发"
                rec_time = str(sched_raw or pub_raw or today_bjt).strip()
            _add_today({
                "platform": "toutiao",
                "platformName": tt_meta_plat["shortName"],
                "platformColor": tt_meta_plat["color"],
                "id": f"tt_{art['slug']}",
                "slug": art["slug"],
                "linkType": "toutiao",
                "contentType": "weitoutiao" if is_local_wtt else "article",
                "countsTowardQuota": (not is_local_wtt),
                "title": (live_it or {}).get("title") or art.get("title") or art["slug"],
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "publishedAt": rec_time,
                "status": rec_status,
                "statusLabel": rec_label,
                "coverUrl": art.get("coverUrl") or (live_it or {}).get("coverUrl"),
                "views": views if is_tt_pub_today else None,
                "likes": (live_it or {}).get("likes") if is_tt_pub_today else None,
                "interactions": (live_it or {}).get("interactions") if is_tt_pub_today else None,
            })

    scoped_today_items = today_items if active_filter == "all" else [x for x in today_items if x["platform"] == active_filter]

    # 统一决策数据源：严格从 Growth OS daily_publish_decisions + resource_constraints 读取
    # 并强制执行「全局配额优先于平台配额」
    today_is_weekend = now_bjt.weekday() >= 5
    tomorrow_is_weekend = tomorrow_bjt_dt.weekday() >= 5
    raw_growth_decisions = _load_growth_daily_decisions(today_bjt, db_path=growth_db_path)
    all_plat_order = [p["id"] for p in platforms] or ["douyin", "wechat_channels", "wechat_mp", "toutiao"]
    explicit_gmax = [
        int(d["globalDailyMax"])
        for d in raw_growth_decisions.values()
        if d.get("decisionSource") != "growth_os_missing" and d.get("globalDailyMax") is not None
    ]
    global_daily_max = min(explicit_gmax) if explicit_gmax else int(
        next(iter(raw_growth_decisions.values()), {}).get("globalDailyMax", 4)
    )
    opp_summary = _load_growth_opportunities_summary(db_path=growth_db_path, ref_date_str=today_bjt)
    playbook_by_plat = _load_growth_applied_playbook_rules(db_path=growth_db_path)
    ready_to_eval_exps = _load_growth_ready_to_evaluate_experiments(
        db_path=growth_db_path,
        obs_window="t_72h",
        active_filter=active_filter,
        plat_lookup=plat_lookup,
    )
    growth_decisions, raw_rec_all, eff_rec_all, global_capped_all = _apply_global_quota_cap(
        raw_growth_decisions,
        all_plat_order,
        global_daily_max,
        platform_priority_scores=opp_summary.get("topScoreByPlatform"),
    )

    def _decision_for(pid: str) -> dict[str, Any]:
        return growth_decisions.get(pid) or {
            "decisionId": "",
            "decisionDate": today_bjt,
            "recommendedCount": 0,
            "rawRecommendedCount": 0,
            "globalCapped": False,
            "globalCappedDelta": 0,
            "decisionAction": "hold_zero",
            "decisionStatus": "uninitialized",
            "rationaleSummary": "尚未生成 Growth OS 发布决策，默认零发观望。",
            "hardMax": 1,
            "softTargetMin": 0,
            "globalDailyMax": global_daily_max,
            "allowZeroPublish": True,
            "enabled": True,
            "decisionSource": "growth_os_missing",
        }

    today_done_by_plat: dict[str, int] = {}
    today_counts_by_plat: dict[str, tuple[int, int, int]] = {}
    for p in platforms:
        pid = p["id"]
        p_items = [x for x in today_items if x["platform"] == pid]
        pub_cnt = sum(1 for x in p_items if x["status"] == "published" and x.get("countsTowardQuota", True))
        draft_cnt = sum(1 for x in p_items if x["status"] == "draft_pushed")
        sched_cnt = sum(1 for x in p_items if x["status"] == "scheduled")
        today_counts_by_plat[pid] = (pub_cnt, draft_cnt, sched_cnt)
        today_done_by_plat[pid] = pub_cnt + draft_cnt + sched_cnt

    # ---------------- 2. 今日待办 / 零发观望 / 明日预排 (tomorrowPlan) ----------------
    dismissed_recs = ws_meta_dismiss.get("dismissedRecommendations") or []
    if not isinstance(dismissed_recs, list):
        dismissed_recs = []

    def _is_dismissed(plat: str, slug: str = "", title: str = "") -> bool:
        s_norm = (slug or "").strip()
        t_norm = (title or "").strip()
        for d in dismissed_recs:
            if not isinstance(d, dict):
                continue
            dp = str(d.get("platform") or "").strip()
            if dp and dp != plat:
                continue
            ds = str(d.get("slug") or "").strip()
            dt = str(d.get("title") or "").strip()
            if s_norm and ds and s_norm == ds:
                return True
            if not s_norm and t_norm and dt and t_norm == dt:
                return True
            if t_norm and dt and not ds and t_norm == dt:
                return True
        return False

    def _dismissed_count(plat: str) -> int:
        return sum(1 for d in dismissed_recs if isinstance(d, dict) and str(d.get("platform") or "").strip() == plat)

    def _target_for_platform(pid: str) -> tuple[str, str, str, str, int, int, bool]:
        """返回 (targetDay, targetDate, targetDateLabel, primaryBadge, targetQuota, remainingSlots, isWeekend)。"""
        dec = _decision_for(pid)
        done_cnt = today_done_by_plat.get(pid, 0)
        rec_cnt = int(dec["recommendedCount"])
        hard_max = int(dec["hardMax"])
        unit = "篇" if pid in ("wechat_mp", "toutiao") else "条"
        if rec_cnt == 0 or dec["decisionAction"] in ("hold_zero", "global_capped"):
            tag = "全局受限暂缓" if dec["decisionAction"] == "global_capped" else "零发观望"
            lbl = f"今日 {today_bjt}（周{_WEEKDAYS_CN[now_bjt.weekday()]} · {tag} 0/{hard_max}{unit}）"
            return ("hold_zero", today_bjt, lbl, tag, 0, 0, today_is_weekend)
        if done_cnt < rec_cnt:
            rem = rec_cnt - done_cnt
            lbl = f"今日 {today_bjt}（周{_WEEKDAYS_CN[now_bjt.weekday()]} · 建议发 {rec_cnt}{unit} / 上限 {hard_max}{unit}）"
            badge = "今日首推" if done_cnt == 0 else f"今日第{done_cnt + 1}{unit}"
            return ("today", today_bjt, lbl, badge, rec_cnt, rem, today_is_weekend)
        lbl = f"明日 {tomorrow_bjt}（周{_WEEKDAYS_CN[tomorrow_bjt_dt.weekday()]} · 预排候选）"
        return ("tomorrow", tomorrow_bjt, lbl, "明日预排", rec_cnt, rec_cnt, tomorrow_is_weekend)

    now_ts_sec = time.time()

    def _freshness_bonus(mtime_ms: Any) -> tuple[float, str]:
        """给近期新渲染成片加新鲜度权重，避免老旧未发库存永久霸占首推位。"""
        n = _safe_num(mtime_ms)
        if n is None or n <= 0:
            return 0.0, ""
        ts_sec = n / 1000.0 if n > 1e11 else n
        age_hours = max(0.0, (now_ts_sec - ts_sec) / 3600.0)
        if age_hours <= 24.0:
            return 22.0, "24h 内新成片（优先尝鲜）"
        if age_hours <= 72.0:
            return 14.0, "近 3 天新成片"
        if age_hours <= 168.0:
            return 6.0, ""
        if age_hours > 336.0:
            return -4.0, ""
        return 0.0, ""

    unused_ideas = [i for i in ideas if not i.get("hasEpisode")]
    tomorrow_platforms: list[dict[str, Any]] = []

    growth = _compute_platform_growth_stats(all_items)

    def _cat_bonus_and_reason(cat_name: str) -> tuple[float, str]:
        cs = cat_lookup.get(cat_name)
        if not cs:
            return 0.0, ""
        if cs.get("followersPer1kViews") is not None:
            return min(15.0, float(cs["followersPer1kViews"]) * 0.5), f"「{cat_name}」类目每千播放涨粉 {cs['followersPer1kViews']}"
        if cs.get("avgWeightedScore"):
            return min(12.0, float(cs["avgWeightedScore"]) * 0.15), f"「{cat_name}」类目均互动分 {cs['avgWeightedScore']}（{cs['count']}条）"
        return 0.0, ""

    # 2a. 抖音推荐（基于实测：开源工具贡献 >80% 涨粉，科普百科千粉极低；核心瓶颈为 2s 跳出率；工作日双更/周末单更）
    if active_filter in ("all", "douyin"):
        dy_target_day, dy_target_date, dy_target_label, dy_primary_badge, dy_quota, dy_rem, dy_is_wknd = _target_for_platform("douyin")
        dy_g = growth["douyin"]
        dy_bounce_tip = (
            f"发前核对前 2 秒直接出结果画面（账号中位 2s 跳出 {dy_g['medianBounce']}%），发后 5 分钟补置顶二选一首评"
            if dy_g.get("medianBounce") is not None and dy_g["medianBounce"] > 30
            else "前 2 秒直出神器运行结果，发后 5 分钟补置顶二选一首评拉动评论"
        )
        dy_cands: list[dict[str, Any]] = []
        scheduled_dy_slugs: set[str] = set()
        for job in schedules:
            if job.get("status") != "scheduled":
                continue
            job_bjt = _bjt_date_from_ts(job.get("scheduledTs")) or _bjt_date_from_str(str(job.get("scheduledAt") or ""))
            if job_bjt != dy_target_date:
                continue
            slug = str(job.get("slug") or "")
            ep = ep_by_slug.get(slug)
            scheduled_dy_slugs.add(slug)
            title = (ep.get("title") if ep else None) or slug
            cat = _normalize_category(ep.get("contentTrack") if ep else "", title, ep.get("pipeline", "") if ep else "")
            dy_cands.append({
                "kind": "episode",
                "slug": slug,
                "title": title,
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "coverUrl": (ep.get("render") or {}).get("coverUrl") if ep else None,
                "readiness": "scheduled",
                "readinessLabel": "已排期定时",
                "score": 1000.0,
                "reasons": [f"已在抖音定时队列排期（{job.get('scheduledAt') or dy_target_date}）", "到点将自动执行投稿，建议提前核对封面与首评"],
                "tip": dy_bounce_tip,
                "actionType": "open_episode_publish",
                "actionLabel": "查看排期",
                "scheduledAt": str(job.get("scheduledAt") or ""),
                "_mtime": float((ep.get("render") or {}).get("finalMtime") or 0) if ep else 0.0,
            })

        ready_dy_count = 0
        for ep in episodes:
            slug = ep["dirSlug"]
            if slug in scheduled_dy_slugs:
                continue
            if _is_dismissed("douyin", slug, ep.get("title") or ""):
                continue
            cls = classify_episode_for_platform(ep, "douyin")
            c_state = cls["candidateState"]
            if c_state in ("unavailable", "needs_review"):
                continue
            render = ep.get("render") or {}
            has_final = bool(render.get("hasFinal"))
            has_cover = bool(render.get("hasCover"))
            is_ready = (c_state == "ready")
            is_stale = (c_state == "stale")
            if is_ready:
                ready_dy_count += 1
            title = ep.get("title") or slug
            track = str(ep.get("contentTrack") or "")
            cat = _normalize_category(track, title, ep.get("pipeline", ""))
            full_text = f"{title} {ep.get('topic') or ''} {' '.join(ep.get('tags') or [])}".lower()
            sc = 120.0 if is_ready else (65.0 if c_state == "needs_asset" else (30.0 if is_stale else 40.0))
            reasons: list[str] = []
            if is_ready:
                dur = render.get("actualDurationSec")
                dur_sec = float(dur) if dur else None
                reasons.append("成片已渲染就绪" + (f"（{round(dur_sec)}s）" if dur_sec else "") + " + 封面齐全")
                if cls.get("crossPlatformEligible"):
                    reasons.append("跨平台未发：另一平台已发，抖音尚未发布")
                if dur_sec and 45.0 <= dur_sec <= 65.0:
                    sc += 10.0
                f_sc, f_reason = _freshness_bonus(render.get("finalMtime"))
                sc += f_sc
                if f_reason:
                    reasons.append(f_reason)
            elif is_stale:
                reasons.append("成片待更新（脚本已改但未重渲，不计入直接可发）")
            elif c_state == "needs_asset":
                reasons.append("成片已就绪但缺少封面，补齐封面后可发")
            else:
                reasons.append("脚本已建档，尚未渲染成片")
            if has_cover:
                sc += 15.0
            if ep.get("primaryPlatform") == "douyin":
                sc += 20.0
            # 抖音实测类目分化：开源工具重加权，科普百科降权
            if cat == "开源工具":
                sc += 30.0
                if dy_g.get("toolFpk") is not None:
                    reasons.append(f"命中抖音主力涨粉赛道「开源工具」（千粉 {dy_g['toolFpk']}）")
            elif cat == "科普百科":
                sc -= 25.0
                if dy_g.get("sciFpk") is not None:
                    reasons.append(f"科普百科在抖音千粉仅 {dy_g['sciFpk']}，建议优先主发视频号")
            # 抖音高转化关键词加权
            dy_kw_hits = [k for k in _DY_PROVEN_KEYWORDS if k in full_text]
            if dy_kw_hits:
                sc += min(24.0, len(dy_kw_hits) * 12.0)
                reasons.append(f"命中高吸粉词「{'/'.join(dy_kw_hits[:2])}」")
            w_sc, w_hits = _score_text_weights(full_text, track, weights)
            sc += w_sc
            if w_hits and len(reasons) < 3:
                reasons.append("；".join(w_hits[:2]))
            if (ep.get("validation") or {}).get("status") == "ok":
                sc += 8.0
            dy_plat_meta = (((ep.get("meta") or {}).get("platforms") or {}).get("douyin") or {})
            is_dy_sched = bool(dy_plat_meta.get("scheduled")) and not bool(dy_plat_meta.get("published"))
            dy_sched_at = str(dy_plat_meta.get("scheduledAt") or "").strip()
            if is_dy_sched:
                reasons.insert(0, f"已在抖音标记定时（{dy_sched_at or '原定时时间待核实'}，待线上同步确认实发）")
            dy_cands.append({
                "kind": "episode",
                "slug": slug,
                "title": title,
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "coverUrl": render.get("coverUrl"),
                "readiness": "scheduled" if is_dy_sched else ("ready" if is_ready else ("stale" if is_stale else ("needs_asset" if c_state == "needs_asset" else "needs_render"))),
                "readinessLabel": "已定时·待线上确认" if is_dy_sched else ("成片就绪·可直接发" if is_ready else ("成片待更新" if is_stale else ("待补齐封面" if c_state == "needs_asset" else "脚本待渲染"))),
                "candidateState": c_state,
                "score": round(sc, 1),
                "reasons": reasons[:3],
                "tip": dy_bounce_tip,
                "actionType": "open_episode_publish" if (is_ready or is_dy_sched) else "open_episode_script",
                "actionLabel": "查看定时" if is_dy_sched else ("去发布" if is_ready else ("重新渲染" if is_stale else "去渲染")),
                "scheduledAt": dy_sched_at,
                "_mtime": float(render.get("finalMtime") or 0),
            })

        if len(dy_cands) < 3:
            scored_dy_ideas: list[tuple[float, dict[str, Any], str, list[str]]] = []
            for idea in unused_ideas:
                title = idea.get("title") or ""
                cat = _normalize_category(idea.get("mainType"), title)
                full_text = f"{title} {idea.get('topic') or ''}".lower()
                is_ai_tool = (idea.get("mainType") == "ai_tools" or cat == "开源工具")
                w_sc, w_hits = _score_text_weights(full_text, str(idea.get("mainType") or ""), weights)
                dy_kw_hits = [k for k in _DY_PROVEN_KEYWORDS if k in full_text]
                sc = (35.0 if is_ai_tool else (5.0 if cat != "科普百科" else -10.0)) + (8.0 if idea.get("priority") == "S" else 0.0) + min(20.0, len(dy_kw_hits) * 10.0) + w_sc
                reasons = [f"选题库优先级 {idea.get('priority') or 'S'}，尚未制作"]
                if dy_kw_hits:
                    reasons.append(f"命中抖音高吸粉词「{'/'.join(dy_kw_hits[:2])}」")
                elif w_hits:
                    reasons.append("；".join(w_hits[:2]))
                elif idea.get("logic"):
                    reasons.append(str(idea["logic"])[:46])
                scored_dy_ideas.append((sc, idea, cat, reasons))
            scored_dy_ideas.sort(key=lambda x: x[0], reverse=True)
            for sc, idea, cat, reasons in scored_dy_ideas:
                if len(dy_cands) >= 3:
                    break
                dy_cands.append({
                    "kind": "idea",
                    "slug": idea.get("slug") or "",
                    "title": idea.get("title") or "",
                    "category": cat,
                    "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                    "coverUrl": None,
                    "readiness": "idea",
                    "readinessLabel": "选题待制作",
                    "score": round(sc, 1),
                    "reasons": reasons[:3],
                    "tip": dy_bounce_tip,
                    "actionType": "create_episode",
                    "actionLabel": "一键新建",
                    "scheduledAt": "",
                    "_mtime": 0.0,
                })

        dy_cands.sort(key=lambda x: (x["score"], x.get("_mtime", 0.0)), reverse=True)
        for item in dy_cands:
            item.pop("_mtime", None)
        dy_hint = (
            f"重仓「开源工具/万星神器」（实测千粉 {dy_g['toolFpk']} vs 科普 {dy_g['sciFpk']}），优先 45–65s 新成片"
            if dy_g.get("toolFpk") is not None and dy_g.get("sciFpk") is not None
            else "优先开源工具/实操短视频（45–65s），按成片就绪度 + 新鲜度 + 高吸粉词排序"
        )
        dy_dec = _decision_for("douyin")
        dy_is_hold = (dy_target_day == "hold_zero")
        tomorrow_platforms.append({
            "platform": "douyin",
            "name": dy_meta["shortName"],
            "fullName": "抖音开放平台",
            "color": dy_meta["color"],
            "targetDay": dy_target_day,
            "targetDateBjt": dy_target_date,
            "targetDateLabel": dy_target_label,
            "primaryBadge": dy_primary_badge,
            "dailyQuota": dy_quota,
            "recommendedCount": int(dy_dec["recommendedCount"]),
            "hardMax": int(dy_dec["hardMax"]),
            "globalDailyMax": int(dy_dec["globalDailyMax"]),
            "decisionAction": dy_dec["decisionAction"],
            "decisionStatus": dy_dec["decisionStatus"],
            "decisionDate": dy_dec["decisionDate"],
            "rationaleSummary": dy_dec["rationaleSummary"],
            "decisionSource": dy_dec["decisionSource"],
            "isWeekendTarget": dy_is_wknd,
            "recommendedWindow": "午 12:00–12:30 或 晚 19:00–20:00 BJT",
            "strategyHint": dy_dec["rationaleSummary"] if dy_is_hold else (dy_hint + f" · 今日建议 {dy_quota} 条（待补 {dy_rem} 条，上限 {dy_dec['hardMax']} 条）"),
            "primary": None if dy_is_hold else (dy_cands[0] if dy_cands else None),
            "backups": dy_cands[:2] if dy_is_hold else dy_cands[1:3],
            "pendingReadyCount": ready_dy_count,
            "dismissedCount": _dismissed_count("douyin"),
            "warning": "" if (dy_is_hold or ready_dy_count > 0 or scheduled_dy_slugs) else "当前抖音待发队列无已渲染成片，建议先渲染或新建一条开源工具视频",
            "appliedPlaybookRules": playbook_by_plat.get("douyin", []),
        })

    # 2b. 视频号推荐：实时热点/大人物突发（冲高播）+ 爆款蒸馏/视觉散文（对标灯塔 3,505 播/22 转发/104 赞）；工作日双槽/周末单更
    if active_filter in ("all", "wechat_channels"):
        wx_target_day, wx_target_date, wx_target_label, wx_primary_badge, wx_quota, wx_rem, wx_is_wknd = _target_for_platform("wechat_channels")
        wx_meta = plat_lookup.get("wechat_channels", {"shortName": "视频号", "color": "#34c78a"})
        realtime_hots = _load_realtime_hot_topics(limit=10)
        hot_kw_pool: set[str] = set()
        for ht in realtime_hots:
            for kw in ht.get("keywords") or []:
                hot_kw_pool.add(kw.lower())

        wx_hot_tip = "紧扣实时热点/大人物冲突（对标巴菲特 7,001 / 黄仁勋 3,806 播），前 3 秒直接抛核心数字与反差，短标题 6–16 字纯中文"
        wx_distill_tip = "复用昨天《灯塔》(3,505播/22转/104赞) 蒸馏视觉散文节奏：暗夜暖金 + 具象隐喻，目标完播 ≥15%、转发 ≥1.5%"

        # 读取 Growth OS content_platform_targets 中已排期到目标日期的视频号内容
        wx_planned_by_slug: dict[str, dict[str, Any]] = {}
        try:
            import sqlite3 as _sqlite3
            _tdb = growth_db_path or (ROOT_DIR / "data" / "growth.sqlite3")
            if _tdb.is_file():
                _c = _sqlite3.connect(f"file:{_tdb}?mode=ro", uri=True)
                _c.row_factory = _sqlite3.Row
                for _r in _c.execute(
                    """
                    SELECT c.local_slug, c.metadata_json, t.planned_publish_date, t.priority_score, t.target_status
                    FROM content_platform_targets t
                    JOIN contents c ON c.content_id = t.content_id
                    WHERE t.platform = 'wechat_channels'
                      AND t.planned_publish_date = ?
                      AND t.target_status IN ('planned', 'queued')
                    ORDER BY COALESCE(t.priority_score, 0) DESC
                    """,
                    (wx_target_date,),
                ).fetchall():
                    _ls = str(_r["local_slug"] or "").strip()
                    if _ls:
                        _slug_key = _ls.rstrip("/").split("/")[-1]
                        wx_planned_by_slug[_slug_key] = dict(_r)
                _c.close()
        except Exception:
            wx_planned_by_slug = {}

        wx_scheduled_cands: list[dict[str, Any]] = []
        wx_hot_cands: list[dict[str, Any]] = []
        wx_distill_cands: list[dict[str, Any]] = []
        ready_wx_count = 0

        for ep in episodes:
            slug = ep["dirSlug"]
            if _is_dismissed("wechat_channels", slug, ep.get("title") or ""):
                continue
            cls = classify_episode_for_platform(ep, "wechat_channels")
            c_state = cls["candidateState"]
            if c_state in ("unavailable", "needs_review"):
                continue
            render = ep.get("render") or {}
            meta = ep.get("meta") or {}
            has_final = bool(render.get("hasFinal"))
            has_cover = bool(render.get("hasCover"))
            is_ready = (c_state == "ready")
            is_stale = (c_state == "stale")
            if is_ready:
                ready_wx_count += 1
            title = ep.get("title") or slug
            track = str(ep.get("contentTrack") or "")
            theme = str(ep.get("theme") or "").lower()
            cat = _normalize_category(track, title, ep.get("pipeline", ""))
            full_text = f"{title} {ep.get('topic') or ''} {' '.join(ep.get('tags') or [])}".lower()

            is_distill_style = (
                theme in ("cinematic_essay", "geo_poetry")
                or track in ("cinematic_essay", "geo_poetry")
                or any(k in full_text for k in _WX_DISTILL_KEYWORDS)
            )
            matched_hot_kws = [k for k in hot_kw_pool if len(k) >= 2 and k in full_text]
            break_hits = [k for k in _WX_BREAK_KEYWORDS if k in full_text]
            scene_hits = [k for k in _WX_SCENE_KEYWORDS if k in full_text]

            sc = 115.0 if is_ready else (60.0 if c_state == "needs_asset" else (25.0 if is_stale else 35.0))
            reasons: list[str] = []
            if is_ready:
                dur = render.get("actualDurationSec")
                reasons.append("成片已渲染就绪" + (f"（{round(float(dur))}s）" if dur else "") + " + 封面齐全")
                if cls.get("crossPlatformEligible"):
                    reasons.append("跨平台未发：抖音已发，视频号尚未发布")
                f_sc, f_reason = _freshness_bonus(render.get("finalMtime"))
                sc += f_sc
                if f_reason:
                    reasons.append(f_reason)
            elif is_stale:
                reasons.append("成片待更新（脚本已改但未重渲，不计入直接可发）")
            elif c_state == "needs_asset":
                reasons.append("成片已就绪但缺少封面，补齐封面后可发")
            else:
                reasons.append("脚本已建档，尚未渲染成片")
            if has_cover:
                sc += 15.0
            if ep.get("primaryPlatform") == "wechat":
                sc += 20.0
            if (ep.get("validation") or {}).get("status") == "ok":
                sc += 8.0

            if slug in wx_planned_by_slug:
                _pl = wx_planned_by_slug[slug]
                _pl_meta = {}
                try:
                    _pl_meta = json.loads(_pl.get("metadata_json") or "{}")
                except Exception:
                    _pl_meta = {}
                _slot_bjt = str(_pl_meta.get("planned_slot_bjt") or ("10:30" if wx_is_wknd else "20:00"))
                _slot_lbl = str(_pl_meta.get("planned_slot_label") or ("周末上午黄金档" if wx_is_wknd else "晚间黄金档"))
                _rec_meta = (meta.get("recommendation") or {})
                _plan_reasons = [
                    f"已排期 {wx_target_date} {_slot_bjt} BJT（{_slot_lbl} · 单日单发）",
                    "成片已渲染就绪" + (f"（{round(float(render.get('actualDurationSec')))}s）" if render.get("actualDurationSec") else "") + (" + 封面齐全" if has_cover else ""),
                ]
                if _rec_meta.get("reason"):
                    _plan_reasons.append(str(_rec_meta["reason"])[:48])
                wx_scheduled_cands.append({
                    "kind": "episode",
                    "slug": slug,
                    "title": title,
                    "category": cat,
                    "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                    "coverUrl": render.get("coverUrl"),
                    "readiness": "scheduled" if has_final else "needs_render",
                    "readinessLabel": "已排期·成片就绪" if has_final else "已排期·待渲染",
                    "score": 1000.0 + float(_pl.get("priority_score") or 0.0),
                    "reasons": _plan_reasons[:3],
                    "tip": "成片已内置中文配音 + 帧级拟音 + 《和乐府 - 千年之后》，视频号后台直接上传并复制发布文案，切勿叠加第二层 BGM",
                    "actionType": "open_episode_publish" if has_final else "open_episode_script",
                    "actionLabel": "去发布" if has_final else "去渲染",
                    "scheduledAt": f"{wx_target_date} {_slot_bjt} BJT",
                    "_slotTime": f"{_slot_bjt} BJT",
                    "_slotLabel": f"已排期 · {_slot_lbl}",
                    "_mtime": float(render.get("finalMtime") or 0),
                })
                continue

            wx_plat_meta = ((meta.get("platforms") or {}).get("wechat") or {})
            is_wx_sched = bool(wx_plat_meta.get("scheduled")) and not bool(wx_plat_meta.get("published"))
            wx_sched_at = str(wx_plat_meta.get("scheduledAt") or "").strip()
            if is_wx_sched:
                reasons.insert(0, f"已在视频号标记定时（{wx_sched_at or '原定时时间待核实'}，待线上同步确认实发）")

            if is_distill_style:
                if theme == "cinematic_essay" or track == "cinematic_essay":
                    sc += 42.0
                    reasons.append("命中「暗夜暖金·视觉散文」蒸馏爆款线（对标灯塔 3,505 播）")
                elif theme == "geo_poetry" or track == "geo_poetry":
                    sc += 34.0
                    reasons.append("命中「星轨几何诗」视觉蒸馏线（高完播/高赞）")
                else:
                    sc += 28.0
                    reasons.append("命中具象生活隐喻/反常识蒸馏模型（对标灯塔/半夜醒来 3k+ 播）")
                if scene_hits:
                    sc += 12.0
                wx_distill_cands.append({
                    "kind": "episode",
                    "slug": slug,
                    "title": title,
                    "category": "情感视觉" if theme in ("cinematic_essay", "geo_poetry") else cat,
                    "categoryColor": CATEGORY_COLORS.get("情感视觉" if theme in ("cinematic_essay", "geo_poetry") else cat, "#94a3b8"),
                    "coverUrl": render.get("coverUrl"),
                    "readiness": "scheduled" if is_wx_sched else ("ready" if is_ready else ("stale" if is_stale else ("needs_asset" if c_state == "needs_asset" else "needs_render"))),
                    "readinessLabel": "已定时·待线上确认" if is_wx_sched else ("成片就绪·可直接发" if is_ready else ("成片待更新" if is_stale else ("待补齐封面" if c_state == "needs_asset" else "脚本待渲染"))),
                    "candidateState": c_state,
                    "score": round(sc, 1),
                    "reasons": reasons[:3],
                    "tip": wx_distill_tip,
                    "actionType": "open_episode_publish" if (is_ready or is_wx_sched) else "open_episode_script",
                    "actionLabel": "查看定时" if is_wx_sched else ("去发布" if is_ready else ("重新渲染" if is_stale else "去渲染")),
                    "scheduledAt": wx_sched_at,
                    "_mtime": float(render.get("finalMtime") or 0),
                })
            else:
                if matched_hot_kws:
                    sc += 38.0
                    reasons.append(f"命中当前实时热点词「{'/'.join(matched_hot_kws[:2])}」")
                if break_hits:
                    sc += 24.0
                    reasons.append("命中大人物/权威突发高播模型（对标 3k–7k 播）")
                if scene_hits:
                    sc += 12.0
                if not scene_hits and not matched_hot_kws and any(k in full_text for k in _WX_ABSTRACT_PENALTY):
                    sc -= 18.0
                    reasons.append("纯抽象心理学概念，实测完播偏低")
                wx_hot_cands.append({
                    "kind": "episode",
                    "slug": slug,
                    "title": title,
                    "category": cat,
                    "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                    "coverUrl": render.get("coverUrl"),
                    "readiness": "scheduled" if is_wx_sched else ("ready" if is_ready else ("stale" if is_stale else ("needs_asset" if c_state == "needs_asset" else "needs_render"))),
                    "readinessLabel": "已定时·待线上确认" if is_wx_sched else ("成片就绪·可直接发" if is_ready else ("成片待更新" if is_stale else ("待补齐封面" if c_state == "needs_asset" else "脚本待渲染"))),
                    "candidateState": c_state,
                    "score": round(sc, 1),
                    "reasons": reasons[:3],
                    "tip": wx_hot_tip,
                    "actionType": "open_episode_publish" if (is_ready or is_wx_sched) else "open_episode_script",
                    "actionLabel": "查看定时" if is_wx_sched else ("去发布" if is_ready else ("重新渲染" if is_stale else "去渲染")),
                    "scheduledAt": wx_sched_at,
                    "_mtime": float(render.get("finalMtime") or 0),
                })

        realtime_idea_cands: list[dict[str, Any]] = []
        for idx, ht in enumerate(realtime_hots):
            ht_title = ht["title"]
            if _is_dismissed("wechat_channels", "", ht_title):
                continue
            if len(realtime_idea_cands) >= 3:
                break
            ht_cat = _normalize_category("", ht_title)
            realtime_idea_cands.append({
                "kind": "idea",
                "slug": "",
                "title": ht_title,
                "category": "深度热点" if ht_cat == "其他" else ht_cat,
                "categoryColor": CATEGORY_COLORS.get("深度热点" if ht_cat == "其他" else ht_cat, "#f5c518"),
                "coverUrl": None,
                "readiness": "idea",
                "readinessLabel": f"🔥 {ht['tag']}·现采",
                "score": round(155.0 - idx * 6.0 + min(15.0, ht["sourceCount"] * 2.0), 1),
                "reasons": [
                    f"实时热点（{ht['sourceCount']} 家媒体/信号源追踪），紧贴当下流量池",
                    "视频号历史最高播均为大人物/科技突发（巴菲特 7,001 / 黄仁勋 3,806 播）",
                ],
                "tip": wx_hot_tip,
                "actionType": "create_episode",
                "actionLabel": "一键现采制作",
                "scheduledAt": "",
                "_mtime": 0.0,
            })

        wx_hot_cands.sort(key=lambda x: (x["score"], x.get("_mtime", 0.0)), reverse=True)
        wx_distill_cands.sort(key=lambda x: (x["score"], x.get("_mtime", 0.0)), reverse=True)
        for lst in (wx_hot_cands, wx_distill_cands, realtime_idea_cands):
            for item in lst:
                item.pop("_mtime", None)

        best_hot_ep = wx_hot_cands[0] if wx_hot_cands else None
        hot_ep_matches_rt = bool(best_hot_ep and any("实时热点" in r for r in best_hot_ep.get("reasons") or []))
        hot_pick = best_hot_ep if hot_ep_matches_rt else (realtime_idea_cands[0] if realtime_idea_cands else best_hot_ep)
        distill_pick = wx_distill_cands[0] if wx_distill_cands else (wx_hot_cands[0] if wx_hot_cands else None)

        wx_today_items = [x for x in today_items if x["platform"] == "wechat_channels"]
        wx_today_cnt = len(wx_today_items)
        slot1_done = (wx_target_day == "today" and wx_today_cnt >= 1)
        wx_dec = _decision_for("wechat_channels")
        wx_is_hold = (wx_target_day == "hold_zero")
        wx_scheduled_cands.sort(key=lambda x: x["score"], reverse=True)
        for item in wx_scheduled_cands:
            item.pop("_mtime", None)
        scheduled_wx_pick = wx_scheduled_cands[0] if wx_scheduled_cands else None

        all_wx_slots: list[dict[str, Any]] = []
        if scheduled_wx_pick is not None:
            _tw = str(scheduled_wx_pick.pop("_slotTime", "10:30 BJT" if wx_is_wknd else "20:00 BJT"))
            _sl = str(scheduled_wx_pick.pop("_slotLabel", "已排期 · 视频号黄金档"))
            all_wx_slots.append({
                "slotId": "wx_scheduled",
                "slotLabel": _sl,
                "timeWindow": _tw,
                "done": False,
                "doneLabel": "今日排期已发",
                "candidate": scheduled_wx_pick,
                "emptyHint": "",
            })
        all_wx_slots.extend([
            {
                "slotId": "wx_realtime_hot",
                "slotLabel": "主推 · 实时热点 / 突发冲量",
                "timeWindow": "12:00 BJT",
                "done": slot1_done,
                "doneLabel": "今日午间第 1 条已发",
                "candidate": None if slot1_done else hot_pick,
                "emptyHint": "暂无匹配实时热点的现成成片，建议去「事件与观点」抓今天热点现做 1 条",
            },
            {
                "slotId": "wx_distill_hit",
                "slotLabel": "次推 · 爆款蒸馏 / 视觉散文",
                "timeWindow": "19:30–21:00 BJT",
                "done": False,
                "candidate": distill_pick,
                "emptyHint": "暂无蒸馏视觉散文待发成片，建议复刻《灯塔》同款暗夜暖金风格",
            },
        ])
        if wx_is_hold:
            wx_slots = []
            wx_primary = None
        else:
            active_pending_slots = [s for s in all_wx_slots if not s["done"]][:max(1, wx_rem)]
            wx_slots = active_pending_slots
            wx_primary = (wx_slots[0]["candidate"] if wx_slots else None) or distill_pick
        used_titles = {c["title"] for c in (hot_pick, distill_pick) if c}
        wx_backups = [c for c in (wx_distill_cands + wx_hot_cands) if c["title"] not in used_titles][:2]
        wx_hint = (
            wx_dec["rationaleSummary"]
            if wx_is_hold
            else f"Growth OS 建议发 {wx_quota} 条（上限 {wx_dec['hardMax']} 条）：午 12:00 实时热点冲高播 / 晚 19:30–21:00 爆款蒸馏"
        )
        wx_window = "午 12:00 实时热点 / 晚 19:30–21:00 蒸馏 BJT"

        tomorrow_platforms.append({
            "platform": "wechat_channels",
            "name": wx_meta["shortName"],
            "fullName": "微信视频号",
            "color": wx_meta["color"],
            "targetDay": wx_target_day,
            "targetDateBjt": wx_target_date,
            "targetDateLabel": wx_target_label,
            "primaryBadge": wx_primary_badge,
            "dailyQuota": wx_quota,
            "recommendedCount": int(wx_dec["recommendedCount"]),
            "hardMax": int(wx_dec["hardMax"]),
            "globalDailyMax": int(wx_dec["globalDailyMax"]),
            "decisionAction": wx_dec["decisionAction"],
            "decisionStatus": wx_dec["decisionStatus"],
            "decisionDate": wx_dec["decisionDate"],
            "rationaleSummary": wx_dec["rationaleSummary"],
            "decisionSource": wx_dec["decisionSource"],
            "isWeekendTarget": wx_is_wknd,
            "recommendedWindow": wx_window,
            "strategyHint": wx_hint,
            "primary": wx_primary,
            "slots": wx_slots,
            "backups": wx_backups,
            "pendingReadyCount": ready_wx_count,
            "dismissedCount": _dismissed_count("wechat_channels"),
            "warning": "" if (wx_is_hold or ready_wx_count > 0) else "当前视频号待发队列无已渲染成片，建议提前准备素材并渲染",
            "appliedPlaybookRules": playbook_by_plat.get("wechat_channels", []),
        })

    # 2c. 公众号推荐（2026-12-17 30天数据铁律）：固定早间 08:00–09:00 BJT 精品单更（每周 3–4 篇），
    # 60% 大众实体危机 + 30% 国内大厂争议 + 10% 零代码避坑；停发纯开发工具文；1800–2600 字甜蜜区 + 14 天实体防疲劳
    if active_filter in ("all", "wechat_mp"):
        mp_target_day, mp_target_date, mp_target_label, mp_primary_badge, mp_quota, mp_rem, mp_is_wknd = _target_for_platform("wechat_mp")

        # 近 14 天公众号已发实体池（防同类人物/子议题高频重复导致阅读断崖）
        cutoff_14d_bjt = (now_bjt - timedelta(days=14)).strftime("%Y-%m-%d")
        _mp_fatigue_entities = ("黄仁勋", "马斯克", "巴菲特", "得州", "电网", "电荒", "机房", "英伟达", "openai", "deepseek")
        recent_14d_entity_counts: dict[str, int] = {}
        for it in all_items:
            if it.get("platform") != "wechat_mp":
                continue
            pub_d = _bjt_date_from_str(str(it.get("publishedAt") or it.get("publishedDate") or ""), assume_bjt=True)
            if not pub_d or pub_d < cutoff_14d_bjt:
                continue
            it_title_low = str(it.get("title") or "").lower()
            for ent in _mp_fatigue_entities:
                if ent in it_title_low:
                    recent_14d_entity_counts[ent] = recent_14d_entity_counts.get(ent, 0) + 1

        mp_today_items = [x for x in today_items if x["platform"] == "wechat_mp"]
        mp_today_done = len(mp_today_items) >= 1

        news_cands: list[dict[str, Any]] = []
        tech_cands: list[dict[str, Any]] = []
        target_scheduled_count = 0
        ready_mp_count = 0
        for art in articles:
            am = art.get("meta") or {}
            st = str(am.get("status") or "draft")
            if st in ("published", "archived"):
                continue
            if _is_dismissed("wechat_mp", art.get("slug") or "", art.get("title") or ""):
                continue
            sched_at_meta = str(am.get("scheduledAtBjt") or "").strip()
            sched_date_meta = _bjt_date_from_str(sched_at_meta, assume_bjt=True)
            sched_bjt = sched_date_meta or str(art.get("scheduleDateBjt") or "").strip()
            build = art.get("build") or {}
            has_html = bool(build.get("hasHtml"))
            has_cover = bool(build.get("hasCover"))
            is_pushed = (st == "draft_pushed")
            is_mp_scheduled = (st == "scheduled")
            if is_pushed or has_html or is_mp_scheduled:
                ready_mp_count += 1

            is_sched_target = (sched_bjt == mp_target_date)
            is_sched_today = (sched_bjt == today_bjt)
            if is_sched_target:
                target_scheduled_count += 1

            title = art.get("title") or art["slug"]
            title_low = title.lower()
            track = str(art.get("track") or "bigtech_capital")
            cat = _normalize_category(track, title)
            is_tech = (track in ("ai_tools_config", "model_review") or cat in ("工具实测", "开源工具"))

            # 读取正文字数（1800–2600 字甜蜜区，>2800 字预警）
            md_path = ROOT_DIR / "articles" / art["slug"] / "article.md"
            wc = 0
            if md_path.is_file():
                try:
                    md_raw = md_path.read_text(encoding="utf-8")
                    wc = len(re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9]+", md_raw))
                except Exception:
                    wc = 0

            sc = 0.0
            reasons: list[str] = []
            if is_mp_scheduled:
                sc += 140.0
                readiness = "scheduled"
                readiness_label = "已定时·待线上确认"
                reasons.append(f"已在公众号标记定时（{sched_at_meta or '原定时时间待核实'}，待线上同步确认实发）")
            elif is_sched_target:
                sc += 180.0
                slot = art.get("scheduleSlotBjt") or "08:30"
                day_word = "今日" if mp_target_day == "today" else "明日"
                reasons.append(f"已排期{day_word}北京时间 {mp_target_date} {slot}")
            elif mp_target_day == "tomorrow" and is_sched_today:
                sc -= 60.0
                reasons.append(f"排期为今日（{today_bjt}），请勿跨日重复推送")

            if not is_mp_scheduled:
                if is_pushed:
                    sc += 130.0
                    readiness = "scheduled" if is_sched_target else "ready"
                    readiness_label = "已推草稿箱·待群发"
                    reasons.append("已推送到微信草稿箱，后台可直接定时/群发")
                elif has_html:
                    sc += 100.0
                    readiness = "scheduled" if is_sched_target else "ready"
                    readiness_label = "HTML就绪·待推草稿"
                    reasons.append("排版 HTML 已生成" + (" + 封面齐全" if has_cover else "，缺封面"))
                else:
                    sc += 40.0
                    readiness = "needs_build"
                    readiness_label = "草稿待排版"
                    reasons.append("正文草稿待编译排版（build_html）")

            has_crisis = bool(_MP_VIRAL_CRISIS_RE.search(title)) or any(k in title_low for k in _MP_CRISIS_KEYWORDS)
            has_bigtech = any(k in title_low for k in _MP_BIGTECH_ENTITIES)
            if not is_tech:
                sc += 30.0
                if has_crisis:
                    sc += 26.0
                    reasons.append("命中 4k–8k 爆款「大众实体 + 危机升级」标题结构")
                elif has_bigtech:
                    sc += 14.0
                    reasons.append("命中大众可感知大厂/行业热点，具备推荐流拉新潜力")
            else:
                sc -= 55.0
                reasons.append("【30天铁律降权】纯工具配置文仅占 4.5% 流量，建议改发抖音 50s 视频")

            # 字数甜蜜区加减分
            if 1800 <= wc <= 2600:
                sc += 15.0
                reasons.append(f"正文 {wc} 字，命中 1800–2600 字高完读/高收益甜蜜区")
            elif wc > 2800:
                sc -= 15.0
                reasons.append(f"正文 {wc} 字偏长（>2800 字拖累完读与底部广告曝光），发前建议精简")

            # 14 天实体防疲劳检测
            fatigued = [ent for ent in _mp_fatigue_entities if ent in title_low and recent_14d_entity_counts.get(ent, 0) >= 1]
            if fatigued:
                sc -= 18.0
                reasons.append(f"【14天防疲劳】近14天已发过「{'/'.join(fatigued[:2])}」，非重大反转建议错开")

            if has_cover:
                sc += 12.0
            tier = str(art.get("tier") or "")
            if tier == "A":
                sc += 15.0
            elif tier == "B":
                sc += 8.0
            art_score = _safe_num(art.get("score"))
            if art_score and art_score > 0:
                sc += min(20.0, art_score / 5.0)

            if is_tech:
                mp_tip = "纯开发工具/配置文建议直接改发抖音 50 秒开源平替短视频，避免稀释公众号推荐权重"
            elif wc > 2800:
                mp_tip = f"当前 {wc} 字，发前先压到 1800–2600 字（保留首屏150字冲击+中段表格+文末扣1/扣2），早间 08:00–09:00 BJT 推送"
            else:
                mp_tip = "固定早间 08:00–09:00 BJT 推送；首屏 150 字抛数字与切身后果，中段配对比表，文末放强立场扣1/扣2投票"
            cand = {
                "kind": "article",
                "slug": art["slug"],
                "title": title,
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "coverUrl": build.get("coverUrl"),
                "readiness": readiness,
                "readinessLabel": readiness_label,
                "score": round(sc, 1),
                "reasons": reasons[:3],
                "tip": mp_tip,
                "actionType": "open_article_publish" if (is_pushed or has_html or is_mp_scheduled) else "open_article_edit",
                "actionLabel": "查看定时" if is_mp_scheduled else ("去推送/群发" if (is_pushed or has_html) else "去编辑排版"),
                "scheduledAt": sched_at_meta or (f"{sched_bjt} {art.get('scheduleSlotBjt') or ''}".strip() if sched_bjt else ""),
            }
            if is_tech:
                tech_cands.append(cand)
            else:
                news_cands.append(cand)

        news_cands.sort(key=lambda x: x["score"], reverse=True)
        tech_cands.sort(key=lambda x: x["score"], reverse=True)

        mp_dec = _decision_for("wechat_mp")
        mp_is_hold = (mp_target_day == "hold_zero")
        slot_done = (mp_target_day == "today" and mp_today_done)
        morning_pick = None if (mp_is_hold or slot_done) else (news_cands[0] if news_cands else None)
        mp_slots: list[dict[str, Any]] = [] if mp_is_hold else [
            {
                "slotId": "morning_news",
                "slotLabel": "早间精品 · 大众危机/大厂争议",
                "timeWindow": "08:00–09:00 BJT",
                "done": slot_done,
                "doneLabel": "今日公众号早间推送已完成",
                "candidate": morning_pick,
                "emptyHint": "暂无待发大众实体危机/国内大厂争议草稿（宁缺毋滥，勿用纯工具文顶槽）",
            }
        ]
        mp_primary = morning_pick
        used_slugs = {morning_pick["slug"]} if morning_pick else set()
        mp_backups = [c for c in news_cands if c["slug"] not in used_slugs][:2]
        mix_hint = (
            mp_dec["rationaleSummary"]
            if mp_is_hold
            else f"Growth OS 建议发 {mp_quota} 篇（上限 {mp_dec['hardMax']} 篇）：08:00–09:00 BJT，1800–2600 字大众危机/大厂争议"
        )
        mp_window = "08:00–09:00 BJT"

        mp_warning = ""
        if not mp_is_hold and target_scheduled_count > max(mp_quota, int(mp_dec["hardMax"])):
            day_word = "今日" if mp_target_day == "today" else "明日"
            mp_warning = f"{day_word}（{mp_target_date}）排期超额：同日排期 {target_scheduled_count} 篇，超出日上限 {mp_dec['hardMax']} 篇，请错开排期"
        elif not mp_is_hold and ready_mp_count == 0:
            mp_warning = "当前无已排版或已推草稿箱的待发文章，建议先打磨 1 篇 1800–2600 字大众科技危机文"

        tomorrow_platforms.append({
            "platform": "wechat_mp",
            "name": mp_meta["shortName"],
            "fullName": "微信公众号（我用AI做事）",
            "color": mp_meta["color"],
            "targetDay": mp_target_day,
            "targetDateBjt": mp_target_date,
            "targetDateLabel": mp_target_label,
            "primaryBadge": mp_primary_badge,
            "dailyQuota": mp_quota,
            "recommendedCount": int(mp_dec["recommendedCount"]),
            "hardMax": int(mp_dec["hardMax"]),
            "globalDailyMax": int(mp_dec["globalDailyMax"]),
            "decisionAction": mp_dec["decisionAction"],
            "decisionStatus": mp_dec["decisionStatus"],
            "decisionDate": mp_dec["decisionDate"],
            "rationaleSummary": mp_dec["rationaleSummary"],
            "decisionSource": mp_dec["decisionSource"],
            "isWeekendTarget": mp_is_wknd,
            "recommendedWindow": mp_window,
            "strategyHint": mix_hint,
            "primary": mp_primary,
            "slots": mp_slots,
            "backups": mp_backups,
            "pendingReadyCount": ready_mp_count,
            "dismissedCount": _dismissed_count("wechat_mp"),
            "warning": mp_warning,
            "appliedPlaybookRules": playbook_by_plat.get("wechat_mp", []),
        })

    # 2d. 头条号推荐（独立目录 toutiao_articles/，与公众号严格隔离，稳更每日 1 篇原创首发）
    if active_filter in ("all", "toutiao"):
        tt_target_day, tt_target_date, tt_target_label, tt_primary_badge, tt_quota, _tt_rem, tt_is_wknd = _target_for_platform("toutiao")
        tt_cands: list[dict[str, Any]] = []
        ready_tt_count = 0
        for art in tt_articles:
            tm = art.get("meta") or {}
            st = str(tm.get("status") or "draft")
            if st in ("published", "archived"):
                continue
            if _is_dismissed("toutiao", art.get("slug") or "", art.get("title") or ""):
                continue
            is_scheduled = (st == "scheduled")
            has_bundle = bool(art.get("hasBundle"))
            if has_bundle or is_scheduled:
                ready_tt_count += 1
            title = art.get("title") or art["slug"]
            track = str(art.get("track") or "bigtech_capital")
            cat = _normalize_category(track, title)
            sched_at_meta = str(tm.get("scheduledAtBjt") or "").strip()
            sched_date_meta = _bjt_date_from_str(sched_at_meta, assume_bjt=True)
            sched_bjt = sched_date_meta or str(art.get("scheduleDateBjt") or "").strip()
            sc = 110.0 if (has_bundle or is_scheduled) else 65.0
            reasons: list[str] = []
            if is_scheduled:
                if sched_date_meta == tt_target_date:
                    sc += 120.0
                    reasons.append(f"已在头条定时发布（{sched_at_meta}）")
                elif sched_at_meta:
                    reasons.append(f"已在头条定时（{sched_at_meta}，待线上同步确认实发）")
                else:
                    reasons.append("已标记头条定时（原定时时间待核实，待线上同步确认实发）")
            elif sched_bjt == tt_target_date:
                sc += 60.0
                reasons.append(f"已排期北京时间 {tt_target_date}")
            if has_bundle:
                reasons.append("独立头条发布包已导出（含 16:9 封面与 .docx）")
            elif not is_scheduled:
                reasons.append("独立草稿已建档，去头条工作台一键质检导出即可发")
            if tm.get("claimExclusive"):
                sc += 12.0
                reasons.append("已标记头条首发（与公众号文章物理隔离）")
            if str(art.get("tier") or "") == "A":
                sc += 10.0
            tt_cands.append({
                "kind": "toutiao",
                "slug": art["slug"],
                "title": title,
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "coverUrl": art.get("coverUrl"),
                "readiness": "scheduled" if is_scheduled else ("ready" if has_bundle else "needs_build"),
                "readinessLabel": ("已定时·待线上确认" if is_scheduled else ("发布包就绪·可直接发" if has_bundle else "草稿待导出")),
                "score": round(sc, 1),
                "reasons": reasons[:3],
                "tip": "勾选原创 + 头条首发 + AI辅助创作；发布后顺手发 1 条微头条导流，零标题党零外链",
                "actionType": "open_toutiao",
                "actionLabel": "去头条工作台",
                "scheduledAt": sched_at_meta or sched_bjt,
            })
        tt_cands.sort(key=lambda x: x["score"], reverse=True)
        tt_dec = _decision_for("toutiao")
        tt_is_hold = (tt_target_day == "hold_zero")
        tomorrow_platforms.append({
            "platform": "toutiao",
            "name": tt_meta_plat["shortName"],
            "fullName": "头条号（Leohang）",
            "color": tt_meta_plat["color"],
            "targetDay": tt_target_day,
            "targetDateBjt": tt_target_date,
            "targetDateLabel": tt_target_label,
            "primaryBadge": tt_primary_badge,
            "dailyQuota": tt_quota,
            "recommendedCount": int(tt_dec["recommendedCount"]),
            "hardMax": int(tt_dec["hardMax"]),
            "globalDailyMax": int(tt_dec["globalDailyMax"]),
            "decisionAction": tt_dec["decisionAction"],
            "decisionStatus": tt_dec["decisionStatus"],
            "decisionDate": tt_dec["decisionDate"],
            "rationaleSummary": tt_dec["rationaleSummary"],
            "decisionSource": tt_dec["decisionSource"],
            "isWeekendTarget": tt_is_wknd,
            "recommendedWindow": "08:00–10:00 或 18:00–20:00 BJT",
            "strategyHint": tt_dec["rationaleSummary"] if tt_is_hold else f"Growth OS 建议发 {tt_quota} 篇（上限 {tt_dec['hardMax']} 篇）：独立原创首发（toutiao_articles/）",
            "primary": None if tt_is_hold else (tt_cands[0] if tt_cands else None),
            "backups": tt_cands[:2] if tt_is_hold else tt_cands[1:3],
            "pendingReadyCount": ready_tt_count,
            "dismissedCount": _dismissed_count("toutiao"),
            "warning": "" if (tt_is_hold or tt_cands) else "当前 toutiao_articles/ 无待发独立文章，可前往「🗞️ 头条号」新建 1 篇",
            "appliedPlaybookRules": playbook_by_plat.get("toutiao", []),
        })

    # 3. 统一后端计算各平台发布状态 + 首页增长驾驶舱 Hero（严格区分发布完成 vs 生产任务）
    plan_by_plat = {tp["platform"]: tp for tp in tomorrow_platforms}
    platform_summary: list[dict[str, Any]] = []
    total_rec_scoped = 0
    raw_rec_scoped = 0
    global_capped_scoped = 0
    total_pub_scoped = 0
    total_draft_sched_scoped = 0
    total_remaining_scoped = 0
    pub_within_target_scoped = 0
    over_published_scoped = 0
    prod_completed_scoped = 0
    prod_pending_scoped = 0
    recommend_plat_cnt = 0
    hold_plat_cnt = 0
    over_cap_plat_cnt = 0

    for p in platforms:
        pid = p["id"]
        if active_filter != "all" and pid != active_filter:
            continue
        dec = _decision_for(pid)
        pub_cnt, draft_cnt, sched_cnt = today_counts_by_plat.get(pid, (0, 0, 0))
        tp = plan_by_plat.get(pid) or {}
        ready_cnt = int(tp.get("pendingReadyCount") or 0)
        window_text = str(tp.get("recommendedWindow") or "")
        ps = _compute_platform_publish_status(
            pid=pid,
            name=p["shortName"],
            color=p["color"],
            dec=dec,
            pub_cnt=pub_cnt,
            draft_cnt=draft_cnt,
            sched_cnt=sched_cnt,
            ready_cnt=ready_cnt,
            window_text=window_text,
        )
        platform_summary.append(ps)

        rec_cnt = ps["recommendedCount"]
        total_rec_scoped += rec_cnt
        raw_rec_scoped += ps["rawRecommendedCount"]
        global_capped_scoped += ps["globalCappedDelta"]
        total_pub_scoped += pub_cnt
        total_draft_sched_scoped += (draft_cnt + sched_cnt)
        total_remaining_scoped += ps["remainingCount"]
        pub_within_target_scoped += min(pub_cnt, rec_cnt)
        over_published_scoped += max(0, pub_cnt - rec_cnt)

        if ps["status"] == "over_cap":
            over_cap_plat_cnt += 1
        if rec_cnt > 0:
            recommend_plat_cnt += 1
        else:
            hold_plat_cnt += 1

        # 生产任务进度：仅基于今日可执行槽位真实就绪态统计（已发/草稿/定时/成片就绪 vs 待渲染/待排版/选题）
        if rec_cnt > 0:
            already_produced = min(rec_cnt, pub_cnt + draft_cnt + sched_cnt)
            need_more = max(0, rec_cnt - already_produced)
            ready_from_plan = 0
            if need_more > 0:
                tp_slots = tp.get("slots") or []
                if tp_slots:
                    pending_cands = [s.get("candidate") for s in tp_slots if not s.get("done") and s.get("candidate")][:need_more]
                elif tp.get("primary"):
                    pending_cands = [tp.get("primary")][:need_more]
                else:
                    pending_cands = []
                for cand in pending_cands:
                    if str((cand or {}).get("readiness") or "") in ("ready", "scheduled"):
                        ready_from_plan += 1
            prod_completed_scoped += already_produced + ready_from_plan
            prod_pending_scoped += max(0, need_more - ready_from_plan)

    achieved_slots = pub_within_target_scoped
    planned_slots = total_rec_scoped
    total_published = total_pub_scoped
    over_published = over_published_scoped
    pub_pct = round((achieved_slots / planned_slots) * 100) if planned_slots > 0 else 0
    pub_label = f"达标槽位 {achieved_slots}/{planned_slots} · 今日总实发 {total_published} 条"
    if over_published > 0:
        pub_label += f"（其中超额发布 {over_published} 条）"
    if total_draft_sched_scoped > 0:
        pub_label += f" · 草稿/定时待发 {total_draft_sched_scoped}"

    prod_total_scoped = prod_completed_scoped + prod_pending_scoped
    prod_pct = round((prod_completed_scoped / prod_total_scoped) * 100) if prod_total_scoped > 0 else 0
    prod_label = f"已就绪 {prod_completed_scoped}/{prod_total_scoped}" if prod_total_scoped > 0 else "今日无生产任务"

    # 待办发布计数 = 今日草稿/定时待确认 + 今日待发布槽位
    pending_action_cnt = total_draft_sched_scoped
    for tp in tomorrow_platforms:
        if tp.get("targetDay") != "today":
            continue
        tp_slots = tp.get("slots") or []
        if tp_slots:
            pending_action_cnt += sum(1 for s in tp_slots if not s.get("done") and s.get("candidate"))
        elif tp.get("primary"):
            pending_action_cnt += 1

    summary_parts: list[str] = []
    if over_cap_plat_cnt > 0:
        over_names = "、".join(ps["name"] for ps in platform_summary if ps["status"] == "over_cap")
        summary_parts.append(f"⚠️ {over_names}已超平台日上限，请停止继续补发")
    if total_rec_scoped == 0:
        summary_parts.append("今日 Growth OS 综合评估建议零发观望，无达标机会或受配额约束，不强行凑更")
    else:
        rec_names = "、".join(f"{ps['name']} {ps['recommendedCount']}{ps['unit']}" for ps in platform_summary if ps["recommendedCount"] > 0)
        summary_parts.append(f"今日建议发布 {total_rec_scoped} 条（{rec_names}）")
    if global_capped_scoped > 0:
        capped_names = "、".join(ps["name"] for ps in platform_summary if ps["globalCapped"])
        summary_parts.append(f"受全局上限 {global_daily_max} 条约束，已按机会优先级缩减 {global_capped_scoped} 条（{capped_names}）")
    if hold_plat_cnt > 0 and total_rec_scoped > 0:
        hold_names = "、".join(ps["name"] for ps in platform_summary if ps["recommendedCount"] == 0 and not ps["globalCapped"])
        if hold_names:
            summary_parts.append(f"{hold_names}今日暂缓发布")
    if total_draft_sched_scoped > 0:
        summary_parts.append(f"另有 {total_draft_sched_scoped} 条草稿/定时内容待人工确认发布（不计入实发进度）")
    opp_status = str(opp_summary.get("dataStatus") or "ok")
    opp_err = str(opp_summary.get("errorMessage") or "")
    if opp_status != "ok":
        summary_parts.append(f"⚠️ 增长机会数据源异常（{opp_status}）：{opp_err or '读取失败，并非确认无机会'}")
    elif opp_summary["qualifiedCount"] > 0 and opp_summary["topTitles"]:
        summary_parts.append(f"当前储备 {opp_summary['qualifiedCount']} 个达标机会，优先关注「{opp_summary['topTitles'][0][:30]}」")
    elif opp_summary["qualifiedCount"] == 0:
        summary_parts.append("当前暂无达标新增机会（0 条），可按存量队列稳步执行")
    if ready_to_eval_exps:
        summary_parts.append(
            f"🧪 已有 {len(ready_to_eval_exps)} 项受控实验样本达标待正式评估（如「{ready_to_eval_exps[0]['name'][:20]}」）"
        )

    decision_hero = {
        "totalRecommendedCount": total_rec_scoped,
        "rawRecommendedCount": raw_rec_scoped,
        "globalDailyMax": global_daily_max,
        "globalCappedCount": global_capped_scoped,
        "pendingActionCount": pending_action_cnt,
        "qualifiedOpportunitiesCount": opp_summary["qualifiedCount"],
        "topOpportunityTitles": opp_summary["topTitles"],
        "opportunitiesDataStatus": opp_status,
        "opportunitiesDataError": opp_err,
        "publishProgress": {
            "achievedSlots": achieved_slots,
            "plannedSlots": planned_slots,
            "totalPublished": total_published,
            "overPublished": over_published,
            "published": total_published,
            "recommended": planned_slots,
            "draftScheduled": total_draft_sched_scoped,
            "remaining": total_remaining_scoped,
            "pct": pub_pct,
            "label": pub_label,
        },
        "productionProgress": {
            "completed": prod_completed_scoped,
            "pending": prod_pending_scoped,
            "total": prod_total_scoped,
            "pct": prod_pct,
            "label": prod_label,
        },
        "recommendPlatformCount": recommend_plat_cnt,
        "holdPlatformCount": hold_plat_cnt,
        "overCapPlatformCount": over_cap_plat_cnt,
        "appliedPlaybookCount": sum(len(tp.get("appliedPlaybookRules") or []) for tp in tomorrow_platforms),
        "readyToEvaluateCount": len(ready_to_eval_exps),
        "readyToEvaluateExperiments": ready_to_eval_exps,
        "systemSummary": "；".join(summary_parts) + "。",
    }

    if total_rec_scoped == 0:
        cadence_tag = f"Growth OS 动态决策 · 今日零发观望（0/{global_daily_max}）"
    elif global_capped_scoped > 0:
        cadence_tag = f"Growth OS 动态决策 · 今日可执行 {total_rec_scoped} 条（受全局上限 {global_daily_max} 约束，原建议 {raw_rec_scoped} 条）"
    else:
        cadence_tag = f"Growth OS 动态决策 · 今日建议 {total_rec_scoped} 条（全局上限 {global_daily_max}）"

    today_published = {
        "dateBjt": today_bjt,
        "dateLabel": f"{today_bjt}（北京时间 · 周{_WEEKDAYS_CN[now_bjt.weekday()]} · {cadence_tag}）",
        "totalCount": len(scoped_today_items),
        "platformSummary": platform_summary,
        "items": scoped_today_items,
        "decisionHero": decision_hero,
    }

    has_today_rec = any(p.get("targetDay") == "today" for p in tomorrow_platforms)
    has_tomorrow_rec = any(p.get("targetDay") == "tomorrow" for p in tomorrow_platforms)
    has_hold_zero = any(p.get("targetDay") == "hold_zero" for p in tomorrow_platforms)
    if has_today_rec and has_tomorrow_rec:
        plan_title = "🚀 下一步发什么（今日建议优先 / 已满切明日）"
        plan_date_label = f"今日 {today_bjt}（周{_WEEKDAYS_CN[now_bjt.weekday()]}）· 明日 {tomorrow_bjt}（周{_WEEKDAYS_CN[tomorrow_bjt_dt.weekday()]}）"
    elif has_today_rec:
        plan_title = "🚀 今天发什么（Growth OS 动态决策）"
        plan_date_label = f"{today_bjt}（北京时间 · 周{_WEEKDAYS_CN[now_bjt.weekday()]}）"
    elif has_hold_zero and not has_tomorrow_rec:
        plan_title = "⏸️ 今日零发观望（Growth OS 动态决策）"
        plan_date_label = f"{today_bjt}（北京时间 · 周{_WEEKDAYS_CN[now_bjt.weekday()]}）"
    else:
        plan_title = "🚀 明日预排候选（Growth OS 动态决策）"
        plan_date_label = f"{tomorrow_bjt}（北京时间 · 周{_WEEKDAYS_CN[tomorrow_bjt_dt.weekday()]}）"

    s15 = build_s15_tomorrow_intelligence(
        today_bjt=today_bjt,
        tomorrow_bjt=tomorrow_bjt,
        episodes=episodes,
        articles=articles,
        toutiao_articles=tt_articles,
        existing_platform_plans=tomorrow_platforms,
        growth_db_path=growth_db_path,
    )
    ready_by_plat = (s15.get("inventoryAuditSummary") or {}).get("readyByPlatform") or {}
    for tp in tomorrow_platforms:
        pid = tp.get("platform")
        if pid in ready_by_plat:
            tp["pendingReadyCount"] = max(int(tp.get("pendingReadyCount") or 0), int(ready_by_plat[pid] or 0))

    tomorrow_plan = {
        "sectionTitle": plan_title,
        "dateBjt": today_bjt if has_today_rec and not has_tomorrow_rec else tomorrow_bjt,
        "dateLabel": plan_date_label,
        "platforms": tomorrow_platforms,
        "todayDateBjt": s15["todayDateBjt"],
        "tomorrowDateBjt": s15["tomorrowDateBjt"],
        "todayDecisions": s15["todayDecisions"],
        "tomorrowDecisions": s15["tomorrowDecisions"],
        "todayDecisionMissingCount": s15["todayDecisionMissingCount"],
        "tomorrowDecisionMissingCount": s15["tomorrowDecisionMissingCount"],
        "tomorrowDecisionStatusLabel": s15["tomorrowDecisionStatusLabel"],
        "layers": s15["layers"],
        "hotCacheHealth": s15["hotCacheHealth"],
        "inventoryAuditSummary": s15["inventoryAuditSummary"],
    }
    return today_published, tomorrow_plan


def dismiss_recommendation(platform: str, kind: str = "", slug: str = "", title: str = "") -> dict[str, Any]:
    plat = (platform or "").strip()
    s_norm = (slug or "").strip()
    t_norm = (title or "").strip()
    if not plat or (not s_norm and not t_norm):
        raise ValueError("缺少 platform 或 slug/title")

    def _mut(ws_meta: dict[str, Any]) -> int:
        arr = ws_meta.setdefault("dismissedRecommendations", [])
        if not isinstance(arr, list):
            arr = []
            ws_meta["dismissedRecommendations"] = arr
        for item in arr:
            if not isinstance(item, dict):
                continue
            if str(item.get("platform") or "") != plat:
                continue
            if s_norm and str(item.get("slug") or "") == s_norm:
                return len(arr)
            if not s_norm and t_norm and str(item.get("title") or "") == t_norm:
                return len(arr)
        arr.append({
            "platform": plat,
            "kind": (kind or "").strip(),
            "slug": s_norm,
            "title": t_norm,
            "dismissedAt": datetime.now(BJT_TZ).strftime("%Y-%m-%d %H:%M BJT"),
        })
        return len(arr)

    _, total = update_workspace_meta(_mut)
    return {"ok": True, "dismissedTotal": total}


def restore_dismissed_recommendations(platform: str | None = None) -> dict[str, Any]:
    plat = (platform or "").strip()

    def _mut(ws_meta: dict[str, Any]) -> int:
        arr = ws_meta.get("dismissedRecommendations")
        if not isinstance(arr, list):
            ws_meta["dismissedRecommendations"] = []
            return 0
        if not plat:
            removed = len(arr)
            ws_meta["dismissedRecommendations"] = []
            return removed
        kept = [d for d in arr if not (isinstance(d, dict) and str(d.get("platform") or "").strip() == plat)]
        removed = len(arr) - len(kept)
        ws_meta["dismissedRecommendations"] = kept
        return removed

    _, removed = update_workspace_meta(_mut)
    return {"ok": True, "restoredCount": removed}

