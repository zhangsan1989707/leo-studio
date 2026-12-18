"""多平台数据看板聚合包（已从 3,320 行单体拆分为 store / sync / brief / __init__）。"""

from __future__ import annotations

from .store import *  # noqa: F401,F403
from .store import (
    _DASH_LOCK,
    _load_manual_account_unlocked,
    _load_manual_store_unlocked,
    _median_or_none,
    _merged_account,
    _normalize_category,
    _now_str,
    _parse_ideas,
)
from .sync import *  # noqa: F401,F403
from .sync import (
    _collect_unified_items,
    _enrich_and_diagnose,
    _summarize_platform_totals,
)
from .brief import *  # noqa: F401,F403
from .brief import (
    _DY_PROVEN_KEYWORDS,
    _MP_BIGTECH_ENTITIES,
    _MP_CRISIS_KEYWORDS,
    _MP_VIRAL_CRISIS_RE,
    _WX_BREAK_KEYWORDS,
    _WX_SCENE_KEYWORDS,
    _build_daily_publishing_brief,
    _build_platform_insights,
    _compute_platform_growth_stats,
    _load_realtime_hot_topics,
)


# ---------------------------------------------------------------------------
# Growth Intelligence Aggregator (Leo Studio 2.0 Phase 4)
# ---------------------------------------------------------------------------

def _interpret_spearman_calibration(
    platform: str,
    name: str,
    cal: dict[str, Any],
    default_min_n: int = 5,
) -> dict[str, Any]:
    """将 Spearman ρ 相关性与样本量转译为可执行的中文语义诊断，避免只展示裸数字。"""
    rho_raw = cal.get("spearmanRho")
    rho = round(float(rho_raw), 4) if isinstance(rho_raw, (int, float)) else None
    n = int(cal.get("sampleSize") or 0)
    min_n = int(cal.get("minSampleSize") or default_min_n)

    if rho is None or n == 0:
        return {
            "platform": platform,
            "name": name,
            "spearmanRho": None,
            "sampleSize": n,
            "minSampleSize": min_n,
            "strengthLabel": "待标定",
            "confidenceLabel": f"暂无有效样本（需 n≥{min_n}）",
            "tone": "hold",
            "interpretation": f"{name}尚无可用于标定的发前评分样本，需先积累至少 {min_n} 条已发布样本。",
        }

    if rho >= 0.50:
        strength = "强正相关"
        tone = "done"
    elif rho >= 0.30:
        strength = "中等正相关"
        tone = "done"
    elif rho >= 0.10:
        strength = "弱正相关"
        tone = "warn"
    elif rho > -0.10:
        strength = "几乎无相关"
        tone = "warn"
    else:
        strength = "负相关 / 排序偏弱"
        tone = "danger"

    if n < min_n:
        conf = f"样本不足（n={n}，需 n≥{min_n}）"
        tone = "hold"
        interp = (
            f"{name}当前 ρ={rho:.4f}（{strength}），但有效样本仅 {n} 条（低于门槛 {min_n} 条），"
            "统计置信度不足，暂不据此判定预测模型有效或无效。"
        )
    elif n < 20:
        conf = f"小样本参考（n={n}，需结合置信区间）"
        if rho >= 0.30:
            interp = (
                f"{name} ρ={rho:.4f}（{strength}，n={n}），发前排序与实际表现呈正向一致，"
                "但仍属小样本区间，建议继续积累样本并结合置信区间观察。"
            )
        else:
            interp = (
                f"{name} ρ={rho:.4f}（{strength}，n={n}），当前发前评分排序与实际表现关联较弱，"
                "请勿仅凭评分做发布取舍，待样本扩大后再复核权重。"
            )
    else:
        conf = f"样本较充分（n={n}）"
        if rho >= 0.30:
            interp = f"{name} ρ={rho:.4f}（{strength}，n={n}），预测排序与真实结果具备较稳健的正向参考价值。"
        else:
            interp = f"{name} ρ={rho:.4f}（{strength}，n={n}），预测排序与真实表现关联偏弱，需排查特征权重或平台分发变化。"

    return {
        "platform": platform,
        "name": name,
        "spearmanRho": rho,
        "sampleSize": n,
        "minSampleSize": min_n,
        "strengthLabel": strength,
        "confidenceLabel": conf,
        "tone": tone,
        "interpretation": interp,
    }


def _build_growth_intelligence(
    all_items: list[dict[str, Any]],
    latest_snap_date: str,
    categories: list[dict[str, Any]] | None = None,
    growth_stats: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """汇总 Growth Intelligence 三层结构：经营指标 / 增长诊断 / 策略调整 + 折叠系统诊断。"""
    baseline_14d = 33136
    target_12w = 331360
    try:
        ref_dt = datetime.strptime(latest_snap_date[:10], "%Y-%m-%d") if latest_snap_date else datetime.now()
    except ValueError:
        ref_dt = datetime.now()

    def _win(items: list[dict[str, Any]], days: int) -> dict[str, Any]:
        cutoff = ref_dt - timedelta(days=days)
        scoped = []
        for x in items:
            raw_d = str(x.get("publishedDate") or x.get("publishedAt") or "")[:10]
            try:
                dt = datetime.strptime(raw_d, "%Y-%m-%d")
            except ValueError:
                continue
            if dt >= cutoff:
                scoped.append(x)
        views_vals = [float(x["views"]) for x in scoped if x.get("views") is not None]
        fol_vals = [int(x["followersGain"]) for x in scoped if x.get("followersGain") is not None]
        inter_vals = [int(x["interactions"]) for x in scoped if x.get("interactions") is not None]
        med = _median_or_none(views_vals)
        total = int(round(sum(views_vals))) if views_vals else 0
        hit_th = round(med * 5.0, 1) if (med is not None and med > 0) else None
        hits = sum(1 for v in views_vals if hit_th is not None and v >= hit_th)
        n = len(scoped)
        return {
            "count": n,
            "sampleStatus": "ok" if n >= 5 else "样本不足",
            "totalViews": total,
            "followersGain": sum(fol_vals) if fol_vals else None,
            "interactions": sum(inter_vals),
            "medianViews": med,
            "hitThreshold": hit_th,
            "hitCount": hits,
            "hitRatePct": round(hits / n * 100.0, 1) if n > 0 else None,
        }

    plat_order = [
        ("douyin", "抖音", "#5ac8fa"),
        ("wechat_channels", "微信视频号", "#34c759"),
        ("wechat_mp", "微信公众号", "#ff9f0a"),
        ("toutiao", "今日头条", "#ff3b30"),
    ]
    plat_name_map = {pid: pname for pid, pname, _ in plat_order}
    plat_rows: list[dict[str, Any]] = []
    ns_views = 0
    ns_posts = 0
    ns_hits = 0
    ns_followers_sum = 0
    ns_has_followers = False
    ns_interactions = 0
    for pid, pname, pcolor in plat_order:
        p_items = [x for x in all_items if x.get("platform") == pid]
        w14 = _win(p_items, 14)
        w28 = _win(p_items, 28)
        ns_views += w14["totalViews"]
        ns_posts += w14["count"]
        ns_hits += w14["hitCount"]
        ns_interactions += w14["interactions"]
        if w14["followersGain"] is not None:
            ns_followers_sum += w14["followersGain"]
            ns_has_followers = True

        m14 = w14["medianViews"]
        m28 = w28["medianViews"]
        trend_pct: float | None = None
        if w14["count"] < 3 or m14 is None or m28 is None or m28 <= 0:
            trend_label = "待补数据" if (w14["totalViews"] == 0 and w14["count"] > 0) else "样本不足"
            trend_tone = "hold"
        else:
            trend_pct = round(((m14 - m28) / m28) * 100.0, 1)
            if trend_pct >= 8.0:
                trend_label = f"上升 +{trend_pct}%"
                trend_tone = "done"
            elif trend_pct <= -8.0:
                trend_label = f"下滑 {trend_pct}%"
                trend_tone = "danger"
            else:
                trend_label = f"持平 ({'+' if trend_pct > 0 else ''}{trend_pct}%)"
                trend_tone = "hold"

        plat_rows.append({
            "platform": pid,
            "name": pname,
            "color": pcolor,
            "count14d": w14["count"],
            "sampleStatus": w14["sampleStatus"],
            "totalViews14d": w14["totalViews"],
            "followersGain14d": w14["followersGain"],
            "interactions14d": w14["interactions"],
            "medianViews14d": m14,
            "medianViews28d": m28,
            "medianTrendPct": trend_pct,
            "trendLabel": trend_label,
            "trendTone": trend_tone,
            "hitThreshold14d": w14["hitThreshold"],
            "hitCount14d": w14["hitCount"],
            "hitRatePct14d": w14["hitRatePct"],
        })

    format_lock: dict[str, Any] = {}
    fl_path = ROOT_DIR / "config" / "growth" / "format_lock.json"
    if fl_path.is_file():
        try:
            fl = json.loads(fl_path.read_text(encoding="utf-8"))
            raw_route = fl.get("positioning_route") or fl.get("brandRoute") or fl.get("route") or ""
            route_label = (
                "方案A（个人主理人极客路线）"
                if raw_route == "A_leohang_personal_geek"
                else (raw_route or "方案A（个人主理人极客路线）")
            )
            format_lock = {
                "lockedFrom": fl.get("effectiveFrom") or fl.get("effective_from") or fl.get("locked_from") or "",
                "lockedUntil": fl.get("freezeUntil") or fl.get("effective_until") or fl.get("locked_until") or "",
                "route": route_label,
            }
        except Exception:
            pass

    cal_gate: dict[str, Any] = {}
    ww_path = ROOT_DIR / "config" / "winning_weights.json"
    if ww_path.is_file():
        try:
            ww = json.loads(ww_path.read_text(encoding="utf-8"))
            cg = ww.get("calibration_gate") or {}
            cal_gate = {
                "frozenUntilCalibrated": bool(cg.get("frozen_until_calibrated", True)),
                "minSampleSize": int(cg.get("min_sample_size", 5)),
                "winRatioVsControl": float(cg.get("win_ratio_vs_control", 1.3)),
            }
        except Exception:
            pass

    latest_audit: dict[str, Any] = {}
    diag_path = ROOT_DIR / "out" / "analytics" / "daily_diagnosis.json"
    if diag_path.is_file():
        try:
            dj = json.loads(diag_path.read_text(encoding="utf-8"))
            latest_audit = {
                "snapshotDate": dj.get("snapshotDate") or "",
                "scorerCalibration": dj.get("scorerCalibration") or {},
                "experiments": dj.get("experiments") or [],
            }
        except Exception:
            pass

    # Layer 2: 增长诊断（平台走势 + 赛道强弱 + Spearman 语义解读）
    growing_plats = [r for r in plat_rows if r["medianTrendPct"] is not None and r["medianTrendPct"] >= 8.0]
    declining_plats = [r for r in plat_rows if r["medianTrendPct"] is not None and r["medianTrendPct"] <= -8.0]
    missing_data_plats = [r for r in plat_rows if r["trendLabel"] == "待补数据"]

    platform_momentum: list[dict[str, Any]] = []
    for r in growing_plats:
        platform_momentum.append({
            "platform": r["platform"],
            "name": r["name"],
            "tone": "done",
            "summary": f"{r['name']} 14 天中位播/读 {int(r['medianViews14d'] or 0):,}，较 28 天中位（{int(r['medianViews28d'] or 0):,}）上升 +{r['medianTrendPct']}%。",
        })
    for r in declining_plats:
        platform_momentum.append({
            "platform": r["platform"],
            "name": r["name"],
            "tone": "danger",
            "summary": f"{r['name']} 14 天中位播/读 {int(r['medianViews14d'] or 0):,}，较 28 天中位（{int(r['medianViews28d'] or 0):,}）回落 {r['medianTrendPct']}%，需检查近期选题与前 2 秒留存。",
        })
    for r in missing_data_plats:
        platform_momentum.append({
            "platform": r["platform"],
            "name": r["name"],
            "tone": "warn",
            "summary": f"{r['name']} 近 14 天已记录 {r['count14d']} 篇但播放/阅读均为 0，需先补录或同步创作者后台数据后再做增长归因。",
        })
    if not platform_momentum:
        platform_momentum.append({
            "platform": "all",
            "name": "全平台",
            "tone": "hold",
            "summary": "各平台 14 天与 28 天中位播/读整体平稳，暂无显著单边拉升或断崖回落。",
        })

    cats = [c for c in (categories or []) if c.get("name") and c.get("name") != "其他"]
    track_performance: list[dict[str, Any]] = []
    if cats:
        best_cat = cats[0]
        best_metric = (
            f"每千播涨粉 {best_cat['followersPer1kViews']}（共 {best_cat['count']} 条）"
            if best_cat.get("followersPer1kViews") is not None
            else f"平均互动分 {best_cat.get('avgWeightedScore', 0)}（共 {best_cat['count']} 条）"
        )
        track_performance.append({
            "track": best_cat["name"],
            "tone": "done",
            "label": "优势赛道",
            "summary": f"「{best_cat['name']}」效率领先：{best_metric}，是当前最稳的涨粉/互动来源。",
        })
        weak_cats = [
            c for c in cats[1:]
            if (c.get("followersPer1kViews") is not None and float(c["followersPer1kViews"]) <= 0.1)
            or float(c.get("avgWeightedScore") or 0) < 25.0
        ]
        for wc in weak_cats[:2]:
            w_metric = (
                f"每千播涨粉仅 {wc['followersPer1kViews']}"
                if wc.get("followersPer1kViews") is not None
                else f"平均互动分仅 {wc.get('avgWeightedScore', 0)}"
            )
            track_performance.append({
                "track": wc["name"],
                "tone": "warn",
                "label": "偏弱赛道",
                "summary": f"「{wc['name']}」（{wc['count']} 条）{w_metric}，投入产出比偏低。",
            })

    sc_raw = latest_audit.get("scorerCalibration") or {}
    default_min_n = int(cal_gate.get("minSampleSize") or 5)
    calibration_insights: list[dict[str, Any]] = []
    for pid in ("douyin", "wechat_channels", "wechat_mp", "toutiao"):
        if pid in sc_raw and isinstance(sc_raw[pid], dict):
            calibration_insights.append(
                _interpret_spearman_calibration(pid, plat_name_map.get(pid, pid), sc_raw[pid], default_min_n)
            )
    if not calibration_insights:
        calibration_insights.append(
            _interpret_spearman_calibration("all", "全平台", {}, default_min_n)
        )

    # Layer 3: 策略调整（增加什么 / 减少什么 / 测试什么）
    gs = growth_stats or {}
    increase_actions: list[str] = []
    reduce_actions: list[str] = []
    test_actions: list[str] = []

    if cats:
        top_c = cats[0]
        if top_c.get("followersPer1kViews") is not None:
            increase_actions.append(f"继续倾斜「{top_c['name']}」产能（实测每千播涨粉 {top_c['followersPer1kViews']}，{top_c['count']} 条样本）。")
        else:
            increase_actions.append(f"继续倾斜「{top_c['name']}」产能（平均互动分 {top_c.get('avgWeightedScore', 0)}）。")
    for r in growing_plats[:2]:
        increase_actions.append(f"{r['name']}近 14 天中位上升 +{r['medianTrendPct']}%，在日上限内保持稳定高质供给。")
    if not increase_actions:
        increase_actions.append("优先复用近 14 天达到 5× 平台中位线的爆款结构，避免分散试错。")

    dy_gs = gs.get("douyin") or {}
    if dy_gs.get("medianBounce") is not None and float(dy_gs["medianBounce"]) > 30.0:
        reduce_actions.append(f"压降抖音前 2 秒铺垫镜头（当前中位 2 秒跳出率 {dy_gs['medianBounce']}% > 30% 红线），首帧直接出结果。")
    for wc in [c for c in cats[1:] if float(c.get("avgWeightedScore") or 0) < 25.0][:1]:
        reduce_actions.append(f"减少「{wc['name']}」低效供给（{wc['count']} 条均互动分仅 {wc.get('avgWeightedScore', 0)}），避免稀释账号权重。")
    for r in declining_plats[:1]:
        reduce_actions.append(f"{r['name']}近 14 天中位回落 {r['medianTrendPct']}%，不盲目加量，先复盘低播作品共性。")
    if not reduce_actions:
        reduce_actions.append("停止无明确机会信号的凑更发布，低把握时保持零发观望。")

    for exp in (latest_audit.get("experiments") or [])[:3]:
        if not isinstance(exp, dict):
            continue
        ename = str(exp.get("name") or exp.get("id") or "未命名实验")
        ep_name = plat_name_map.get(str(exp.get("platform") or ""), str(exp.get("platform") or ""))
        verdict_lbl = str(exp.get("verdictLabel") or exp.get("verdict") or "进行中")
        ctrl_cnt = int(exp.get("controlCount") or 0)
        treat_cnt = int(exp.get("treatmentCount") or 0)
        if exp.get("verdict") == "insufficient_sample" and ctrl_cnt < default_min_n:
            hint = f"当前实验组 {treat_cnt} / 对照组 {ctrl_cnt}，需补齐对照组至 ≥{default_min_n} 条后再下结论"
        else:
            hint = verdict_lbl
        test_actions.append(f"[{ep_name}] {ename}：{hint}。")
    if not test_actions:
        test_actions.append("当前无进行中周批次实验，可在 Growth OS 发起单变量对照实验（每组 ≥5 条）。")

    diag_badges: list[str] = []
    if format_lock.get("lockedUntil"):
        diag_badges.append(f"格式冻结至 {format_lock['lockedUntil']}")
    if cal_gate.get("frozenUntilCalibrated"):
        diag_badges.append(
            f"权重标定锁（n≥{cal_gate.get('minSampleSize', 5)} 且 ≥{cal_gate.get('winRatioVsControl', 1.3)}×）"
        )
    if latest_audit.get("snapshotDate"):
        diag_badges.append(f"审计 {latest_audit['snapshotDate']}")

    north_star = {
        "totalViews": ns_views,
        "baselineTotalViews": baseline_14d,
        "target12wViews": target_12w,
        "multipleVsBaseline": round(ns_views / baseline_14d, 2) if baseline_14d > 0 else None,
        "totalPosts": ns_posts,
        "hitCount": ns_hits,
        "hitRatePct": round(ns_hits / ns_posts * 100.0, 1) if ns_posts > 0 else 0.0,
        "targetHitRatePct": 12.0,
    }

    return {
        "northStar14d": north_star,
        "platforms": plat_rows,
        "formatLock": format_lock,
        "calibrationGate": cal_gate,
        "latestAudit": latest_audit,
        "businessMetrics": {
            **north_star,
            "totalFollowers14d": ns_followers_sum if ns_has_followers else None,
            "totalInteractions14d": ns_interactions,
            "activeExperimentCount": len(latest_audit.get("experiments") or []),
        },
        "growthDiagnosis": {
            "platformMomentum": platform_momentum,
            "trackPerformance": track_performance,
            "calibrationInsights": calibration_insights,
        },
        "strategyActions": {
            "increase": increase_actions[:3],
            "reduce": reduce_actions[:3],
            "test": test_actions[:3],
        },
        "systemDiagnostics": {
            "summaryBadge": " · ".join(diag_badges) if diag_badges else "模型与系统参数正常",
            "formatLock": format_lock,
            "calibrationGate": cal_gate,
            "latestSnapshotDate": latest_audit.get("snapshotDate") or "",
        },
    }


# ---------------------------------------------------------------------------
# Full Dashboard Read Payload Builder
# ---------------------------------------------------------------------------

def build_dashboard_payload(platform_filter: str = "all") -> dict[str, Any]:
    platforms = list_platforms()
    plat_ids = [p["id"] for p in platforms]
    active_filter = platform_filter if platform_filter in plat_ids else "all"

    snap_dates = list_snapshot_dates()
    latest_snap = load_snapshot(snap_dates[-1]) if snap_dates else {}
    prev_snap = load_snapshot(snap_dates[-2]) if len(snap_dates) >= 2 else None
    live_cache = (latest_snap or {}).get("liveCache") or {}

    ws_meta = load_workspace_meta()
    episodes = list_all_episodes(ws_meta, slim=True)
    articles = list_all_articles(ws_meta)
    existing_slugs = {e["dirSlug"] for e in episodes}
    ideas = _parse_ideas(existing_slugs, ws_meta)

    with _DASH_LOCK:
        manual_store = _load_manual_store_unlocked()
        manual_account = _load_manual_account_unlocked()

    all_items = _collect_unified_items(ws_meta, episodes, articles, live_cache, manual_store)
    all_items, medians = _enrich_and_diagnose(all_items)

    # Platform overview cards (always across all platforms)
    platform_cards: list[dict[str, Any]] = []
    for p in platforms:
        pid = p["id"]
        tot = _summarize_platform_totals(all_items, pid, _merged_account((live_cache.get(pid) or {}).get("account") or {}, manual_account.get(pid)))
        prev_tot = ((prev_snap or {}).get("platformTotals") or {}).get(pid) if prev_snap else None
        delta_views = (tot["views"] - prev_tot["views"]) if (tot["views"] is not None and prev_tot and prev_tot.get("views") is not None) else None
        delta_followers = (tot["followersGain"] - prev_tot["followersGain"]) if (tot["followersGain"] is not None and prev_tot and prev_tot.get("followersGain") is not None) else None
        delta_interactions = (tot["interactions"] - prev_tot["interactions"]) if (prev_tot and prev_tot.get("interactions") is not None) else None
        platform_cards.append({
            **p,
            "stats": {
                **tot,
                "deltaViews": delta_views,
                "deltaFollowers": delta_followers,
                "deltaInteractions": delta_interactions,
                "medianFollowersPer1k": (medians.get(pid) or {}).get("followersPer1kViews"),
                "medianCompletionRate": (medians.get(pid) or {}).get("completionRate"),
                "medianRpm": (medians.get(pid) or {}).get("rpm"),
            },
        })

    # Filtered items for active tab
    scoped_items = all_items if active_filter == "all" else [x for x in all_items if x["platform"] == active_filter]

    # Aggregated KPIs for active scope
    scoped_views_vals = [int(x["views"]) for x in scoped_items if x.get("views") is not None]
    total_views = sum(scoped_views_vals) if scoped_views_vals else None
    scoped_fol_vals = [int(x["followersGain"]) for x in scoped_items if x.get("followersGain") is not None]
    total_followers = sum(scoped_fol_vals) if scoped_fol_vals else None
    total_interactions = sum(int(x["interactions"]) for x in scoped_items if x.get("interactions") is not None)
    total_revenue = round(sum(float(x["revenueYuan"]) for x in scoped_items if x.get("revenueYuan") is not None), 2)
    has_revenue = any(x.get("revenueYuan") is not None for x in scoped_items)

    # Yesterday deltas from snapshot diff
    delta_views: int | None = None
    delta_followers: int | None = None
    delta_interactions: int | None = None
    if prev_snap:
        target_pids = plat_ids if active_filter == "all" else [active_filter]
        dv_acc, df_acc, di_acc = 0, 0, 0
        dv_ok = df_ok = di_ok = False
        for card in platform_cards:
            if card["id"] not in target_pids:
                continue
            st = card["stats"]
            if st["deltaViews"] is not None:
                dv_acc += st["deltaViews"]
                dv_ok = True
            if st["deltaFollowers"] is not None:
                df_acc += st["deltaFollowers"]
                df_ok = True
            if st["deltaInteractions"] is not None:
                di_acc += st["deltaInteractions"]
                di_ok = True
        delta_views = dv_acc if dv_ok else None
        delta_followers = df_acc if df_ok else None
        delta_interactions = di_acc if di_ok else None

    overall_fpk = round((total_followers / total_views) * 1000.0, 2) if (total_views and total_views > 0 and total_followers is not None) else None
    median_fpk = _median_or_none([x["followersPer1kViews"] for x in scoped_items])
    median_comp = _median_or_none([x["completionRate"] for x in scoped_items])
    median_rpm = _median_or_none([x["rpm"] for x in scoped_items])

    # Category breakdown
    cat_map: dict[str, list[dict[str, Any]]] = {}
    for x in scoped_items:
        cat_map.setdefault(x.get("category") or "其他", []).append(x)
    categories = []
    for cname, clist in cat_map.items():
        c_views = sum(int(x["views"]) for x in clist if x.get("views") is not None)
        c_has_views = any(x.get("views") is not None for x in clist)
        c_fol = sum(int(x["followersGain"]) for x in clist if x.get("followersGain") is not None)
        c_has_fol = any(x.get("followersGain") is not None for x in clist)
        c_inter = sum(int(x["interactions"]) for x in clist if x.get("interactions") is not None)
        c_fpk = round((c_fol / c_views) * 1000.0, 2) if (c_has_views and c_views > 0 and c_has_fol) else None
        c_avg_ws = round(sum(float(x["weightedScore"] or 0) for x in clist) / len(clist), 1) if clist else 0.0
        categories.append({
            "name": cname,
            "color": CATEGORY_COLORS.get(cname, "#94a3b8"),
            "count": len(clist),
            "views": c_views if c_has_views else None,
            "followersGain": c_fol if c_has_fol else None,
            "interactions": c_inter,
            "followersPer1kViews": c_fpk,
            "avgWeightedScore": c_avg_ws,
            "medianCompletionRate": _median_or_none([x["completionRate"] for x in clist]),
        })
    categories.sort(
        key=lambda c: (
            c["followersPer1kViews"] if c["followersPer1kViews"] is not None else -1,
            c["avgWeightedScore"],
            c["count"],
        ),
        reverse=True,
    )

    # Daily trend series from snapshots (last 30 days)
    daily_trend: list[dict[str, Any]] = []
    prev_v = prev_f = prev_i = None
    for d in snap_dates[-30:]:
        sn = load_snapshot(d)
        if not sn:
            continue
        pt = sn.get("platformTotals") or {}
        target_pids = plat_ids if active_filter == "all" else [active_filter]
        v_sum, f_sum, i_sum = 0, 0, 0
        v_ok = f_ok = False
        for pid in target_pids:
            row = pt.get(pid) or {}
            if row.get("views") is not None:
                v_sum += int(row["views"])
                v_ok = True
            if row.get("followersGain") is not None:
                f_sum += int(row["followersGain"])
                f_ok = True
            i_sum += int(row.get("interactions") or 0)
        cur_v = v_sum if v_ok else None
        cur_f = f_sum if f_ok else None
        daily_trend.append({
            "date": d,
            "views": cur_v,
            "deltaViews": (cur_v - prev_v) if (cur_v is not None and prev_v is not None) else None,
            "followersGain": cur_f,
            "deltaFollowers": (cur_f - prev_f) if (cur_f is not None and prev_f is not None) else None,
            "interactions": i_sum,
            "deltaInteractions": (i_sum - prev_i) if prev_i is not None else None,
        })
        prev_v, prev_f, prev_i = cur_v, cur_f, i_sum

    # Today's summary (<= 3 concise data-grounded sentences)
    summary_lines: list[str] = []
    scope_label = "全平台" if active_filter == "all" else next((p["name"] for p in platforms if p["id"] == active_filter), active_filter)
    summary_lines.append(
        f"{scope_label}当前共追踪 {len(scoped_items)} 条作品，"
        f"累计播放/阅读 {f'{total_views:,}' if total_views is not None else '待补录'}，"
        f"累计互动 {total_interactions:,}"
        + (f"，累计涨粉 {total_followers:,}（每千播放涨粉 {overall_fpk}）。" if total_followers is not None and overall_fpk is not None else "。")
    )
    if prev_snap:
        parts = []
        if delta_views is not None:
            parts.append(f"播放/阅读 {'+' if delta_views >= 0 else ''}{delta_views:,}")
        if delta_followers is not None:
            parts.append(f"涨粉 {'+' if delta_followers >= 0 else ''}{delta_followers:,}")
        if delta_interactions is not None:
            parts.append(f"互动 {'+' if delta_interactions >= 0 else ''}{delta_interactions:,}")
        if parts:
            summary_lines.append(f"对比上一份快照（{snap_dates[-2]}），日增：{'，'.join(parts)}。")
    else:
        summary_lines.append("当前仅有单日基准数据，明天再次同步后将自动计算「昨日新增播放与涨粉」。")

    if categories:
        top_cat = categories[0]
        if top_cat["followersPer1kViews"] is not None:
            summary_lines.append(f"当前效率最高分类为「{top_cat['name']}」（{top_cat['count']} 条，每千播放涨粉 {top_cat['followersPer1kViews']}）。")
        else:
            summary_lines.append(f"当前互动均值最高分类为「{top_cat['name']}」（{top_cat['count']} 条，平均互动分 {top_cat['avgWeightedScore']}）。")

    # Platform-specific growth insights (live computed from real data)
    growth_stats = _compute_platform_growth_stats(all_items)
    platform_insights = _build_platform_insights(all_items, platforms, active_filter)
    plat_meta_map = {p["id"]: p for p in platforms}

    # Today's topic suggestions (3-4 items: blend real-time hot topics + local ideas routed to best-fit platform)
    top_cat_name = categories[0]["name"] if categories else "开源工具"
    unused_ideas = [i for i in ideas if not i.get("hasEpisode")]
    scored_topics: list[tuple[float, dict[str, Any]]] = []
    for idx, ht in enumerate(_load_realtime_hot_topics(limit=3)):
        ht_title = ht["title"]
        ht_cat = _normalize_category("", ht_title)
        if ht_cat == "其他":
            ht_cat = "深度热点"
        t_plat = "wechat_channels" if (active_filter == "wechat_channels" or (active_filter == "all" and idx % 2 == 0)) else "wechat_mp"
        if active_filter == "douyin":
            t_plat = "douyin"
        pm = plat_meta_map.get(t_plat, {"shortName": t_plat, "color": "#94a3b8"})
        scored_topics.append((
            52.0 - idx * 4.0 + (30.0 if active_filter == t_plat else 0.0),
            {
                "slug": "",
                "title": f"🔥 {ht_title}",
                "category": ht_cat,
                "categoryColor": CATEGORY_COLORS.get(ht_cat, "#f5c518"),
                "targetPlatform": t_plat,
                "targetPlatformName": pm["shortName"],
                "targetPlatformColor": pm["color"],
                "why": ht.get("summary") or "实时热榜高关注事件，适合快速出片抢首波推荐流",
                "evidence": f"实时热点（{ht['sourceCount']} 路信号源）· 对标高播突发模型",
                "priority": "S",
            },
        ))
    for idea in unused_ideas:
        title = idea.get("title") or ""
        cat_name = _normalize_category(idea.get("mainType"), title)
        full_text = f"{title} {idea.get('topic') or ''} {idea.get('logic') or ''}".lower()
        if cat_name == "开源工具" or idea.get("mainType") == "ai_tools":
            t_plat = "douyin"
        elif cat_name in ("深度热点", "工具实测"):
            t_plat = "wechat_mp"
        else:
            t_plat = "wechat_channels"

        sc = 15.0 if idea.get("priority") == "S" else 5.0
        if active_filter != "all" and t_plat == active_filter:
            sc += 40.0
        if t_plat == "douyin":
            dy_hits = [k for k in _DY_PROVEN_KEYWORDS if k in full_text]
            sc += min(24.0, len(dy_hits) * 12.0) + 12.0
            dy_g = growth_stats["douyin"]
            evidence = (
                f"抖音「开源工具」实测千粉 {dy_g['toolFpk']}（贡献 {dy_g['toolFolShare']}% 涨粉）"
                if dy_g.get("toolFpk") is not None
                else "抖音开源工具类目转化效率最高"
            )
        elif t_plat == "wechat_mp":
            if _MP_VIRAL_CRISIS_RE.search(title) or any(k in full_text for k in _MP_CRISIS_KEYWORDS):
                sc += 22.0
            if any(k in full_text for k in _MP_BIGTECH_ENTITIES):
                sc += 12.0
            mp_g = growth_stats["wechat_mp"]
            evidence = (
                f"公众号深度热点中位 {int(mp_g['deepMedViews'])} 读，工具类转发率 {mp_g['toolsShareRate']}%"
                if mp_g.get("deepMedViews") is not None and mp_g.get("toolsShareRate") is not None
                else "契合公众号 75% 深度热点 + 25% 工具实测策略"
            )
        else:
            if any(k in full_text for k in _WX_SCENE_KEYWORDS):
                sc += 20.0
            if any(k in full_text for k in _WX_BREAK_KEYWORDS):
                sc += 16.0
            wx_g = growth_stats["wechat_channels"]
            evidence = (
                f"视频号具象提问/权威突发表现突出（最高 {wx_g['topViews']:,} 播）"
                if wx_g.get("topViews") is not None
                else "视频号具象提问与权威突发完播/转发更优"
            )
        pm = plat_meta_map.get(t_plat, {"shortName": t_plat, "color": "#94a3b8"})
        scored_topics.append((
            sc,
            {
                "slug": idea.get("slug") or "",
                "title": title,
                "category": cat_name,
                "categoryColor": CATEGORY_COLORS.get(cat_name, "#94a3b8"),
                "targetPlatform": t_plat,
                "targetPlatformName": pm["shortName"],
                "targetPlatformColor": pm["color"],
                "why": (idea.get("logic") or idea.get("topic") or "贴合该平台实测高增长模型，适合快速制作验证")[:80],
                "evidence": evidence,
                "priority": idea.get("priority") or "S",
            },
        ))
    scored_topics.sort(key=lambda x: x[0], reverse=True)
    topic_suggestions: list[dict[str, Any]] = [item for _, item in scored_topics[:4]]
    if not topic_suggestions:
        fb_plat = active_filter if active_filter != "all" else "douyin"
        pm = plat_meta_map.get(fb_plat, {"shortName": "抖音", "color": "#5ac8fa"})
        topic_suggestions.append({
            "slug": "",
            "title": f"围绕「{top_cat_name}」延展一期 50 秒强结果对比视频",
            "category": top_cat_name,
            "categoryColor": CATEGORY_COLORS.get(top_cat_name, "#94a3b8"),
            "targetPlatform": fb_plat,
            "targetPlatformName": pm["shortName"],
            "targetPlatformColor": pm["color"],
            "why": "当前选题库待做条目已清空，建议从表现最好的分类继续复利。",
            "evidence": f"「{top_cat_name}」当前排名分类效率第一",
            "priority": "S",
        })

    # Actionable alerts (max 5, prioritized by highest-leverage bottleneck)
    alerts: list[dict[str, Any]] = []
    high_bounce = sorted(
        [x for x in scoped_items if x.get("twoSecBounce") is not None and float(x["twoSecBounce"]) > 30],
        key=lambda x: float(x.get("views") or 0),
        reverse=True,
    )
    if high_bounce:
        hb = high_bounce[0]
        med_b = _median_or_none([x.get("twoSecBounce") for x in scoped_items])
        alerts.append({
            "level": "err",
            "title": f"{len(high_bounce)} 条作品 2 秒跳出率超 30% 红线" + (f"（中位 {med_b}%）" if med_b is not None else ""),
            "detail": f"例如《{hb['title'][:22]}》播放 {hb.get('views') or 0}、2 秒跳出 {hb['twoSecBounce']}%，下期前 2 秒直接出结果画面压跳出。",
            "itemId": hb["id"],
            "platform": hb["platform"],
        })

    zero_comment_high = sorted(
        [
            x for x in scoped_items
            if x.get("comments") == 0 and ((x.get("likes") or 0) >= 5 or (x.get("collects") or 0) >= 3)
        ],
        key=lambda x: int(x.get("collects") or 0) * 2 + int(x.get("likes") or 0),
        reverse=True,
    )
    if zero_comment_high:
        top_z = zero_comment_high[0]
        alerts.append({
            "level": "warn",
            "title": f"{len(zero_comment_high)} 条高藏/高赞作品目前 0 评论",
            "detail": f"最高潜《{top_z['title'][:22]}》（赞 {top_z.get('likes') or 0} / 藏 {top_z.get('collects') or 0}），立即补置顶二选一首评撬动二次推流。",
            "itemId": top_z["id"],
            "platform": top_z["platform"],
        })

    for card in platform_cards:
        if active_filter != "all" and card["id"] != active_filter:
            continue
        st = card["sync"]
        if st.get("status") in ("auth_required", "not_installed", "error", "limited"):
            alerts.append({
                "level": "warn" if st.get("status") == "limited" else "err",
                "title": f"{card['name']}同步提醒",
                "detail": st.get("message") or "请检查平台授权或连接配置",
                "platform": card["id"],
            })
        elif card["id"] == "wechat_channels" and st.get("status") == "local_only":
            alerts.append({
                "level": "warn",
                "title": "微信视频号当前为仅本地数据",
                "detail": "建议点击「导入/录入快照」粘贴视频号助手最新播放、完播与转发，保持推荐模型准确。",
                "platform": "wechat_channels",
            })

    if not snap_dates:
        alerts.append({
            "level": "info",
            "title": "尚未生成首份每日快照",
            "detail": "点击右上角「一键同步数据」立即保存今日快照，次日起自动计算昨日新增播放与涨粉。",
        })

    missing_views_count = sum(1 for x in scoped_items if x.get("views") is None)
    if missing_views_count > 0 and len(alerts) < 5:
        alerts.append({
            "level": "info",
            "title": f"{missing_views_count} 条作品缺少播放/阅读量",
            "detail": "可通过「录入/导入快照」粘贴创作者后台表格，补齐后自动计算每千播放涨粉。",
        })

    today_published, tomorrow_plan = _build_daily_publishing_brief(
        platforms=platforms,
        all_items=all_items,
        episodes=episodes,
        articles=articles,
        ideas=ideas,
        categories=categories,
        active_filter=active_filter,
    )

    from services.scoring import attach_candidate_score_card, score_topic_suggestion
    for plat_plan in tomorrow_plan.get("platforms") or []:
        pid = str(plat_plan.get("platform") or "")
        attach_candidate_score_card(plat_plan.get("primary"), pid)
        for sl in plat_plan.get("slots") or []:
            if isinstance(sl, dict):
                attach_candidate_score_card(sl.get("candidate"), pid)
        for bk in plat_plan.get("backups") or []:
            attach_candidate_score_card(bk, pid)

    for ts_item in topic_suggestions:
        ts_item["scoreCard"] = score_topic_suggestion(ts_item)
    topic_suggestions.sort(key=lambda x: (x.get("scoreCard") or {}).get("total", 0), reverse=True)

    growth_intelligence = _build_growth_intelligence(
        all_items,
        snap_dates[-1] if snap_dates else "",
        categories=categories,
        growth_stats=growth_stats,
    )

    return {
        "generatedAt": _now_str(),
        "activePlatform": active_filter,
        "snapshotDates": snap_dates[-30:],
        "latestSnapshotDate": snap_dates[-1] if snap_dates else "",
        "prevSnapshotDate": snap_dates[-2] if len(snap_dates) >= 2 else "",
        "platforms": platform_cards,
        "platformInsights": platform_insights,
        "growthIntelligence": growth_intelligence,
        "todayPublished": today_published,
        "tomorrowPlan": tomorrow_plan,
        "summaryLines": summary_lines[:3],
        "kpis": {
            "totalItems": len(scoped_items),
            "totalViews": total_views,
            "deltaViews": delta_views,
            "totalFollowers": total_followers,
            "deltaFollowers": delta_followers,
            "totalInteractions": total_interactions,
            "deltaInteractions": delta_interactions,
            "followersPer1kViews": overall_fpk,
            "medianFollowersPer1k": median_fpk,
            "medianCompletionRate": median_comp,
            "medianRpm": median_rpm,
            "totalRevenueYuan": total_revenue if has_revenue else None,
        },
        "medians": medians,
        "recentItems": scoped_items[:4],
        "topicSuggestions": topic_suggestions[:4],
        "alerts": alerts[:5],
        "categories": categories,
        "dailyTrend": daily_trend,
        "items": scoped_items,
    }


_AUTO_SYNC_STARTED = False


def start_dashboard_auto_sync_loop(on_synced: Any = None, target_hour: int = 9) -> None:
    """内置每日定时只读快照守护线程：工作台运行时每天到达 target_hour（默认 09:00）自动生成当日快照。"""
    global _AUTO_SYNC_STARTED
    with _DASH_LOCK:
        if _AUTO_SYNC_STARTED:
            return
        _AUTO_SYNC_STARTED = True

    def _loop() -> None:
        while True:
            try:
                now = datetime.now()
                today = now.strftime("%Y-%m-%d")
                if now.hour >= target_hour and not (SNAPSHOTS_DIR / f"{today}.json").is_file():
                    res = sync_platforms()
                    if callable(on_synced):
                        on_synced(res)
            except Exception:
                pass
            time.sleep(300)

    t = threading.Thread(target=_loop, name="dashboard-daily-sync", daemon=True)
    t.start()

