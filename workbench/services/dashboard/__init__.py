"""多平台数据看板聚合包（已从 3,320 行单体拆分为 store / sync / brief / __init__）。"""

from __future__ import annotations

import logging
import math
import re
import sqlite3

_logger = logging.getLogger(__name__)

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
# Growth Intelligence Aggregator (Leo Studio 2.0 Phase 4 · P1 / P1.2)
# ---------------------------------------------------------------------------

_Z_CRIT_95 = 1.959963984540054

_CATEGORY_TO_TRACK_NAME: dict[str, str] = {
    "开源工具": "开源工具",
    "深度热点": "AI 热点",
    "AI 热点": "AI 热点",
    "科普百科": "知识纪录片",
    "知识纪录片": "知识纪录片",
    "情感视觉散文": "情感视觉散文",
}


def _compute_fisher_z_ci95(rho: float | None, n: int) -> tuple[float | None, float | None, bool | None]:
    """计算 Spearman ρ 的 Fisher-z 近似 95% 置信区间。

    - 输入非法（NaN/Inf/|ρ|>1/bool/n<4）时返回 (None, None, None)。
    - |ρ| >= 0.999999 时属于 Fisher-z 边界（atanh 未定义），有限样本仍存在不确定性，
      不返回 [1.0, 1.0] 或 [-1.0, -1.0]，统一返回 (None, None, None)。
    """
    if rho is None or isinstance(rho, bool) or not isinstance(rho, (int, float)):
        return None, None, None
    if isinstance(n, bool) or not isinstance(n, int) or n < 4:
        return None, None, None
    if not math.isfinite(rho) or abs(rho) > 1.0:
        return None, None, None
    if abs(rho) >= 0.999999:
        return None, None, None
    z = math.atanh(rho)
    se = 1.0 / math.sqrt(n - 3)
    lo = round(math.tanh(z - _Z_CRIT_95 * se), 3)
    hi = round(math.tanh(z + _Z_CRIT_95 * se), 3)
    crosses_zero = lo <= 0.0 <= hi
    return lo, hi, crosses_zero


_SAFE_DEFAULT_MIN_SAMPLE_SIZE = 5


def _is_valid_positive_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool) and val >= 1


def _parse_positive_int_config(
    raw: Any,
    fallback: Any,
    *,
    field_name: str,
    context: str = "",
    missing_ok: bool = False,
) -> int:
    """严格校验正整数配置（拒绝 bool/float/NaN/Inf/非正数/非法字符串），非法时记录 warning 并安全回退。"""
    if _is_valid_positive_int(fallback):
        safe_fallback = fallback
    else:
        _logger.warning(
            "Invalid default %s=%r in %s; falling back to safe default %d",
            field_name,
            fallback,
            context or "dashboard",
            _SAFE_DEFAULT_MIN_SAMPLE_SIZE,
        )
        safe_fallback = _SAFE_DEFAULT_MIN_SAMPLE_SIZE

    if missing_ok:
        return safe_fallback
    if _is_valid_positive_int(raw):
        return raw
    _logger.warning(
        "Invalid %s=%r in %s; falling back to %d",
        field_name,
        raw,
        context or "dashboard",
        safe_fallback,
    )
    return safe_fallback


def _interpret_spearman_calibration(
    platform: str,
    name: str,
    cal: dict[str, Any],
    default_min_n: int = _SAFE_DEFAULT_MIN_SAMPLE_SIZE,
) -> dict[str, Any]:
    """将 Spearman ρ、样本量与 Fisher-z 近似 95% 置信区间转译为严谨的中文语义诊断。"""
    rho_raw = cal.get("spearmanRho")
    n_raw = cal.get("sampleSize")
    min_n = _parse_positive_int_config(
        cal.get("minSampleSize"),
        default_min_n,
        field_name="minSampleSize",
        context=f"spearman_calibration:{platform}",
        missing_ok=("minSampleSize" not in cal),
    )
    causality_notice = "相关性不代表因果关系，不单独作为自动调权依据。"

    # 校验非法输入（NaN/Inf/|ρ|>1/bool/负样本量）
    invalid_rho = False
    rho: float | None = None
    if rho_raw is not None:
        if isinstance(rho_raw, bool) or not isinstance(rho_raw, (int, float)):
            invalid_rho = True
        else:
            rf = float(rho_raw)
            if not math.isfinite(rf) or abs(rf) > 1.0:
                invalid_rho = True
            else:
                rho = round(rf, 4)

    invalid_n = False
    n = 0
    if n_raw is not None:
        if isinstance(n_raw, bool) or not isinstance(n_raw, int) or n_raw < 0:
            invalid_n = True
        else:
            n = n_raw

    if invalid_rho or invalid_n:
        _logger.warning(
            "Invalid Spearman calibration input for %s: rho=%r, n=%r",
            platform,
            rho_raw,
            n_raw,
        )
        return {
            "platform": platform,
            "name": name,
            "spearmanRho": None,
            "sampleSize": n if not invalid_n else 0,
            "minSampleSize": min_n,
            "ci95Low": None,
            "ci95High": None,
            "ciCrossesZero": None,
            "ciMethod": "invalid_input",
            "ciLabel": "输入异常（ρ 须在 [-1, 1] 且为有限数，n ≥ 0）",
            "causalityNotice": causality_notice,
            "strengthLabel": "数据异常",
            "confidenceLabel": "输入异常，已拦截",
            "tone": "danger",
            "interpretation": (
                f"{name}发前评分相关性输入存在非法值（ρ={rho_raw!r}, n={n_raw!r}），已拦截计算；"
                "请检查标定脚本输出，切勿据此做模型判断。"
            ),
        }

    if rho is None or n == 0:
        return {
            "platform": platform,
            "name": name,
            "spearmanRho": None,
            "sampleSize": n,
            "minSampleSize": min_n,
            "ci95Low": None,
            "ci95High": None,
            "ciCrossesZero": None,
            "ciMethod": "not_applicable",
            "ciLabel": "未计算（暂无样本）",
            "causalityNotice": causality_notice,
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

    is_perfect_boundary = abs(rho) >= 0.999999
    ci_low, ci_high, crosses_zero = _compute_fisher_z_ci95(rho, n)
    if is_perfect_boundary:
        ci_method = "perfect_corr_boundary"
        ci_label = f"Fisher-z 近似 95% CI 边界未定义（|ρ|=1，有限样本 n={n} 仍有不确定性）"
    elif ci_low is None or ci_high is None:
        ci_method = "insufficient_sample"
        ci_label = f"样本不足（n={n} < 4，不计算 Fisher-z 近似 95% CI）"
    else:
        ci_method = "fisher_z_approx"
        ci_label = f"Fisher-z 近似 95% CI [{ci_low:+.3f}, {ci_high:+.3f}]"

    if n < 4 or n < min_n:
        conf = f"样本不足（n={n}，需 n≥{min_n}）"
        tone = "hold"
        if is_perfect_boundary:
            ci_note = f"|ρ|=1 属于 Fisher-z 边界且有限样本 n={n} 仍有不确定性"
        elif ci_low is not None:
            ci_note = f"Fisher-z 近似 95% CI [{ci_low:+.3f}, {ci_high:+.3f}]"
        else:
            ci_note = "n < 4 无法计算 Fisher-z 近似 95% 置信区间"
        interp = (
            f"{name}当前 ρ={rho:.4f}（{strength}，{ci_note}），但有效样本仅 {n} 条（低于门槛 {min_n} 条），"
            "不能判定为可靠预测能力，暂不据此判定模型有效或无效；相关性不代表因果关系。"
        )
    elif is_perfect_boundary:
        conf = f"完全相关边界（n={n}，有限样本仍有不确定性）"
        tone = "warn"
        interp = (
            f"{name} ρ={rho:.4f}（{strength}，n={n}），|ρ|=1 位于 Fisher-z 近似边界，不按零误差区间处理；"
            "有限样本下完全单调仍存在抽样不确定性，需排查样本量与并列秩次，不能判定具备零误差预测能力或因果关系。"
        )
    elif crosses_zero:
        conf = f"相关性不确定（n={n}，近似 95% CI 跨越 0）"
        if tone == "done":
            tone = "warn"
        interp = (
            f"{name} ρ={rho:.4f}（{strength}，n={n}），Fisher-z 近似 95% 置信区间 [{ci_low:+.3f}, {ci_high:+.3f}] 跨越 0，"
            "相关性方向不确定且关联较弱，不能判定具备稳定预测能力，请勿仅凭评分做发布取舍；相关性不代表因果关系。"
        )
    elif n < 20:
        conf = f"小样本参考（n={n}，近似 95% CI 未跨 0）"
        if rho >= 0.30:
            interp = (
                f"{name} ρ={rho:.4f}（{strength}，n={n}），Fisher-z 近似 95% 置信区间 [{ci_low:+.3f}, {ci_high:+.3f}] 未跨 0，"
                "发前排序与实际表现呈正向一致，但仍属小样本近似区间，不能判定已具备稳定预测能力，且相关性不代表因果关系。"
            )
        else:
            interp = (
                f"{name} ρ={rho:.4f}（{strength}，n={n}），Fisher-z 近似 95% 置信区间 [{ci_low:+.3f}, {ci_high:+.3f}]，"
                "当前发前评分与实际表现关联较弱或偏离，请勿单独依赖评分决策；相关性不代表因果关系。"
            )
    else:
        conf = f"样本较充分（n={n}，近似 95% CI 未跨 0）"
        if rho >= 0.30:
            interp = (
                f"{name} ρ={rho:.4f}（{strength}，n={n}），Fisher-z 近似 95% 置信区间 [{ci_low:+.3f}, {ci_high:+.3f}] 未跨 0，"
                "发前排序与真实表现具备正向统计参考价值，但相关性不代表因果关系，仍需结合对照实验验证。"
            )
        else:
            interp = (
                f"{name} ρ={rho:.4f}（{strength}，n={n}），Fisher-z 近似 95% 置信区间 [{ci_low:+.3f}, {ci_high:+.3f}]，"
                "预测排序与真实表现关联偏弱，需排查特征权重或平台分发变化；相关性不代表因果关系。"
            )

    return {
        "platform": platform,
        "name": name,
        "spearmanRho": rho,
        "sampleSize": n,
        "minSampleSize": min_n,
        "ci95Low": ci_low,
        "ci95High": ci_high,
        "ciCrossesZero": crosses_zero,
        "ciMethod": ci_method,
        "ciLabel": ci_label,
        "causalityNotice": causality_notice,
        "strengthLabel": strength,
        "confidenceLabel": conf,
        "tone": tone,
        "interpretation": interp,
    }


def _canonical_exp_id(raw_id: Any) -> str:
    """将实验 ID 归一化为小写连字符形式，避免大小写/下划线/空格差异导致重复。"""
    s = str(raw_id or "").strip().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _canonical_exp_name_key(platform: Any, name: Any) -> tuple[str, str]:
    """按 (platform, 归一化实验名) 生成去重键，兜底缺 ID 或 ID 格式不一致的快照实验。"""
    plat = str(platform or "").strip().lower()
    norm_name = re.sub(r"\s+", " ", str(name or "").strip().lower())
    return plat, norm_name


def _load_growth_entities_for_strategy(
    ref_date_str: str,
    diag_experiments: list[dict[str, Any]] | None = None,
    growth_db_path: Path | None = None,
    default_min_n: int = 5,
) -> dict[str, Any]:
    """只读加载 SQLite 赛道/有效机会/正式实验，并与 daily_diagnosis.json 实验做无重复合并。

    - 严禁向 SQLite 写入或迁移任何诊断快照实验。
    - 显式记录并上报 SQLite 缺失/缺表/读取异常，不静默伪装为空数据。
    - 实验合并同时按归一化 ID 与 (platform, normalized_name) 去重。
    """
    db_path = growth_db_path or (ROOT_DIR / "data" / "growth.sqlite3")
    tracks_by_name: dict[str, dict[str, Any]] = {}
    tracks_by_id: dict[str, dict[str, Any]] = {}
    opps_by_track_id: dict[str, list[dict[str, Any]]] = {}
    opps_by_platform: dict[str, list[dict[str, Any]]] = {}
    sqlite_experiments: list[dict[str, Any]] = []

    sqlite_status = "ok"
    sqlite_error = ""
    missing_tables: list[str] = []
    query_errors: list[str] = []

    def _record_op_error(table_name: str, exc: sqlite3.OperationalError) -> None:
        msg = str(exc)
        if "no such table" in msg.lower():
            missing_tables.append(table_name)
            _logger.warning("Growth OS SQLite missing table %s in %s: %s", table_name, db_path, msg)
        else:
            query_errors.append(f"{table_name}: {msg}")
            _logger.warning("Growth OS SQLite query error on %s in %s: %s", table_name, db_path, msg)

    if not db_path.is_file():
        sqlite_status = "db_missing"
        sqlite_error = f"Growth OS 数据库不存在：{db_path.name}"
        _logger.warning("Growth OS SQLite DB missing at %s", db_path)
    else:
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row

            # 1. tracks
            try:
                for row in conn.execute("SELECT track_id, name, lifecycle_stage FROM tracks").fetchall():
                    t_obj = {
                        "trackId": str(row["track_id"]),
                        "name": str(row["name"]),
                        "lifecycleStage": str(row["lifecycle_stage"] or "discovery"),
                    }
                    tracks_by_id[t_obj["trackId"]] = t_obj
                    tracks_by_name[t_obj["name"]] = t_obj
            except sqlite3.OperationalError as exc:
                _record_op_error("tracks", exc)

            # 2. track_opportunities mapping
            opp_to_track_ids: dict[str, list[str]] = {}
            try:
                for row in conn.execute("SELECT track_id, opportunity_id FROM track_opportunities").fetchall():
                    opp_to_track_ids.setdefault(str(row["opportunity_id"]), []).append(str(row["track_id"]))
            except sqlite3.OperationalError as exc:
                _record_op_error("track_opportunities", exc)

            # 3. valid non-expired content_opportunities (candidate/approved, score >= 60)
            try:
                rows = conn.execute(
                    """
                    SELECT opportunity_id, title, target_platform, angle_summary, overall_score, status, expires_at
                    FROM content_opportunities
                    WHERE status IN ('candidate', 'approved')
                      AND COALESCE(overall_score, 0) >= 60.0
                    """
                ).fetchall()
                for row in rows:
                    exp_at = str(row["expires_at"] or "").strip()
                    if exp_at and ref_date_str and exp_at[:10] < ref_date_str[:10]:
                        continue
                    oid = str(row["opportunity_id"])
                    plat = str(row["target_platform"] or "").strip()
                    opp_obj = {
                        "opportunityId": oid,
                        "title": str(row["title"] or ""),
                        "targetPlatform": plat,
                        "overallScore": float(row["overall_score"] or 0),
                    }
                    if plat:
                        opps_by_platform.setdefault(plat, []).append(opp_obj)

                    matched_tids = list(opp_to_track_ids.get(oid) or [])
                    if not matched_tids:
                        angle = str(row["angle_summary"] or "")
                        if angle.startswith("[") and "]" in angle:
                            tag = angle[1 : angle.index("]")].strip()
                            if tag in tracks_by_name:
                                matched_tids.append(tracks_by_name[tag]["trackId"])
                    for tid in matched_tids:
                        opps_by_track_id.setdefault(tid, []).append(opp_obj)
            except sqlite3.OperationalError as exc:
                _record_op_error("content_opportunities", exc)

            # 4. SQLite formal experiments (priority source)
            arm_counts: dict[str, dict[str, int]] = {}
            try:
                for row in conn.execute(
                    """
                    SELECT experiment_id, arm, COUNT(*) AS cnt
                    FROM experiment_assignments
                    WHERE COALESCE(assignment_status, '') != 'excluded'
                    GROUP BY experiment_id, arm
                    """
                ).fetchall():
                    arm_counts.setdefault(str(row["experiment_id"]), {})[str(row["arm"])] = int(row["cnt"] or 0)
            except sqlite3.OperationalError as exc:
                _record_op_error("experiment_assignments", exc)

            try:
                exp_rows = conn.execute(
                    """
                    SELECT experiment_id, name, hypothesis, platform, variable_name, primary_metric,
                           status, start_at, end_at, min_sample_per_arm
                    FROM experiments
                    ORDER BY created_at DESC
                    """
                ).fetchall()
                for row in exp_rows:
                    eid = str(row["experiment_id"])
                    arms = arm_counts.get(eid) or {}
                    treat_cnt = int(arms.get("treatment", 0))
                    ctrl_cnt = int(arms.get("control", 0))
                    min_arm = int(row["min_sample_per_arm"] or default_min_n)
                    st = str(row["status"] or "running")
                    if st in ("completed", "concluded"):
                        stage_lbl = "已结项"
                    elif treat_cnt < min_arm or ctrl_cnt < min_arm:
                        stage_lbl = f"样本积累中（实验组 {treat_cnt} / 对照组 {ctrl_cnt}，每组需 ≥{min_arm}）"
                    else:
                        stage_lbl = f"样本达标待结项（实验组 {treat_cnt} / 对照组 {ctrl_cnt}）"
                    sqlite_experiments.append({
                        "experimentId": eid,
                        "name": str(row["name"] or eid),
                        "platform": str(row["platform"] or ""),
                        "status": st,
                        "stageLabel": stage_lbl,
                        "treatmentCount": treat_cnt,
                        "controlCount": ctrl_cnt,
                        "minSamplePerArm": min_arm,
                        "experimentSource": "sqlite",
                        "sourceLabel": "正式实验记录 (SQLite)",
                        "idMissing": False,
                    })
            except sqlite3.OperationalError as exc:
                _record_op_error("experiments", exc)
        except Exception as exc:
            sqlite_status = "error"
            sqlite_error = f"读取 Growth OS 数据库失败：{exc}"
            _logger.warning("Growth OS SQLite open/read failed for %s: %s", db_path, exc)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

        if sqlite_status == "ok":
            if query_errors:
                sqlite_status = "error"
                sqlite_error = "；".join(query_errors[:3])
            elif missing_tables:
                sqlite_status = "schema_missing"
                sqlite_error = f"Growth OS 数据库缺少表：{', '.join(missing_tables)}"

    # Merge SQLite (priority) + diagnosis_snapshot (read-only fallback, dedup by canonical ID + (platform, name))
    merged_experiments: list[dict[str, Any]] = list(sqlite_experiments)
    seen_canon_ids = {
        cid for cid in (_canonical_exp_id(e["experimentId"]) for e in merged_experiments) if cid
    }
    seen_name_keys = {
        nk for nk in (_canonical_exp_name_key(e["platform"], e["name"]) for e in merged_experiments) if nk[1]
    }

    for raw_exp in diag_experiments or []:
        if not isinstance(raw_exp, dict):
            continue
        raw_eid = str(raw_exp.get("id") or raw_exp.get("experiment_id") or "").strip()
        raw_name = str(raw_exp.get("name") or "").strip()
        raw_plat = str(raw_exp.get("platform") or "").strip()
        canon_id = _canonical_exp_id(raw_eid)
        name_key = _canonical_exp_name_key(raw_plat, raw_name) if raw_name else ("", "")

        if canon_id and canon_id in seen_canon_ids:
            continue
        if name_key[1] and name_key in seen_name_keys:
            continue

        if canon_id:
            seen_canon_ids.add(canon_id)
        if name_key[1]:
            seen_name_keys.add(name_key)

        id_missing = not bool(raw_eid)
        if id_missing:
            fallback_slug = _canonical_exp_id(raw_name) or str(len(merged_experiments) + 1)
            eff_eid = f"snapshot-noid-{raw_plat or 'all'}-{fallback_slug}"
            src_label = "诊断快照实验 (只读兼容·缺ID)"
        else:
            eff_eid = raw_eid
            src_label = "诊断快照实验 (只读兼容)"

        treat_cnt = int(raw_exp.get("treatmentCount") or 0)
        ctrl_cnt = int(raw_exp.get("controlCount") or 0)
        min_arm = int(raw_exp.get("minSamplePerArm") or default_min_n)
        st = str(raw_exp.get("status") or "active")
        verdict = str(raw_exp.get("verdict") or "")
        verdict_lbl = str(raw_exp.get("verdictLabel") or "")
        if verdict == "insufficient_sample" or treat_cnt < min_arm or ctrl_cnt < min_arm:
            stage_lbl = f"样本积累中（实验组 {treat_cnt} / 对照组 {ctrl_cnt}，每组需 ≥{min_arm}）"
        elif verdict_lbl:
            stage_lbl = verdict_lbl
        else:
            stage_lbl = f"进行中（实验组 {treat_cnt} / 对照组 {ctrl_cnt}）"
        merged_experiments.append({
            "experimentId": eff_eid,
            "name": raw_name or raw_eid or "未命名实验",
            "platform": raw_plat,
            "status": st,
            "stageLabel": stage_lbl,
            "treatmentCount": treat_cnt,
            "controlCount": ctrl_cnt,
            "minSamplePerArm": min_arm,
            "experimentSource": "diagnosis_snapshot",
            "sourceLabel": src_label,
            "idMissing": id_missing,
        })

    return {
        "tracksByName": tracks_by_name,
        "tracksById": tracks_by_id,
        "oppsByTrackId": opps_by_track_id,
        "oppsByPlatform": opps_by_platform,
        "experiments": merged_experiments,
        "sqliteExperimentCount": len(sqlite_experiments),
        "snapshotExperimentCount": sum(1 for e in merged_experiments if e["experimentSource"] == "diagnosis_snapshot"),
        "dataHealth": {
            "sqliteStatus": sqlite_status,
            "sqliteError": sqlite_error,
            "missingTables": missing_tables,
        },
    }


def _build_growth_intelligence(
    all_items: list[dict[str, Any]],
    latest_snap_date: str,
    categories: list[dict[str, Any]] | None = None,
    growth_stats: dict[str, Any] | None = None,
    growth_db_path: Path | None = None,
    diag_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """汇总 Growth Intelligence 三层结构：经营指标 / 增长诊断 / 五段式策略卡 + 折叠系统诊断。"""
    baseline_14d = 33136
    target_12w = 331360
    try:
        ref_dt = datetime.strptime(latest_snap_date[:10], "%Y-%m-%d") if latest_snap_date else datetime.now()
    except ValueError:
        ref_dt = datetime.now()
    ref_date_str = ref_dt.strftime("%Y-%m-%d")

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
                "minSampleSize": _parse_positive_int_config(
                    cg.get("min_sample_size"),
                    _SAFE_DEFAULT_MIN_SAMPLE_SIZE,
                    field_name="min_sample_size",
                    context="winning_weights.calibration_gate",
                    missing_ok=("min_sample_size" not in cg),
                ),
                "winRatioVsControl": float(cg.get("win_ratio_vs_control", 1.3)),
            }
        except Exception:
            pass

    latest_audit: dict[str, Any] = {}
    if diag_override is not None:
        latest_audit = {
            "snapshotDate": diag_override.get("snapshotDate") or "",
            "scorerCalibration": diag_override.get("scorerCalibration") or {},
            "experiments": diag_override.get("experiments") or [],
        }
    else:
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

    default_min_n = _parse_positive_int_config(
        cal_gate.get("minSampleSize"),
        _SAFE_DEFAULT_MIN_SAMPLE_SIZE,
        field_name="minSampleSize",
        context="growth_intelligence.cal_gate",
        missing_ok=("minSampleSize" not in cal_gate),
    )
    entities = _load_growth_entities_for_strategy(
        ref_date_str=ref_date_str,
        diag_experiments=latest_audit.get("experiments") or [],
        growth_db_path=growth_db_path,
        default_min_n=default_min_n,
    )
    merged_experiments: list[dict[str, Any]] = entities["experiments"]
    tracks_by_name: dict[str, dict[str, Any]] = entities["tracksByName"]
    opps_by_track_id: dict[str, list[dict[str, Any]]] = entities["oppsByTrackId"]
    opps_by_platform: dict[str, list[dict[str, Any]]] = entities["oppsByPlatform"]

    def _resolve_track_for_category(cat_name: str) -> dict[str, Any] | None:
        if cat_name in tracks_by_name:
            return tracks_by_name[cat_name]
        mapped = _CATEGORY_TO_TRACK_NAME.get(cat_name)
        if mapped and mapped in tracks_by_name:
            return tracks_by_name[mapped]
        return None

    def _find_experiment_for_platform(pid: str | None) -> dict[str, Any] | None:
        if not pid:
            return None
        for e in merged_experiments:
            if e.get("platform") == pid:
                return e
        return None

    # Layer 2: 增长诊断（带显式时间窗口字段、样本量、来源与触发规则）
    growing_plats = [r for r in plat_rows if r["medianTrendPct"] is not None and r["medianTrendPct"] >= 8.0]
    declining_plats = [r for r in plat_rows if r["medianTrendPct"] is not None and r["medianTrendPct"] <= -8.0]
    missing_data_plats = [r for r in plat_rows if r["trendLabel"] == "待补数据"]

    platform_momentum: list[dict[str, Any]] = []
    for r in growing_plats:
        platform_momentum.append({
            "platform": r["platform"],
            "name": r["name"],
            "tone": "done",
            "windowType": "rolling_14d",
            "windowLabel": "近14天",
            "sampleSize": r["count14d"],
            "metricSource": "dashboard_items (14d vs 28d 中位)",
            "triggerRule": "14 天中位播/读较 28 天中位上升 ≥ +8% 且 14 天样本 ≥ 3",
            "summary": f"{r['name']}近 14 天中位播/读 {int(r['medianViews14d'] or 0):,}，较 28 天中位（{int(r['medianViews28d'] or 0):,}）上升 +{r['medianTrendPct']}%。",
        })
    for r in declining_plats:
        platform_momentum.append({
            "platform": r["platform"],
            "name": r["name"],
            "tone": "danger",
            "windowType": "rolling_14d",
            "windowLabel": "近14天",
            "sampleSize": r["count14d"],
            "metricSource": "dashboard_items (14d vs 28d 中位)",
            "triggerRule": "14 天中位播/读较 28 天中位下滑 ≤ -8% 且 14 天样本 ≥ 3",
            "summary": f"{r['name']}近 14 天中位播/读 {int(r['medianViews14d'] or 0):,}，较 28 天中位（{int(r['medianViews28d'] or 0):,}）回落 {r['medianTrendPct']}%，需检查近期选题与前 2 秒留存。",
        })
    for r in missing_data_plats:
        platform_momentum.append({
            "platform": r["platform"],
            "name": r["name"],
            "tone": "warn",
            "windowType": "rolling_14d",
            "windowLabel": "近14天",
            "sampleSize": r["count14d"],
            "metricSource": "dashboard_items (14d)",
            "triggerRule": "近 14 天已发布但播放/阅读量为 0",
            "summary": f"{r['name']}近 14 天已记录 {r['count14d']} 篇但播放/阅读均为 0，需先补录或同步创作者后台数据后再做增长归因。",
        })
    if not platform_momentum:
        platform_momentum.append({
            "platform": "all",
            "name": "全平台",
            "tone": "hold",
            "windowType": "rolling_14d",
            "windowLabel": "近14天",
            "sampleSize": ns_posts,
            "metricSource": "dashboard_items (14d vs 28d 中位)",
            "triggerRule": "无平台触发 ±8% 显著涨跌阈值",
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
            "windowType": "all_time",
            "windowLabel": "全量历史",
            "sampleSize": int(best_cat.get("count") or 0),
            "metricSource": "dashboard_categories (全量历史)",
            "triggerRule": "全量历史分类效率排名第 1（优先按每千播涨粉，其次综合互动分）",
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
                "windowType": "all_time",
                "windowLabel": "全量历史",
                "sampleSize": int(wc.get("count") or 0),
                "metricSource": "dashboard_categories (全量历史)",
                "triggerRule": "每千播涨粉 ≤ 0.1 或平均综合互动分 < 25",
                "summary": f"「{wc['name']}」（{wc['count']} 条）{w_metric}，投入产出比偏低。",
            })

    sc_raw = latest_audit.get("scorerCalibration") or {}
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

    # Layer 3: 策略调整（兼容旧 strategyActions + 新增五段式可追溯 strategyCards）
    gs = growth_stats or {}
    increase_actions: list[str] = []
    reduce_actions: list[str] = []
    test_actions: list[str] = []
    strategy_cards: list[dict[str, Any]] = []

    # Card A (Increase): 优势赛道倾斜
    if cats:
        top_c = cats[0]
        top_cnt = int(top_c.get("count") or 0)
        linked_t = _resolve_track_for_category(top_c["name"])
        opp_cnt = len(opps_by_track_id.get(linked_t["trackId"], [])) if linked_t else 0
        track_plat_hint = {
            "开源工具": "douyin",
            "深度热点": "wechat_mp",
            "AI 热点": "wechat_mp",
            "科普百科": "wechat_channels",
            "知识纪录片": "wechat_channels",
        }.get(top_c["name"])
        linked_exp = _find_experiment_for_platform(track_plat_hint)
        exp_src = linked_exp["experimentSource"] if linked_exp else "none"
        metric_desc = (
            f"每千播涨粉 {top_c['followersPer1kViews']}"
            if top_c.get("followersPer1kViews") is not None
            else f"平均互动分 {top_c.get('avgWeightedScore', 0)}"
        )
        increase_actions.append(f"继续倾斜「{top_c['name']}」产能（实测{metric_desc}，{top_cnt} 条样本）。")
        strategy_cards.append({
            "id": f"strat-inc-track-{top_c['name']}",
            "actionType": "increase",
            "actionTypeLabel": "▲ 增加产能",
            "title": f"增加「{top_c['name']}」赛道产能",
            "status": "active" if opp_cnt > 0 else "pending_action",
            "statusLabel": "可执行（有达标机会）" if opp_cnt > 0 else "待储备机会",
            "tone": "done",
            "finding": f"「{top_c['name']}」在全量历史表现中转化效率排名第 1（{metric_desc}）。",
            "evidence": {
                "summary": f"全量历史样本 {top_cnt} 条，{metric_desc}"
                + (f"，当前有效机会 {opp_cnt} 条" if linked_t else "，暂未绑定 Growth OS 赛道"),
                "windowType": "all_time",
                "windowLabel": "全量历史",
                "sampleSize": top_cnt,
                "metricSource": "dashboard_categories (全量历史)" + (" + growth.sqlite3" if linked_t else ""),
                "triggerRule": "分类转化效率排名第 1（优先每千播涨粉，其次综合互动分）",
            },
            "recommendation": (
                f"优先消化该赛道 {opp_cnt} 条有效机会，在对应平台日上限内保持稳定高质供给。"
                if opp_cnt > 0
                else f"在「热点与观点」优先筛选「{top_c['name']}」高分机会，控制每日生产投入不超上限。"
            ),
            "expectation": "提升单位内容产能带来的有效涨粉与高互动占比。",
            "verification": {
                "windowLabel": "未来 14 天观察期",
                "statusLabel": linked_exp["stageLabel"] if linked_exp else "待绑定对照实验",
                "criteria": f"追踪未来 14 天「{top_c['name']}」中位播/读与千播涨粉是否维持在平台均值之上。",
            },
            "linkedTrack": linked_t,
            "linkedOpportunityCount": opp_cnt,
            "linkedExperiment": linked_exp,
            "experimentSource": exp_src,
            "platform": track_plat_hint,
            "platformName": plat_name_map.get(track_plat_hint, "") if track_plat_hint else None,
            "categoryName": top_c["name"],
            "ctaActions": [
                {"kind": "filter_works", "label": f"查看「{top_c['name']}」作品", "category": top_c["name"]},
                {"kind": "open_categories", "label": "查看分类效率"},
            ],
        })

    # Card B (Increase): 14天上升平台保持供给
    for r in growing_plats[:1]:
        pid = r["platform"]
        opp_cnt = len(opps_by_platform.get(pid, []))
        linked_exp = _find_experiment_for_platform(pid)
        exp_src = linked_exp["experimentSource"] if linked_exp else "none"
        increase_actions.append(f"{r['name']}近 14 天中位上升 +{r['medianTrendPct']}%，在日上限内保持稳定高质供给。")
        strategy_cards.append({
            "id": f"strat-inc-plat-{pid}",
            "actionType": "increase",
            "actionTypeLabel": "▲ 增加产能",
            "title": f"保持{r['name']}高质稳定供给",
            "status": "active",
            "statusLabel": "顺势放量",
            "tone": "done",
            "finding": f"{r['name']}近 14 天中位播/读较 28 天中位上升 +{r['medianTrendPct']}%，近期分发势能向好。",
            "evidence": {
                "summary": f"近 14 天 {r['count14d']} 条中位 {int(r['medianViews14d'] or 0):,}，高于 28 天中位 {int(r['medianViews28d'] or 0):,}；有效机会 {opp_cnt} 条。",
                "windowType": "rolling_14d",
                "windowLabel": "近14天",
                "sampleSize": r["count14d"],
                "metricSource": "dashboard_items (14d vs 28d 中位)",
                "triggerRule": "14 天中位播/读较 28 天中位上升 ≥ +8% 且样本 ≥ 3",
            },
            "recommendation": f"在{r['name']}每日硬上限内优先发布高评分机会，不盲目突破上限。",
            "expectation": f"延续{r['name']}近 14 天中位播/读上行趋势，争取提升 ≥5× 爆款命中率。",
            "verification": {
                "windowLabel": "连续 14 天滚动对比",
                "statusLabel": linked_exp["stageLabel"] if linked_exp else "观察中",
                "criteria": f"下周复核{r['name']} 14 天中位播/读是否保持正向增幅。",
            },
            "linkedTrack": None,
            "linkedOpportunityCount": opp_cnt,
            "linkedExperiment": linked_exp,
            "experimentSource": exp_src,
            "platform": pid,
            "platformName": r["name"],
            "categoryName": None,
            "ctaActions": [
                {"kind": "filter_works", "label": f"查看{r['name']}作品", "platform": pid},
                {"kind": "open_today_control", "label": "查看今日决策", "platform": pid},
            ],
        })

    if not increase_actions:
        increase_actions.append("优先复用近 14 天达到 5× 平台中位线的爆款结构，避免分散试错。")

    # Card C (Reduce): 抖音 2 秒跳出率红线
    dy_gs = gs.get("douyin") or {}
    if dy_gs.get("medianBounce") is not None and float(dy_gs["medianBounce"]) > 30.0:
        dy_items_with_bounce = sum(
            1 for x in all_items if x.get("platform") == "douyin" and x.get("twoSecBounce") is not None
        )
        dy_opp_cnt = len(opps_by_platform.get("douyin", []))
        dy_exp = _find_experiment_for_platform("douyin")
        reduce_actions.append(
            f"压降抖音前 2 秒铺垫镜头（当前中位 2 秒跳出率 {dy_gs['medianBounce']}% > 30% 红线），首帧直接出结果。"
        )
        strategy_cards.append({
            "id": "strat-red-douyin-bounce",
            "actionType": "reduce",
            "actionTypeLabel": "▼ 减少止损",
            "title": "压降抖音前 2 秒铺垫与跳出率",
            "status": "pending_action",
            "statusLabel": "待优化首帧",
            "tone": "danger",
            "finding": f"抖音历史作品中位 2 秒跳出率达 {dy_gs['medianBounce']}%，高于 30% 留存红线。",
            "evidence": {
                "summary": f"全量历史带跳出率样本 {dy_items_with_bounce} 条，中位 2 秒跳出率 {dy_gs['medianBounce']}%（红线 30%）。",
                "windowType": "all_time",
                "windowLabel": "全量历史",
                "sampleSize": dy_items_with_bounce,
                "metricSource": "dashboard_items (抖音全量留存字段)",
                "triggerRule": "抖音中位 2 秒跳出率 > 30.0% 红线",
            },
            "recommendation": "删除前 2 秒自我介绍与背景铺垫，首帧直接展示工具对比结果或核心结论。",
            "expectation": "将新发抖音作品 2 秒跳出率压回 30% 以下，改善 5 秒完播与二次推流。",
            "verification": {
                "windowLabel": "新发 5 条抖音作品",
                "statusLabel": dy_exp["stageLabel"] if dy_exp else "待跟踪新发样本",
                "criteria": "连续 5 条新发抖音作品 2 秒跳出率中位数降至 ≤30%。",
            },
            "linkedTrack": tracks_by_name.get("开源工具"),
            "linkedOpportunityCount": dy_opp_cnt,
            "linkedExperiment": dy_exp,
            "experimentSource": dy_exp["experimentSource"] if dy_exp else "none",
            "platform": "douyin",
            "platformName": "抖音",
            "categoryName": None,
            "ctaActions": [
                {"kind": "filter_works", "label": "查看抖音作品", "platform": "douyin"},
            ],
        })

    # Card D (Reduce): 14天回落平台止损
    for r in declining_plats[:1]:
        pid = r["platform"]
        opp_cnt = len(opps_by_platform.get(pid, []))
        linked_exp = _find_experiment_for_platform(pid)
        reduce_actions.append(f"{r['name']}近 14 天中位回落 {r['medianTrendPct']}%，不盲目加量，先复盘低播作品共性。")
        strategy_cards.append({
            "id": f"strat-red-plat-{pid}",
            "actionType": "reduce",
            "actionTypeLabel": "▼ 减少止损",
            "title": f"控制{r['name']}低把握发布并复盘回落",
            "status": "observing",
            "statusLabel": "回落止损中",
            "tone": "danger",
            "finding": f"{r['name']}近 14 天中位播/读较 28 天中位回落 {r['medianTrendPct']}%。",
            "evidence": {
                "summary": f"近 14 天 {r['count14d']} 条中位 {int(r['medianViews14d'] or 0):,}，低于 28 天中位 {int(r['medianViews28d'] or 0):,}。",
                "windowType": "rolling_14d",
                "windowLabel": "近14天",
                "sampleSize": r["count14d"],
                "metricSource": "dashboard_items (14d vs 28d 中位)",
                "triggerRule": "14 天中位播/读较 28 天中位下滑 ≤ -8% 且样本 ≥ 3",
            },
            "recommendation": f"暂停{r['name']}低把握凑更，仅保留达标高分机会，并复盘近 14 天低播作品的开头与封面。",
            "expectation": f"止住{r['name']}中位播/读继续下滑，避免低质量供给消耗账号权重。",
            "verification": {
                "windowLabel": "未来 14 天观察期",
                "statusLabel": linked_exp["stageLabel"] if linked_exp else "观察中",
                "criteria": f"下个 14 天窗口中位播/读企稳或回升至 28 天中位线以上。",
            },
            "linkedTrack": None,
            "linkedOpportunityCount": opp_cnt,
            "linkedExperiment": linked_exp,
            "experimentSource": linked_exp["experimentSource"] if linked_exp else "none",
            "platform": pid,
            "platformName": r["name"],
            "categoryName": None,
            "ctaActions": [
                {"kind": "filter_works", "label": f"复盘{r['name']}作品", "platform": pid},
                {"kind": "open_today_control", "label": "查看今日决策", "platform": pid},
            ],
        })

    # Card E (Reduce): 低效分类止损
    for wc in [c for c in cats[1:] if float(c.get("avgWeightedScore") or 0) < 25.0][:1]:
        wc_cnt = int(wc.get("count") or 0)
        linked_t = _resolve_track_for_category(wc["name"])
        opp_cnt = len(opps_by_track_id.get(linked_t["trackId"], [])) if linked_t else 0
        reduce_actions.append(
            f"减少「{wc['name']}」低效供给（{wc_cnt} 条均互动分仅 {wc.get('avgWeightedScore', 0)}），避免稀释账号权重。"
        )
        strategy_cards.append({
            "id": f"strat-red-track-{wc['name']}",
            "actionType": "reduce",
            "actionTypeLabel": "▼ 减少止损",
            "title": f"减少「{wc['name']}」低效供给",
            "status": "observing",
            "statusLabel": "降频观察",
            "tone": "warn",
            "finding": f"「{wc['name']}」全量历史平均综合互动分仅 {wc.get('avgWeightedScore', 0)}，投入产出比偏低。",
            "evidence": {
                "summary": f"全量历史样本 {wc_cnt} 条，平均综合互动分 {wc.get('avgWeightedScore', 0)}（低于 25 分门槛）。",
                "windowType": "all_time",
                "windowLabel": "全量历史",
                "sampleSize": wc_cnt,
                "metricSource": "dashboard_categories (全量历史)",
                "triggerRule": "分类平均综合互动分 < 25.0",
            },
            "recommendation": f"下调「{wc['name']}」选题优先级，仅保留强痛点或强反差切口，把产能转向高转化赛道。",
            "expectation": "降低低互动作品占比，集中资源到高涨粉赛道。",
            "verification": {
                "windowLabel": "未来 14 天观察期",
                "statusLabel": "降频执行中",
                "criteria": f"「{wc['name']}」新发条数占比下降，全账号平均互动分回升。",
            },
            "linkedTrack": linked_t,
            "linkedOpportunityCount": opp_cnt,
            "linkedExperiment": None,
            "experimentSource": "none",
            "platform": None,
            "platformName": None,
            "categoryName": wc["name"],
            "ctaActions": [
                {"kind": "filter_works", "label": f"查看「{wc['name']}」作品", "category": wc["name"]},
                {"kind": "open_categories", "label": "查看分类对比"},
            ],
        })

    if not reduce_actions:
        reduce_actions.append("停止无明确机会信号的凑更发布，低把握时保持零发观望。")

    # Card F (Test): 双源合并后的周批次实验卡（SQLite 优先，diagnosis_snapshot 只读兼容）
    for exp in merged_experiments[:3]:
        ep_pid = exp["platform"]
        ep_name = plat_name_map.get(ep_pid, ep_pid or "全平台")
        treat_cnt = exp["treatmentCount"]
        ctrl_cnt = exp["controlCount"]
        min_arm = exp["minSamplePerArm"]
        need_more = treat_cnt < min_arm or ctrl_cnt < min_arm
        if need_more:
            hint = f"当前实验组 {treat_cnt} / 对照组 {ctrl_cnt}，需补齐每组至 ≥{min_arm} 条后再下结论"
        else:
            hint = exp["stageLabel"]
        test_actions.append(f"[{ep_name}] {exp['name']}：{hint}。")

        opp_cnt = len(opps_by_platform.get(ep_pid, [])) if ep_pid else 0
        plat_track_hint = {
            "douyin": "开源工具",
            "wechat_channels": "知识纪录片",
            "wechat_mp": "AI 热点",
        }.get(ep_pid)
        linked_t = tracks_by_name.get(plat_track_hint) if plat_track_hint else None
        strategy_cards.append({
            "id": f"strat-test-{exp['experimentId']}",
            "actionType": "test",
            "actionTypeLabel": "◎ 实验验证",
            "title": f"[{ep_name}] {exp['name']}",
            "status": "needs_sample" if need_more else "observing",
            "statusLabel": "样本待补齐" if need_more else "待结项验证",
            "tone": "warn" if need_more else "done",
            "finding": f"单变量实验「{exp['name']}」正在{ep_name}运行，目前实验组 {treat_cnt} 条、对照组 {ctrl_cnt} 条。",
            "evidence": {
                "summary": f"来源：{exp['sourceLabel']}；累计样本 {treat_cnt + ctrl_cnt} 条（门槛：每组 ≥{min_arm} 条）。",
                "windowType": "rolling_14d",
                "windowLabel": "近14天",
                "sampleSize": treat_cnt + ctrl_cnt,
                "metricSource": (
                    "growth.sqlite3 (experiments)"
                    if exp["experimentSource"] == "sqlite"
                    else "daily_diagnosis.json (diagnosis_snapshot)"
                ),
                "triggerRule": f"进行中实验且双臂样本门槛 n ≥ {min_arm}（胜出需 ≥{cal_gate.get('winRatioVsControl', 1.3)}×）",
            },
            "recommendation": (
                f"优先补齐对照组（当前 {ctrl_cnt}/{min_arm}）与实验组（当前 {treat_cnt}/{min_arm}）样本，期间不提前下结论或改权重。"
                if need_more
                else "双臂样本已达门槛，可复核核心指标比值是否达到 1.3× 并决定是否固化为常规策略。"
            ),
            "expectation": "用真实对照数据验证单一内容变量是否带来可复用的增长收益。",
            "verification": {
                "windowLabel": f"每组满 {min_arm} 条后结项",
                "statusLabel": exp["stageLabel"],
                "criteria": f"实验组核心指标 ≥ 对照组 {cal_gate.get('winRatioVsControl', 1.3)}× 且双臂各 ≥{min_arm} 条。",
            },
            "linkedTrack": linked_t,
            "linkedOpportunityCount": opp_cnt,
            "linkedExperiment": exp,
            "experimentSource": exp["experimentSource"],
            "platform": ep_pid or None,
            "platformName": ep_name,
            "categoryName": None,
            "ctaActions": (
                [{"kind": "filter_works", "label": f"查看{ep_name}作品", "platform": ep_pid}]
                if ep_pid
                else [{"kind": "open_today_control", "label": "回到今日决策"}]
            ),
        })

    if not test_actions:
        test_actions.append("当前无进行中周批次实验，可在 Growth OS 发起单变量对照实验（每组 ≥5 条）。")

    data_health = entities["dataHealth"]
    diag_badges: list[str] = []
    if data_health.get("sqliteStatus") != "ok":
        diag_badges.append(f"SQLite 异常 ({data_health['sqliteStatus']})")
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
        "dataHealth": data_health,
        "businessMetrics": {
            **north_star,
            "totalFollowers14d": ns_followers_sum if ns_has_followers else None,
            "totalInteractions14d": ns_interactions,
            "activeExperimentCount": len(merged_experiments),
            "sqliteExperimentCount": entities["sqliteExperimentCount"],
            "snapshotExperimentCount": entities["snapshotExperimentCount"],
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
        "strategyCards": strategy_cards,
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

