"""多平台实时连接器、统一作品归集、指标诊断与通用导入模块。"""

from __future__ import annotations

from .store import *  # noqa: F401,F403
from .store import (
    _DASH_LOCK,
    _load_manual_account_unlocked,
    _load_manual_store_unlocked,
    _load_registry_unlocked,
    _median_or_none,
    _merged_account,
    _normalize_category,
    _now_str,
    _resolve_douyin_cli,
    _run_douyin_cli_json,
    _safe_int,
    _safe_num,
    _save_manual_store_unlocked,
    _save_registry_unlocked,
    _save_snapshot_unlocked,
    _today_str,
    _ts_cmp_key,
    _ts_to_str,
)


# ---------------------------------------------------------------------------
# Connectors: Douyin Open CLI / WeChat MP API / Local Workspace Merge
# ---------------------------------------------------------------------------

def _sync_douyin_live() -> dict[str, Any]:
    """只读拉取抖音开放平台 CLI 作品列表，绝不执行写操作。"""
    cli_bin = _resolve_douyin_cli()
    if not cli_bin:
        return {
            "ok": False,
            "status": "not_installed",
            "message": "未检测到 douyin-open-cli，当前展示本地剧集记录与历史快照",
            "items": [],
            "missingFields": ["views", "followersGain", "completionRate", "retentionCurve", "audience"],
        }

    collected: list[dict[str, Any]] = []
    max_time = 0
    remaining = 50
    try:
        while remaining > 0:
            batch = min(30, remaining)
            cmd = ["video", "list", "--count", str(batch)]
            if max_time > 0:
                cmd.extend(["--max-time", str(max_time)])
            rc, parsed, stderr = _run_douyin_cli_json(cmd, timeout=25)
            if rc != 0 or not parsed.get("ok"):
                err = parsed.get("error") if isinstance(parsed.get("error"), dict) else {}
                msg = err.get("message") or stderr or "抖音 CLI 返回失败（可能登录已过期，请重新扫码）"
                return {
                    "ok": False,
                    "status": "auth_required" if "auth" in msg.lower() or "login" in msg.lower() or "token" in msg.lower() else "error",
                    "message": msg,
                    "items": [],
                    "missingFields": ["views", "followersGain", "completionRate", "retentionCurve", "audience"],
                }
            inner = (parsed.get("data") or {}).get("data") or {}
            aweme_list = inner.get("AwemeList") or []
            if not aweme_list:
                break
            collected.extend(aweme_list)
            remaining -= len(aweme_list)
            has_more = bool(inner.get("HasMore"))
            cursor = int(inner.get("Cursor") or 0)
            if not has_more or cursor <= 0 or (max_time > 0 and cursor >= max_time):
                break
            max_time = cursor
    except Exception as exc:
        return {
            "ok": False,
            "status": "error",
            "message": f"调用 douyin-open-cli 异常: {exc}",
            "items": [],
            "missingFields": ["views", "followersGain", "completionRate", "retentionCurve", "audience"],
        }

    items: list[dict[str, Any]] = []
    for raw in collected:
        info = raw.get("ItemInfo") or {}
        base = info.get("BaseInfo") or {}
        stats = info.get("StatisticsInfo") or {}
        share = info.get("ShareInfo") or {}
        vid = str(base.get("Id") or "").strip()
        if not vid:
            continue
        desc = (base.get("Desc") or "").strip()
        title = (base.get("ItemTitle") or "").strip().replace("\n", " ")
        if not title:
            title = (desc.splitlines()[0] if desc else "")[:48] or f"抖音作品 {vid[-6:]}"
        create_ts = int(base.get("CreateTime") or 0)
        published_at = datetime.fromtimestamp(create_ts).strftime("%Y-%m-%d %H:%M") if create_ts > 0 else ""
        published_date = datetime.fromtimestamp(create_ts).strftime("%Y-%m-%d") if create_ts > 0 else ""
        cover_url = ""
        video_info = info.get("VideoInfo") or {}
        if isinstance(video_info, dict):
            cov = video_info.get("Cover") or video_info.get("OriginCover") or {}
            if isinstance(cov, dict):
                urls = cov.get("UrlList") or []
                if urls:
                    cover_url = str(urls[0])
            elif isinstance(cov, str):
                cover_url = cov

        items.append({
            "id": f"dy_{vid}",
            "externalId": vid,
            "platform": "douyin",
            "title": title,
            "desc": desc,
            "publishedAt": published_at,
            "publishedDate": published_date,
            "url": str(share.get("Url") or ""),
            "coverUrl": cover_url,
            "views": _safe_int(stats.get("PlayCount") or stats.get("PlayCountI64")),
            "likes": _safe_int(stats.get("DiggCountI64")),
            "collects": _safe_int(stats.get("CollectCount")),
            "comments": _safe_int(stats.get("CommentCountI64")),
            "shares": _safe_int(stats.get("ShareCountI64")),
            "followersGain": None,
            "completionRate": None,
            "fiveSecRate": None,
            "twoSecBounce": None,
            "source": "douyin_open_cli",
        })

    return {
        "ok": True,
        "status": "ok",
        "message": f"已通过 douyin-open-cli 实时拉取 {len(items)} 条抖音作品互动数据",
        "items": items,
        "missingFields": ["播放量(个人CLI未开放)", "涨粉数", "完播率/留存曲线", "观众画像"],
    }


def _http_json(url: str, body: dict[str, Any] | None = None, timeout: int = 10) -> dict[str, Any]:
    if body is not None:
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=raw, headers={"Content-Type": "application/json"}, method="POST")
    else:
        req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _sync_wechat_mp_live() -> dict[str, Any]:
    """只读尝试对接微信公众号官方数据统计 API（datacube），未认证账号则平滑降级并说明原因。"""
    try:
        from mp import pipeline as mp_pipe
        env, _ = mp_pipe.resolve_mp_env()
    except Exception as exc:
        return {
            "ok": False,
            "status": "error",
            "message": f"读取公众号配置失败: {exc}",
            "account": {},
            "items": [],
            "missingFields": ["官方 datacube 数据"],
        }

    appid = (env.get("WECHAT_APPID") or "").strip()
    secret = (env.get("WECHAT_SECRET") or "").strip()
    if not appid or not secret:
        return {
            "ok": False,
            "status": "not_configured",
            "message": "未配置 config/mp/.env 中的 WECHAT_APPID / WECHAT_SECRET，当前展示本地文章数据",
            "account": {},
            "items": [],
            "missingFields": ["粉丝统计", "官方图文每日阅读"],
        }

    try:
        tok_resp = _http_json(
            f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={appid}&secret={secret}",
            timeout=10,
        )
        token = tok_resp.get("access_token")
        if not token:
            errcode = tok_resp.get("errcode")
            errmsg = tok_resp.get("errmsg") or "获取 access_token 失败"
            return {
                "ok": False,
                "status": "auth_required",
                "message": f"微信接口返回 [{errcode}] {errmsg}（请检查 IP 白名单或密钥），当前展示本地文章数据",
                "account": {},
                "items": [],
                "missingFields": ["官方粉丝统计", "官方图文阅读"],
            }

        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
        account_stats: dict[str, Any] = {}
        api_notes: list[str] = []
        missing: list[str] = []

        # 1. 累计粉丝 & 昨日新增粉丝
        uc = _http_json(
            f"https://api.weixin.qq.com/datacube/getusercumulate?access_token={token}",
            {"begin_date": week_ago, "end_date": yesterday},
            timeout=10,
        )
        if uc.get("list"):
            latest_uc = uc["list"][-1]
            account_stats["totalFollowers"] = _safe_int(latest_uc.get("cumulate_user"))
        elif uc.get("errcode"):
            api_notes.append(f"粉丝接口[{uc.get('errcode')}]")
            missing.append("累计粉丝(接口未授权)")

        us = _http_json(
            f"https://api.weixin.qq.com/datacube/getusersummary?access_token={token}",
            {"begin_date": yesterday, "end_date": yesterday},
            timeout=10,
        )
        if us.get("list") is not None and not us.get("errcode"):
            new_u = sum(int(x.get("new_user") or 0) for x in us["list"])
            cancel_u = sum(int(x.get("cancel_user") or 0) for x in us["list"])
            account_stats["yesterdayFollowers"] = new_u - cancel_u
        elif us.get("errcode"):
            missing.append("昨日涨粉(接口未授权)")

        # 2. 图文每日阅读统计
        art_sum = _http_json(
            f"https://api.weixin.qq.com/datacube/getarticlesummary?access_token={token}",
            {"begin_date": yesterday, "end_date": yesterday},
            timeout=10,
        )
        live_items: list[dict[str, Any]] = []
        if art_sum.get("list"):
            for row in art_sum["list"]:
                mid = str(row.get("msgid") or row.get("title") or "").strip()
                if not mid:
                    continue
                live_items.append({
                    "id": f"mp_{mid}",
                    "externalId": mid,
                    "platform": "wechat_mp",
                    "title": str(row.get("title") or mid),
                    "publishedDate": str(row.get("ref_date") or yesterday),
                    "publishedAt": str(row.get("ref_date") or yesterday),
                    "views": _safe_int(row.get("int_page_read_count")),
                    "shares": _safe_int(row.get("share_count")),
                    "collects": _safe_int(row.get("add_to_fav_count")),
                    "likes": _safe_int(row.get("like_num")),
                    "source": "wechat_mp_api",
                })
        elif art_sum.get("errcode"):
            api_notes.append(f"图文接口[{art_sum.get('errcode')}]")
            missing.append("官方图文阅读(个人未认证号需手动导入或录入)")

        if api_notes and not live_items and not account_stats:
            return {
                "ok": False,
                "status": "limited",
                "message": f"已连上微信 token，但数据统计接口受限（{'、'.join(api_notes)}，个人订阅号未开通 datacube 权限），已融合本地公众号文章与流量主数据",
                "account": account_stats,
                "items": live_items,
                "missingFields": missing,
            }

        return {
            "ok": True,
            "status": "ok",
            "message": f"已同步公众号官方接口（{len(live_items)} 篇图文）并融合本地文章数据",
            "account": account_stats,
            "items": live_items,
            "missingFields": missing,
        }
    except urllib.error.URLError as exc:
        return {
            "ok": False,
            "status": "network_error",
            "message": f"连接微信 API 失败: {exc.reason}",
            "account": {},
            "items": [],
            "missingFields": ["官方接口数据"],
        }
    except Exception as exc:
        return {
            "ok": False,
            "status": "error",
            "message": f"同步公众号接口异常: {exc}",
            "account": {},
            "items": [],
            "missingFields": ["官方接口数据"],
        }


# ---------------------------------------------------------------------------
# Unified Item Assembly (Merges Live Sync + Local Workspace + Manual/Ingest)
# ---------------------------------------------------------------------------

def _norm_match_text(text: str) -> str:
    s = re.sub(r"#\S+", "", text or "")
    return re.sub(r"[\s\W_]+", "", s.lower())


def _match_episode_for_douyin(title: str, episodes: list[dict[str, Any]]) -> dict[str, Any] | None:
    t_low = _norm_match_text(title)
    if not t_low:
        return None
    for ep in episodes:
        et = _norm_match_text(str(ep.get("title") or ""))
        slug = re.sub(r"[\s\W_]+", "", str(ep.get("dirSlug") or "").lower())
        if not et:
            continue
        if et == t_low or (len(et) >= 6 and len(t_low) >= 6 and (et[:10] in t_low or t_low[:10] in et)):
            return ep
        if slug and len(slug) >= 5 and slug in t_low:
            return ep
    return None


def _match_article_for_mp(title: str, articles: list[dict[str, Any]]) -> dict[str, Any] | None:
    t_low = _norm_match_text(title)
    if not t_low:
        return None
    for art in articles:
        at = _norm_match_text(str(art.get("title") or ""))
        if not at:
            continue
        if at == t_low or (len(at) >= 6 and len(t_low) >= 6 and (at[:10] in t_low or t_low[:10] in at)):
            return art
    return None


def _is_unpublished_live_item(raw: dict[str, Any], now_bjt_cutoff: str) -> bool:
    """兜底拦截任何平台 liveCache 中混入的定时待发/草稿/审核中/未来时间条目。"""
    if any(bool(raw.get(k)) for k in ("isScheduled", "isTiming", "isDraft", "isDeleted", "isPrivate")):
        return True
    st_desc = str(raw.get("statusDesc") or raw.get("status") or "").strip()
    if st_desc and re.search(r"定时|待发|将于|草稿|审核中|未通过|已撤回|已删除|仅自己可见", st_desc):
        return True
    pub_at = str(raw.get("publishedAt") or "").strip()
    if len(pub_at) >= 16 and pub_at[4] == "-" and pub_at[10] == " " and pub_at[:16] > now_bjt_cutoff:
        return True
    return False


def _collect_unified_items(
    ws_meta: dict[str, Any],
    episodes: list[dict[str, Any]],
    articles: list[dict[str, Any]],
    live_cache: dict[str, Any],
    manual_store: dict[str, dict[str, dict[str, Any]]],
) -> list[dict[str, Any]]:
    """合并四平台内置数据源 + 自定义平台导入数据为统一结构。"""
    unified: dict[tuple[str, str], dict[str, Any]] = {}
    now_bjt_cutoff = (datetime.now(BJT_TZ) + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M")

    def _upsert(platform: str, item_id: str, patch: dict[str, Any], *, fill_missing_only: bool = False) -> None:
        key = (platform, item_id)
        cur = unified.get(key)
        if cur is None:
            cur = {
                "id": item_id,
                "platform": platform,
                "title": "",
                "slug": "",
                "linkType": "",
                "category": "其他",
                "publishedAt": "",
                "publishedDate": "",
                "coverUrl": None,
                "url": "",
                "views": None,
                "likes": None,
                "collects": None,
                "comments": None,
                "shares": None,
                "followersGain": None,
                "completionRate": None,
                "fiveSecRate": None,
                "twoSecBounce": None,
                "avgWatchSec": None,
                "coverCtr": None,
                "revenueYuan": None,
                "rpm": None,
                "recommend48h": None,
                "search7d": None,
                "trafficSources": [],
                "retentionCurve": [],
                "audience": {},
                "notes": "",
                "source": "local",
                "updatedAt": "",
            }
            unified[key] = cur
        for k, v in patch.items():
            if v is None or v == "" or v == []:
                continue
            if fill_missing_only and cur.get(k) not in (None, "", []):
                continue
            cur[k] = v

    # 1. Local episodes -> Douyin & WeChat Channels
    matched_ep_slugs_for_dy: set[str] = set()
    dy_cache = live_cache.get("douyin") or {}
    dy_live_items = dy_cache.get("items") or []
    dy_is_full_browser = dy_cache.get("mode") == "browser" and bool(dy_live_items)
    for raw in dy_live_items:
        if _is_unpublished_live_item(raw, now_bjt_cutoff):
            continue
        ep = _match_episode_for_douyin(raw.get("title", ""), episodes)
        item_id = str(raw.get("id") or "")
        patch = dict(raw)
        if not patch.get("updatedAt") and dy_cache.get("syncedAt"):
            patch["updatedAt"] = dy_cache["syncedAt"]
        if ep:
            matched_ep_slugs_for_dy.add(ep["dirSlug"])
            dm = ((ep.get("meta") or {}).get("metrics") or {}).get("douyin") or {}
            patch["slug"] = ep["dirSlug"]
            patch["linkType"] = "episode"
            patch["category"] = _normalize_category(ep.get("contentTrack"), raw.get("title", ""), ep.get("pipeline", ""))
            if (ep.get("render") or {}).get("coverUrl"):
                patch["coverUrl"] = ep["render"]["coverUrl"]
            if dm.get("views") is not None and patch.get("views") is None:
                patch["views"] = _safe_int(dm.get("views"))
            if dm.get("completionRate") is not None and patch.get("completionRate") is None:
                patch["completionRate"] = _safe_num(dm.get("completionRate"))
            if dm.get("fiveSecRate") is not None and patch.get("fiveSecRate") is None:
                patch["fiveSecRate"] = _safe_num(dm.get("fiveSecRate"))
            if dm.get("twoSecBounce") is not None and patch.get("twoSecBounce") is None:
                patch["twoSecBounce"] = _safe_num(dm.get("twoSecBounce"))
            if dm.get("likes") is not None and patch.get("likes") is None:
                patch["likes"] = _safe_int(dm.get("likes"))
            if dm.get("shares") is not None and patch.get("shares") is None:
                patch["shares"] = _safe_int(dm.get("shares"))
            if dm.get("comments") is not None and patch.get("comments") is None:
                patch["comments"] = _safe_int(dm.get("comments"))
        else:
            patch["category"] = _normalize_category("", raw.get("title", ""))
        _upsert("douyin", item_id, patch)

    matched_ep_slugs_for_wx: set[str] = set()
    wx_cache = live_cache.get("wechat_channels") or {}
    wx_live_items = wx_cache.get("items") or []
    wx_is_full_browser = wx_cache.get("mode") == "browser" and bool(wx_live_items)
    for raw in wx_live_items:
        if _is_unpublished_live_item(raw, now_bjt_cutoff):
            continue
        ep = _match_episode_for_douyin(raw.get("title", ""), episodes)
        patch = dict(raw)
        if not patch.get("updatedAt") and wx_cache.get("syncedAt"):
            patch["updatedAt"] = wx_cache["syncedAt"]
        if ep and ep["dirSlug"] not in matched_ep_slugs_for_wx:
            matched_ep_slugs_for_wx.add(ep["dirSlug"])
            item_id = f"wx_{ep['dirSlug']}"
            patch["id"] = item_id
            patch["slug"] = ep["dirSlug"]
            patch["linkType"] = "episode"
            patch["category"] = _normalize_category(ep.get("contentTrack"), raw.get("title", ""), ep.get("pipeline", ""))
            if (ep.get("render") or {}).get("coverUrl"):
                patch["coverUrl"] = ep["render"]["coverUrl"]
        else:
            item_id = str(raw.get("id") or "")
            patch["category"] = _normalize_category(ep.get("contentTrack") if ep else "", raw.get("title", ""), ep.get("pipeline", "") if ep else "")
        _upsert("wechat_channels", item_id, patch)

    for ep in episodes:
        slug = ep["dirSlug"]
        meta = ep.get("meta") or {}
        plats = meta.get("platforms") or {}
        metrics = meta.get("metrics") or {}
        cover_url = (ep.get("render") or {}).get("coverUrl")
        cat = _normalize_category(ep.get("contentTrack"), ep.get("title", ""), ep.get("pipeline", ""))

        # Douyin local fallback: when full creator browser sync succeeded, only keep local fallback if it has recorded metrics
        dm = metrics.get("douyin") or {}
        dp = plats.get("douyin") or {}
        has_dy_data = any(dm.get(k) is not None for k in ("views", "likes", "comments", "shares", "completionRate"))
        allow_dy_fallback = has_dy_data if dy_is_full_browser else ((bool(dp.get("published")) and not bool(dp.get("scheduled"))) or has_dy_data)
        if slug not in matched_ep_slugs_for_dy and allow_dy_fallback:
            pub_at = str(dp.get("publishedAt") or "")
            if not pub_at and (ep.get("render") or {}).get("finalMtime"):
                pub_at = _ts_to_str(ep["render"]["finalMtime"])
            _upsert("douyin", f"ep_{slug}", {
                "title": ep.get("title") or slug,
                "slug": slug,
                "linkType": "episode",
                "category": cat,
                "publishedAt": pub_at,
                "publishedDate": pub_at[:10] if len(pub_at) >= 10 else "",
                "coverUrl": cover_url,
                "url": str(dp.get("url") or ""),
                "views": _safe_int(dm.get("views")),
                "likes": _safe_int(dm.get("likes")),
                "comments": _safe_int(dm.get("comments")),
                "shares": _safe_int(dm.get("shares")),
                "completionRate": _safe_num(dm.get("completionRate")),
                "fiveSecRate": _safe_num(dm.get("fiveSecRate")),
                "twoSecBounce": _safe_num(dm.get("twoSecBounce")),
                "source": "workspace_local",
            })

        # WeChat Channels
        wm = metrics.get("wechat") or {}
        wp = plats.get("wechat") or {}
        has_wx_data = any(wm.get(k) is not None for k in ("views", "likes", "comments", "shares", "completionRate"))
        is_wx_primary = ep.get("primaryPlatform") == "wechat" or "wechat" in (ep.get("targetPlatforms") or [])
        allow_wx_fallback = has_wx_data if wx_is_full_browser else ((bool(wp.get("published")) and not bool(wp.get("scheduled"))) or has_wx_data or (is_wx_primary and (ep.get("render") or {}).get("outBucket") == "published" and not bool(wp.get("scheduled"))))
        if slug not in matched_ep_slugs_for_wx and allow_wx_fallback:
            pub_at = str(wp.get("publishedAt") or "")
            if not pub_at and (ep.get("render") or {}).get("finalMtime"):
                pub_at = _ts_to_str(ep["render"]["finalMtime"])
            _upsert("wechat_channels", f"wx_{slug}", {
                "title": ep.get("title") or slug,
                "slug": slug,
                "linkType": "episode",
                "category": cat,
                "publishedAt": pub_at,
                "publishedDate": pub_at[:10] if len(pub_at) >= 10 else "",
                "coverUrl": cover_url,
                "url": str(wp.get("url") or ""),
                "views": _safe_int(wm.get("views")),
                "likes": _safe_int(wm.get("likes")),
                "comments": _safe_int(wm.get("comments")),
                "shares": _safe_int(wm.get("shares")),
                "completionRate": _safe_num(wm.get("completionRate")),
                "fiveSecRate": _safe_num(wm.get("fiveSecRate")),
                "twoSecBounce": _safe_num(wm.get("twoSecBounce")),
                "source": "workspace_local",
            })

    # 2. WeChat Official Account: live backend articles first (matched to local articles), then published local fallback
    mp_cache = live_cache.get("wechat_mp") or {}
    mp_live_items = mp_cache.get("items") or []
    matched_art_slugs: set[str] = set()
    for raw in mp_live_items:
        if _is_unpublished_live_item(raw, now_bjt_cutoff):
            continue
        art = _match_article_for_mp(str(raw.get("title") or ""), articles)
        patch = dict(raw)
        if not patch.get("updatedAt") and mp_cache.get("syncedAt"):
            patch["updatedAt"] = mp_cache["syncedAt"]
        if art and art["slug"] not in matched_art_slugs:
            slug = art["slug"]
            matched_art_slugs.add(slug)
            item_id = f"mp_{slug}"
            am = ((art.get("meta") or {}).get("metrics") or {})
            patch["id"] = item_id
            patch["slug"] = slug
            patch["linkType"] = "article"
            patch["category"] = _normalize_category(art.get("track"), str(raw.get("title") or art.get("title") or ""))
            if (art.get("build") or {}).get("coverUrl"):
                patch["coverUrl"] = art["build"]["coverUrl"]
            for extra_k, src_k in (("revenueYuan", "revenueYuan"), ("rpm", "rpm"), ("search7d", "search7d"), ("collects", "collects48h")):
                if patch.get(extra_k) is None and am.get(src_k) is not None:
                    patch[extra_k] = _safe_num(am.get(src_k)) if extra_k in ("revenueYuan", "rpm") else _safe_int(am.get(src_k))
        else:
            item_id = str(raw.get("id") or "")
            patch["category"] = _normalize_category(art.get("track") if art else "", str(raw.get("title") or ""))
        _upsert("wechat_mp", item_id, patch)

    for art in articles:
        slug = art["slug"]
        if slug in matched_art_slugs:
            continue
        meta = art.get("meta") or {}
        am = meta.get("metrics") or {}
        art_status = str(meta.get("status") or "draft")
        views = _safe_int(am.get("views7d") if am.get("views7d") is not None else am.get("views48h"))
        has_mp_metrics = any(
            v is not None
            for v in (views, am.get("shares48h"), am.get("collects48h"), am.get("recommend48h"), am.get("revenueYuan"), am.get("rpm"))
        )
        # 未发布的本地草稿/未来排期不计入已发表数据大盘（保留在「明天发什么」排期视图中）
        if art_status != "published" and not has_mp_metrics:
            continue
        pub_at = str(meta.get("publishedAtBjt") or art.get("scheduleDateBjt") or "")
        _upsert("wechat_mp", f"mp_{slug}", {
            "title": art.get("title") or slug,
            "slug": slug,
            "linkType": "article",
            "category": _normalize_category(art.get("track"), art.get("title", "")),
            "publishedAt": pub_at,
            "publishedDate": pub_at[:10] if len(pub_at) >= 10 else "",
            "coverUrl": (art.get("build") or {}).get("coverUrl"),
            "url": str(art.get("sourceUrl") or ""),
            "views": views,
            "shares": _safe_int(am.get("shares48h")),
            "collects": _safe_int(am.get("collects48h")),
            "recommend48h": _safe_int(am.get("recommend48h")),
            "search7d": _safe_int(am.get("search7d")),
            "revenueYuan": _safe_num(am.get("revenueYuan")),
            "rpm": _safe_num(am.get("rpm")),
            "source": "workspace_local",
        })

    # 2b. Toutiao (头条号独立目录 toutiao_articles/，与公众号 articles/ 物理隔离)
    tt_articles = list_toutiao_articles_for_dashboard(ws_meta)
    tt_by_platform_id = {
        str((a.get("meta") or {}).get("platformItemId") or "").strip(): a
        for a in tt_articles
        if str((a.get("meta") or {}).get("platformItemId") or "").strip()
    }
    tt_cache = live_cache.get("toutiao") or {}
    tt_live_items = tt_cache.get("items") or []
    matched_tt_slugs: set[str] = set()
    for raw in tt_live_items:
        if _is_unpublished_live_item(raw, now_bjt_cutoff):
            continue
        is_wtt = (
            bool(raw.get("isGeneratedFromArticle"))
            or str(raw.get("contentType") or "").lower() == "weitoutiao"
            or str(raw.get("typeDesc") or "") == "微头条"
        )
        ext_id = str(raw.get("externalId") or "").strip()
        art = None if is_wtt else (tt_by_platform_id.get(ext_id) or _match_article_for_mp(str(raw.get("title") or ""), tt_articles))
        patch = dict(raw)
        patch["contentType"] = "weitoutiao" if is_wtt else (str(raw.get("contentType") or "article").strip() or "article")
        if not patch.get("updatedAt") and tt_cache.get("syncedAt"):
            patch["updatedAt"] = tt_cache["syncedAt"]
        if art and art["slug"] not in matched_tt_slugs:
            slug = art["slug"]
            matched_tt_slugs.add(slug)
            item_id = f"tt_{slug}"
            tm = ((art.get("meta") or {}).get("metrics") or {})
            patch["id"] = item_id
            patch["slug"] = slug
            patch["linkType"] = "toutiao"
            patch["category"] = _normalize_category(art.get("track"), str(raw.get("title") or art.get("title") or ""))
            if art.get("coverUrl"):
                patch["coverUrl"] = art["coverUrl"]
            for extra_k in ("coverCtr", "revenueYuan", "rpm"):
                if patch.get(extra_k) is None and tm.get(extra_k) is not None:
                    patch[extra_k] = _safe_num(tm.get(extra_k))
        else:
            item_id = str(raw.get("id") or "")
            patch["linkType"] = "toutiao"
            patch["category"] = _normalize_category(art.get("track") if art else "", str(raw.get("title") or ""))
        _upsert("toutiao", item_id, patch)

    for art in tt_articles:
        slug = art["slug"]
        if slug in matched_tt_slugs:
            continue
        meta = art.get("meta") or {}
        tm = meta.get("metrics") or {}
        tt_status = str(meta.get("status") or "draft")
        views = _safe_int(tm.get("views"))
        has_tt_metrics = any(
            v is not None
            for v in (views, tm.get("likes"), tm.get("comments"), tm.get("shares"), tm.get("collects"), tm.get("coverCtr"), tm.get("revenueYuan"), tm.get("rpm"))
        )
        # scheduled / draft / exported 未在线上确认发布前绝不进入已发布数据大盘
        if tt_status != "published" and not has_tt_metrics:
            continue
        pub_at = str(meta.get("publishedAtBjt") or art.get("scheduleDateBjt") or "")
        _upsert("toutiao", f"tt_{slug}", {
            "title": art.get("title") or slug,
            "slug": slug,
            "linkType": "toutiao",
            "contentType": str(meta.get("contentType") or "article"),
            "category": _normalize_category(art.get("track"), art.get("title", "")),
            "publishedAt": pub_at,
            "publishedDate": pub_at[:10] if len(pub_at) >= 10 else "",
            "coverUrl": art.get("coverUrl"),
            "views": views,
            "likes": _safe_int(tm.get("likes")),
            "collects": _safe_int(tm.get("collects")),
            "comments": _safe_int(tm.get("comments")),
            "shares": _safe_int(tm.get("shares")),
            "followersGain": _safe_int(tm.get("followersGain")),
            "coverCtr": _safe_num(tm.get("coverCtr")),
            "revenueYuan": _safe_num(tm.get("revenueYuan")),
            "rpm": _safe_num(tm.get("rpm")),
            "source": "workspace_local",
        })

    # 3. Manual / Ingested items (never overwrite fresher live-synced metrics with stale manual entries)
    live_sources = {"douyin_creator_browser", "wechat_mp_browser", "wechat_channels_browser", "toutiao_creator_browser", "wechat_mp_api", "douyin_open_cli"}
    for plat_id, items_map in (manual_store or {}).items():
        if not isinstance(items_map, dict):
            continue
        for item_id, rec in items_map.items():
            if not isinstance(rec, dict):
                continue
            patch = dict(rec)
            patch["platform"] = plat_id
            patch["id"] = item_id
            if patch.get("category"):
                patch["category"] = _normalize_category(patch["category"], str(patch.get("title") or ""))
            existing = unified.get((plat_id, item_id))
            fill_only = False
            if existing and existing.get("source") in live_sources:
                live_ts = _ts_cmp_key(existing.get("updatedAt"))
                manual_ts = _ts_cmp_key(rec.get("updatedAt"))
                if live_ts and (not manual_ts or live_ts >= manual_ts):
                    fill_only = True
            _upsert(plat_id, item_id, patch, fill_missing_only=fill_only)

    return list(unified.values())


# ---------------------------------------------------------------------------
# Metrics, Ranking & Auto-Diagnosis
# ---------------------------------------------------------------------------

def _enrich_and_diagnose(items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, dict[str, float | None]]]:
    """计算每千播放涨粉、互动总分、全账号中位数、排名与单条诊断结论。"""
    # Compute derived metrics per item
    for it in items:
        views = _safe_num(it.get("views"))
        followers = _safe_num(it.get("followersGain"))
        likes = _safe_int(it.get("likes")) or 0
        collects = _safe_int(it.get("collects")) or 0
        comments = _safe_int(it.get("comments")) or 0
        shares = _safe_int(it.get("shares")) or 0

        has_any_inter = any(it.get(k) is not None for k in ("likes", "collects", "comments", "shares"))
        interactions = (likes + collects + comments + shares) if has_any_inter else None
        weighted = round(likes * 1.0 + collects * 2.5 + comments * 3.0 + shares * 3.5, 1) if has_any_inter else None

        fpk: float | None = None
        if views is not None and views > 0 and followers is not None:
            fpk = round((followers / views) * 1000.0, 2)

        eng_rate: float | None = None
        if views is not None and views > 0 and interactions is not None:
            eng_rate = round((interactions / views) * 100.0, 2)

        it["interactions"] = interactions
        it["weightedScore"] = weighted
        it["followersPer1kViews"] = fpk
        it["engagementRate"] = eng_rate
        it["categoryColor"] = CATEGORY_COLORS.get(it.get("category") or "其他", "#94a3b8")

    # Compute per-platform medians
    by_plat: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        by_plat.setdefault(it["platform"], []).append(it)

    medians: dict[str, dict[str, float | None]] = {}
    for plat_id, plist in by_plat.items():
        medians[plat_id] = {
            "views": _median_or_none([x["views"] for x in plist]),
            "followersPer1kViews": _median_or_none([x["followersPer1kViews"] for x in plist]),
            "engagementRate": _median_or_none([x["engagementRate"] for x in plist]),
            "weightedScore": _median_or_none([x["weightedScore"] for x in plist]),
            "completionRate": _median_or_none([x["completionRate"] for x in plist]),
            "rpm": _median_or_none([x["rpm"] for x in plist]),
        }

        # Rank items within platform
        def _assign_rank(field: str, rank_key: str) -> None:
            valid = [x for x in plist if x.get(field) is not None]
            valid.sort(key=lambda x: float(x[field]), reverse=True)
            total_v = len(valid)
            for idx, x in enumerate(valid, 1):
                x.setdefault("ranks", {})[rank_key] = {"rank": idx, "total": total_v}

        _assign_rank("views", "views")
        _assign_rank("followersPer1kViews", "followersPer1kViews")
        _assign_rank("weightedScore", "weightedScore")
        _assign_rank("completionRate", "completionRate")
        _assign_rank("rpm", "rpm")

        med = medians[plat_id]
        for x in plist:
            x["diagnosis"] = _diagnose_item(x, med, len(plist))

    # Sort default: publishedDate desc, then weightedScore desc
    items.sort(
        key=lambda x: (
            str(x.get("publishedAt") or ""),
            float(x.get("followersPer1kViews") if x.get("followersPer1kViews") is not None else -1),
            float(x.get("weightedScore") if x.get("weightedScore") is not None else -1),
        ),
        reverse=True,
    )
    return items, medians


def _diagnose_item(item: dict[str, Any], med: dict[str, float | None], sample_size: int) -> dict[str, str]:
    """按平台核心增长杠杆 + 账号实测中位数，生成一句话结论/亮点/问题/下一步建议。"""
    plat = str(item.get("platform") or "")
    cat = str(item.get("category") or "其他")
    views = item.get("views")
    fpk = item.get("followersPer1kViews")
    ws = item.get("weightedScore")
    comp = item.get("completionRate")
    bounce = item.get("twoSecBounce")
    comments = item.get("comments")
    collects = item.get("collects")
    likes = item.get("likes")
    shares = item.get("shares")
    rpm = item.get("rpm")

    share_rate = round((shares / views) * 100.0, 2) if (views and views > 0 and shares is not None) else None
    collect_like_ratio = round(collects / likes, 2) if (likes and likes > 0 and collects is not None) else None

    has_metrics = any(v is not None for v in (views, ws, comp, rpm))
    if not has_metrics:
        return {
            "conclusion": "尚未采集到有效播放或互动数据，暂无法判断。",
            "highlight": "等待同步或手动补录播放、涨粉、完播等核心指标。",
            "issue": "当前缺少实测指标，无法与账号中位数对比。",
            "nextStep": "点击「补录指标」或执行「一键同步」后再查看诊断。",
        }

    if sample_size < 3:
        return {
            "conclusion": "当前平台样本不足 3 条，暂无法建立账号中位数基准。",
            "highlight": f"已记录基础数据（播放/阅读 {views if views is not None else '--'} / 互动分 {ws if ws is not None else '--'}）。",
            "issue": "样本量偏少，暂不输出横向强弱结论。",
            "nextStep": "继续积累至 3 条以上作品数据后自动激活中位数对比。",
        }

    # ---- 平台专属诊断：抖音（每千播放涨粉 + 2s跳出率 + 干货收藏比 + 0评论） ----
    if plat == "douyin":
        m_fpk = med.get("followersPer1kViews")
        m_comp = med.get("completionRate")
        if fpk is not None and m_fpk is not None:
            if fpk >= max(3.0, m_fpk * 2.0):
                conclusion = f"抖音高转化爆款：每千播放涨粉 {fpk}（中位数 {m_fpk}），「{cat}」具备强吸粉能力。"
            elif fpk >= m_fpk * 1.2:
                conclusion = f"涨粉效率跑赢抖音大盘：每千播放涨粉 {fpk}（账号中位数 {m_fpk}）。"
            elif fpk <= m_fpk * 0.7:
                conclusion = f"涨粉转化偏弱：每千播放涨粉 {fpk}（中位数 {m_fpk}），需强化结尾关注钩子或换开源工具题材。"
            else:
                conclusion = f"抖音常规区间：每千播放涨粉 {fpk}（中位数 {m_fpk}）。"
        elif ws is not None and med.get("weightedScore") is not None:
            conclusion = f"抖音互动分 {ws}（中位数 {med['weightedScore']}），建议补齐涨粉与 2s 跳出率。"
        else:
            conclusion = f"抖音已记录播放 {views if views is not None else '--'}，待补齐涨粉指标。"

        highlights: list[str] = []
        if fpk is not None and m_fpk is not None and fpk >= m_fpk:
            highlights.append(f"每千播放涨粉 {fpk} 优于中位数 {m_fpk}")
        if bounce is not None and bounce <= 30:
            highlights.append(f"2秒跳出率仅 {bounce}%，成功压进 30% 突破红线")
        if collect_like_ratio is not None and collect_like_ratio >= 0.5:
            highlights.append(f"收藏 {collects}/点赞 {likes}（藏赞比 {collect_like_ratio}），干货实用价值高")
        if comp is not None and m_comp is not None and comp >= m_comp:
            highlights.append(f"完播率 {comp}% 高于中位数 {m_comp}%")
        highlight = "；".join(highlights) if highlights else f"基础数据已入库（播放 {views if views is not None else '--'}，互动分 {ws if ws is not None else '--'}）。"

        issues: list[str] = []
        if bounce is not None and bounce > 30:
            issues.append(f"2秒跳出率 {bounce}% 超过 30% 红线（前 2 秒未直出结果画面）")
        if comments == 0 and ((likes or 0) >= 5 or (collects or 0) >= 3):
            issues.append(f"高藏/高赞（赞 {likes or 0}、藏 {collects or 0}）但 0 评论，缺少评论区撬动")
        if cat == "科普百科" and fpk is not None and m_fpk is not None and fpk < m_fpk:
            issues.append("科普百科在抖音涨粉转化显著弱于开源工具，建议优先主发视频号")
        if fpk is not None and m_fpk is not None and fpk < m_fpk * 0.8 and not issues:
            issues.append(f"每千播放涨粉 {fpk} 低于中位数 {m_fpk}")
        issue = "；".join(issues) if issues else "暂无明显短板，核心指标接近或高于抖音账号中位数。"

        if comments == 0 and ((likes or 0) >= 5 or (collects or 0) >= 3):
            next_step = "立即补发置顶二选一提问首评（如「想要源码还是教程？扣1/2」），撬动评论区二次推流。"
        elif bounce is not None and bounce > 30:
            next_step = "同题材下期前 2 秒直接展示运行结果/神器界面，砍掉寒暄铺垫，把 2 秒跳出压到 ≤30%。"
        elif fpk is not None and m_fpk is not None and fpk >= max(3.0, m_fpk * 1.5):
            next_step = f"复用这条「{cat}」的开头钩子与结构，在 7 天内做同方向续集或合集延展。"
        else:
            next_step = "聚焦「开源工具/万星神器」主线，对比高藏赞比作品复用标题与首帧结构。"
        return {"conclusion": conclusion, "highlight": highlight, "issue": issue, "nextStep": next_step}

    # ---- 平台专属诊断：微信视频号（完播率 ≥15% + 转发率 ≥1.5% + 播放量） ----
    if plat == "wechat_channels":
        m_views = med.get("views")
        m_comp = med.get("completionRate")
        if views is not None and m_views is not None:
            if views >= max(1000, m_views * 1.8):
                conclusion = f"视频号破圈表现：播放 {views:,}（中位数 {int(m_views):,}）" + (f"，转发率 {share_rate}%" if share_rate is not None else "") + "。"
            elif comp is not None and comp >= 15:
                conclusion = f"视频号高完播优质片：完播率 {comp}%（播放 {views:,}），具备持续推流潜质。"
            elif comp is not None and comp < 8:
                conclusion = f"视频号完播偏低（{comp}%，播放 {views:,}），前 3 秒具象钩子不足。"
            else:
                conclusion = f"视频号常规表现：播放 {views:,}（中位数 {int(m_views):,}）。"
        else:
            conclusion = f"视频号互动分 {ws if ws is not None else '--'}，建议从视频号助手粘贴播放与完播数据。"

        highlights = []
        if comp is not None and comp >= 15:
            highlights.append(f"完播率高达 {comp}%（远超 15% 优质线）")
        elif comp is not None and m_comp is not None and comp >= m_comp:
            highlights.append(f"完播率 {comp}% 优于中位数 {m_comp}%")
        if share_rate is not None and share_rate >= 1.5:
            highlights.append(f"转发 {shares} 次，转发率达 {share_rate}%（强社交裂变）")
        if views is not None and m_views is not None and views >= m_views * 1.3:
            highlights.append(f"播放量 {views:,} 高于中位数 {int(m_views):,}")
        highlight = "；".join(highlights) if highlights else f"基础数据已入库（播放 {views if views is not None else '--'}，转发 {shares if shares is not None else '--'}）。"

        issues = []
        if comp is not None and comp < 8:
            issues.append(f"完播率仅 {comp}%，抽象概念/偏慢节奏容易在微信刷流中被划走")
        if views is not None and views >= 300 and (shares or 0) == 0:
            issues.append("播放过 300 但 0 转发，缺少能发给朋友/家人的社交谈资点")
        if views is None:
            issues.append("尚未导入视频号后台播放与完播数据")
        issue = "；".join(issues) if issues else "核心指标健康，保持具象生活提问或权威突发题材节奏。"

        if comp is not None and comp < 8:
            next_step = "下期改用「日常具象提问（如灯塔/超市）」或「权威期刊/顶级人物突发」切入，避免抽象概念说教。"
        elif share_rate is not None and share_rate >= 1.5:
            next_step = "高转发说明戳中微信社交谈资，顺势在 3–5 天内追更同系列具象问题。"
        elif views is None:
            next_step = "点击右上角「导入/录入快照」，粘贴视频号助手最新数据即可解锁完整诊断。"
        else:
            next_step = "在评论区补充一条反常识延伸提问，拉高视频号推荐权重与转发率。"
        return {"conclusion": conclusion, "highlight": highlight, "issue": issue, "nextStep": next_step}

    # ---- 平台专属诊断：微信公众号（阅读破圈 + 转发率 ≥2.5% + RPM） ----
    if plat == "wechat_mp":
        m_views = med.get("views")
        m_rpm = med.get("rpm")
        if views is not None and m_views is not None:
            if views >= 1000:
                conclusion = f"公众号破圈爆款：阅读 {views:,}（中位数 {int(m_views):,}）" + (f"，转发 {shares}（{share_rate}%）" if shares is not None and share_rate is not None else "") + "。"
            elif views >= max(100, m_views * 2.0):
                conclusion = f"公众号跑赢大盘：阅读 {views:,}（中位数 {int(m_views):,}），已触发一定推荐流。"
            elif views <= m_views * 0.7:
                conclusion = f"未进推荐流：阅读 {views:,}（中位数 {int(m_views):,}），大概率卡在标题打开率或首屏冲突感。"
            else:
                conclusion = f"公众号常规区间：阅读 {views:,}（中位数 {int(m_views):,}）。"
        elif rpm is not None and m_rpm is not None:
            conclusion = f"公众号 RPM ¥{rpm}/千读（中位数 ¥{m_rpm}）。"
        else:
            conclusion = f"已记录基础数据（互动分 {ws if ws is not None else '--'}）。"

        highlights = []
        if views is not None and views >= 1000:
            highlights.append(f"单篇阅读破千（{views:,}），成功撬动看一看/推荐流")
        if share_rate is not None and share_rate >= 2.5:
            highlights.append(f"转发 {shares} 次，转发率 {share_rate}%（显著高于常规图文）")
        if comments is not None and comments >= 5:
            highlights.append(f"留言 {comments} 条，评论区讨论度高")
        if rpm is not None and rpm >= 6:
            highlights.append(f"流量主 RPM 达 ¥{rpm}/千读")
        highlight = "；".join(highlights) if highlights else f"基础数据已入库（阅读 {views if views is not None else '--'}，转发 {shares if shares is not None else '--'}）。"

        issues = []
        if views is not None and m_views is not None and views < max(50, m_views * 0.8):
            issues.append(f"阅读 {views} 低于中位数 {int(m_views)}，标题缺少「巨头突发动作 + 危机升级」强钩子")
        if views is not None and views >= 40 and (shares or 0) == 0:
            issues.append("有基础阅读但 0 转发，缺少可供转发的结论金句或实操清单")
        if views is None:
            issues.append("尚未同步公众号阅读数据")
        issue = "；".join(issues) if issues else "核心指标健康，可对照爆款文章复用标题与前 3 拍结构。"

        if views is not None and views >= 1000:
            next_step = "爆款已验证！复用「巨头/国家突发动作 + 比XX更狠的危机」结构，7 天内跟进深度续篇。"
        elif share_rate is not None and share_rate >= 3.0 and cat in ("工具实测", "开源工具"):
            next_step = "高转发工具文适合沉淀合集与文末关键词引流，继续保持 25% 工具实测配比。"
        elif views is not None and m_views is not None and views < m_views:
            next_step = "下篇同方向文章强化标题危机感与具体数字，正文前 150 字直接抛冲突结论。"
        else:
            next_step = "持续观察 48h/7d 搜一搜长尾流量，在留言区置顶引导读者讨论。"
        return {"conclusion": conclusion, "highlight": highlight, "issue": issue, "nextStep": next_step}

    # ---- 平台专属诊断：头条号（点击率 coverCtr + 阅读量 + 创作收益/RPM + 互动） ----
    if plat == "toutiao":
        m_views = med.get("views")
        m_rpm = med.get("rpm")
        ctr = _safe_num(item.get("coverCtr"))
        rev = _safe_num(item.get("revenueYuan"))
        if views is not None and m_views is not None:
            if views >= max(1000, m_views * 2.0):
                conclusion = f"头条破千爆款：阅读 {views:,}（中位数 {int(m_views):,}）" + (f"，点击率 {ctr}%" if ctr is not None else "") + "。"
            elif ctr is not None and ctr < 4.0:
                conclusion = f"头条点击率偏低（{ctr}%），阅读 {views:,}，需优化标题冲突感与 16:9 封面。"
            elif views <= m_views * 0.7:
                conclusion = f"未进二轮推荐：阅读 {views:,}（中位数 {int(m_views):,}），优先复盘标题和首图点击率。"
            else:
                conclusion = f"头条常规表现：阅读 {views:,}（中位数 {int(m_views):,}）。"
        elif rev is not None:
            conclusion = f"头条单篇收益 ¥{rev}（RPM {f'¥{rpm}' if rpm is not None else '--'}）。"
        else:
            conclusion = f"头条已记录基础数据（阅读 {views if views is not None else '--'}，互动分 {ws if ws is not None else '--'}）。"

        highlights = []
        if ctr is not None and ctr >= 8.0:
            highlights.append(f"点击率达 {ctr}%（显著跑赢推荐流基准）")
        if views is not None and views >= 1000:
            highlights.append(f"单篇阅读破千（{views:,}），成功撬动推荐池")
        if rev is not None and rev >= 5.0:
            highlights.append(f"单篇收益 ¥{rev}" + (f"（RPM ¥{rpm}/千读）" if rpm is not None else ""))
        if comments is not None and comments >= 5:
            highlights.append(f"评论 {comments} 条，讨论热度利于二次推荐")
        highlight = "；".join(highlights) if highlights else f"基础数据已入库（阅读 {views if views is not None else '--'}，收益 {f'¥{rev}' if rev is not None else '--'}）。"

        issues = []
        if ctr is not None and ctr < 4.0:
            issues.append(f"点击率仅 {ctr}%，标题信息增量或 16:9 首图吸引力偏弱")
        if views is not None and views >= 300 and (comments or 0) == 0:
            issues.append("有基础阅读但 0 评论，结尾缺少争议/二选一互动提问")
        if views is None:
            issues.append("尚未录入头条后台阅读与点击率数据")
        issue = "；".join(issues) if issues else "核心指标平稳，保持独立原创与头条首发节奏。"

        if ctr is not None and ctr < 4.0:
            next_step = "下篇保持零标题党前提下，把核心数字/对比放进前 15 字，配高对比度 16:9 实景首图拉高点击率。"
        elif views is not None and views >= 1000:
            next_step = "顺势用微头条拆出 1 条核心观点追更，并在评论区抛二选一问题承接长尾流量。"
        elif views is None:
            next_step = "点击「补录指标」或「导入/录入快照」填入阅读、点击率与收益后自动生成诊断。"
        else:
            next_step = "保持日更 1 篇独立原创 + 微头条联动，积累 5 篇以上后对比各选题 RPM。"
        return {"conclusion": conclusion, "highlight": highlight, "issue": issue, "nextStep": next_step}

    # ---- 通用/自定义平台 ----
    if fpk is not None and med.get("followersPer1kViews") is not None:
        m_fpk = med["followersPer1kViews"]
        conclusion = f"每千播放涨粉 {fpk}（平台中位数 {m_fpk}）。"
    elif ws is not None and med.get("weightedScore") is not None:
        conclusion = f"综合互动分 {ws}（平台中位数 {med['weightedScore']}）。"
    else:
        conclusion = f"已记录播放/阅读 {views if views is not None else '--'}。"
    return {
        "conclusion": conclusion,
        "highlight": f"基础数据已入库（播放/阅读 {views if views is not None else '--'}，互动分 {ws if ws is not None else '--'}）。",
        "issue": "暂无明显短板。" if views is not None else "缺少播放/阅读量数据。",
        "nextStep": "持续追踪 48h/7d 长尾走势，对照同类高分作品复盘。",
    }


# ---------------------------------------------------------------------------
# Sync, Snapshot Writing & Universal Ingest
# ---------------------------------------------------------------------------

def _summarize_platform_totals(items: list[dict[str, Any]], platform_id: str, extra_account: dict[str, Any] | None = None) -> dict[str, Any]:
    plist = [x for x in items if x["platform"] == platform_id]
    views = sum(int(x["views"]) for x in plist if x.get("views") is not None)
    has_views = any(x.get("views") is not None for x in plist)
    followers = sum(int(x["followersGain"]) for x in plist if x.get("followersGain") is not None)
    has_followers = any(x.get("followersGain") is not None for x in plist)
    likes = sum(int(x["likes"]) for x in plist if x.get("likes") is not None)
    collects = sum(int(x["collects"]) for x in plist if x.get("collects") is not None)
    comments = sum(int(x["comments"]) for x in plist if x.get("comments") is not None)
    shares = sum(int(x["shares"]) for x in plist if x.get("shares") is not None)
    interactions = likes + collects + comments + shares
    revenue = round(sum(float(x["revenueYuan"]) for x in plist if x.get("revenueYuan") is not None), 2)
    return {
        "count": len(plist),
        "views": views if has_views else None,
        "followersGain": followers if has_followers else None,
        "likes": likes,
        "collects": collects,
        "comments": comments,
        "shares": shares,
        "interactions": interactions,
        "revenueYuan": revenue if any(x.get("revenueYuan") is not None for x in plist) else None,
        "account": extra_account or {},
    }


def reconcile_toutiao_scheduled_from_live(
    ws_meta: dict[str, Any],
    tt_articles: list[dict[str, Any]],
    tt_live_items: list[dict[str, Any]],
    *,
    now_bjt_cutoff: str | None = None,
) -> list[dict[str, Any]]:
    """根据头条线上真实已发布记录，幂等地将本地 scheduled/exported/draft 长文自动转正为 published。

    铁律：
    - 绝不凭定时时间已过自动转正，必须匹配到头条线上非定时/非草稿/非未来时间的真实已发布长文；
    - 微头条（weitoutiao / isGeneratedFromArticle）绝不误匹配并转正长文；
    - 重复同步幂等，不覆盖已有笔记、排期及其他统计字段。
    """
    cutoff = now_bjt_cutoff or (datetime.now(BJT_TZ) + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M")
    tt_map = ws_meta.setdefault("toutiao", {})
    if not isinstance(tt_map, dict):
        tt_map = {}
        ws_meta["toutiao"] = tt_map

    by_platform_id = {
        str((a.get("meta") or {}).get("platformItemId") or "").strip(): a
        for a in tt_articles
        if str((a.get("meta") or {}).get("platformItemId") or "").strip()
    }
    promoted: list[dict[str, Any]] = []

    for raw in tt_live_items or []:
        if not isinstance(raw, dict):
            continue
        if _is_unpublished_live_item(raw, cutoff):
            continue
        is_wtt = (
            bool(raw.get("isGeneratedFromArticle"))
            or str(raw.get("contentType") or "").lower() == "weitoutiao"
            or str(raw.get("typeDesc") or "") == "微头条"
        )
        if is_wtt:
            continue
        pub_at = str(raw.get("publishedAt") or raw.get("publishedDate") or "").strip()
        if not pub_at:
            continue
        ext_id = str(raw.get("externalId") or "").strip()
        art = by_platform_id.get(ext_id) or _match_article_for_mp(str(raw.get("title") or ""), tt_articles)
        if not art:
            continue
        slug = art["slug"]
        cur = dict(tt_map.get(slug) or {})
        cur_status = str(cur.get("status") or "draft")
        pub_at_bjt = pub_at if pub_at.endswith("BJT") else f"{pub_at} BJT"

        changed = False
        if cur_status in ("scheduled", "exported", "draft"):
            cur["status"] = "published"
            cur["publishedAtBjt"] = pub_at_bjt
            changed = True
        elif cur_status == "published" and not str(cur.get("publishedAtBjt") or "").strip():
            cur["publishedAtBjt"] = pub_at_bjt
            changed = True
        if ext_id and str(cur.get("platformItemId") or "").strip() != ext_id:
            cur["platformItemId"] = ext_id
            changed = True

        if changed:
            tt_map[slug] = cur
            promoted.append({
                "slug": slug,
                "fromStatus": cur_status,
                "toStatus": cur.get("status"),
                "publishedAtBjt": cur.get("publishedAtBjt"),
                "platformItemId": cur.get("platformItemId"),
            })
    return promoted


def reconcile_episodes_scheduled_from_live(
    ws_meta: dict[str, Any],
    episodes: list[dict[str, Any]],
    platform_id: str,
    live_items: list[dict[str, Any]],
    *,
    now_bjt_cutoff: str | None = None,
) -> list[dict[str, Any]]:
    """根据抖音/视频号线上真实已发布记录，幂等地将本地 scheduled 剧集转正为 published。"""
    ep_key = "douyin" if platform_id == "douyin" else ("wechat" if platform_id == "wechat_channels" else "")
    if not ep_key:
        return []
    cutoff = now_bjt_cutoff or (datetime.now(BJT_TZ) + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M")
    ep_map = ws_meta.setdefault("episodes", {})
    if not isinstance(ep_map, dict):
        ep_map = {}
        ws_meta["episodes"] = ep_map

    promoted: list[dict[str, Any]] = []
    for raw in live_items or []:
        if not isinstance(raw, dict):
            continue
        if _is_unpublished_live_item(raw, cutoff):
            continue
        pub_at = str(raw.get("publishedAt") or raw.get("publishedDate") or "").strip()
        if not pub_at:
            continue
        ep = _match_episode_for_douyin(str(raw.get("title") or ""), episodes)
        if not ep:
            continue
        slug = ep["dirSlug"]
        cur_ep = dict(ep_map.get(slug) or {})
        plats = dict(cur_ep.get("platforms") or {})
        p_rec = dict(plats.get(ep_key) or {})
        if not bool(p_rec.get("scheduled")) or bool(p_rec.get("published")):
            continue
        p_rec["published"] = True
        p_rec["publishedAt"] = pub_at
        p_rec["scheduled"] = False
        p_rec["scheduledAt"] = ""
        if raw.get("url") and not p_rec.get("url"):
            p_rec["url"] = str(raw.get("url"))
        plats[ep_key] = p_rec
        cur_ep["platforms"] = plats
        ep_map[slug] = cur_ep
        promoted.append({
            "platform": platform_id,
            "slug": slug,
            "publishedAt": pub_at,
        })
    return promoted


def reconcile_articles_scheduled_from_live(
    ws_meta: dict[str, Any],
    articles: list[dict[str, Any]],
    mp_live_items: list[dict[str, Any]],
    *,
    now_bjt_cutoff: str | None = None,
) -> list[dict[str, Any]]:
    """根据公众号线上真实已发布记录，幂等地将本地 scheduled/draft_pushed 文章转正为 published。"""
    cutoff = now_bjt_cutoff or (datetime.now(BJT_TZ) + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M")
    art_map = ws_meta.setdefault("articles", {})
    if not isinstance(art_map, dict):
        art_map = {}
        ws_meta["articles"] = art_map

    promoted: list[dict[str, Any]] = []
    for raw in mp_live_items or []:
        if not isinstance(raw, dict):
            continue
        if _is_unpublished_live_item(raw, cutoff):
            continue
        pub_at = str(raw.get("publishedAt") or raw.get("publishedDate") or "").strip()
        if not pub_at:
            continue
        art = _match_article_for_mp(str(raw.get("title") or ""), articles)
        if not art:
            continue
        slug = art["slug"]
        cur = dict(art_map.get(slug) or {})
        cur_status = str(cur.get("status") or "draft")
        pub_at_bjt = pub_at if pub_at.endswith("BJT") else f"{pub_at} BJT"
        if cur_status in ("scheduled", "draft_pushed", "draft"):
            cur["status"] = "published"
            cur["publishedAtBjt"] = pub_at_bjt
            cur["scheduledAtBjt"] = ""
            art_map[slug] = cur
            promoted.append({
                "slug": slug,
                "fromStatus": cur_status,
                "toStatus": "published",
                "publishedAtBjt": pub_at_bjt,
            })
    return promoted


def _seed_live_cache(date_str: str) -> dict[str, Any]:
    """Load liveCache for date_str, carrying forward missing platform caches from the latest prior snapshot."""
    cur_snap = load_snapshot(date_str) or {}
    live_cache = dict(cur_snap.get("liveCache") or {})
    for prev_date in reversed(list_snapshot_dates()):
        if prev_date >= date_str:
            continue
        prev_snap = load_snapshot(prev_date) or {}
        prev_cache = prev_snap.get("liveCache") or {}
        if isinstance(prev_cache, dict) and prev_cache:
            for pid, block in prev_cache.items():
                if pid not in live_cache and block:
                    live_cache[pid] = block
            break
    return live_cache


def sync_platforms(target_platforms: list[str] | None = None) -> dict[str, Any]:
    """执行只读多平台同步并写入当日快照（out/analytics/snapshots/YYYY-MM-DD.json）。"""
    all_plats = list_platforms()
    all_ids = [p["id"] for p in all_plats]
    targets = [p for p in (target_platforms or all_ids) if p in all_ids]
    now = _now_str()
    today = _today_str()

    # Load previous live cache if present (carrying forward from latest prior snapshot on a new day)
    live_cache = _seed_live_cache(today)
    sync_results: dict[str, Any] = {}

    # 优先通过 ego-browser 并行只读抓取四大创作者后台（拿到真实播放/阅读/完播/2s跳出/CTR/吸粉/总粉丝）
    browser_targets = [p for p in targets if p in ("douyin", "wechat_mp", "wechat_channels", "toutiao")]
    browser_results: dict[str, Any] = {}
    browser_err = ""
    if browser_targets:
        try:
            import browser_dashboard_sync as bds  # type: ignore
            b_res = bds.sync_via_ego_browser(browser_targets)
            if b_res.get("ok") and isinstance(b_res.get("results"), dict):
                browser_results = b_res["results"]
            else:
                browser_err = str(b_res.get("error") or "")
        except Exception as exc:
            browser_err = str(exc)

    if "douyin" in targets:
        dy_b = browser_results.get("douyin")
        if isinstance(dy_b, dict) and dy_b.get("ok"):
            sync_results["douyin"] = {
                "lastSyncAt": now,
                "status": dy_b.get("status") or "ok",
                "message": dy_b.get("message") or "",
                "missingFields": dy_b.get("missingFields") or [],
                "fetchedCount": len(dy_b.get("items") or []),
            }
            live_cache["douyin"] = {
                "items": dy_b.get("items") or [],
                "account": dy_b.get("account") or {},
                "syncedAt": now,
                "mode": "browser",
            }
        else:
            dy_res = _sync_douyin_live()
            fallback_note = ""
            if isinstance(dy_b, dict) and dy_b.get("message"):
                fallback_note = f"（创作者后台浏览器未同步：{dy_b['message']}，已回退至 CLI）"
            elif browser_err:
                fallback_note = f"（浏览器通道不可用，已回退至 CLI）"
            sync_results["douyin"] = {
                "lastSyncAt": now,
                "status": dy_res["status"],
                "message": f"{dy_res['message']}{fallback_note}",
                "missingFields": dy_res.get("missingFields") or [],
                "fetchedCount": len(dy_res.get("items") or []),
            }
            if dy_res["ok"]:
                live_cache["douyin"] = {"items": dy_res["items"], "syncedAt": now, "mode": "cli"}

    if "wechat_mp" in targets:
        mp_b = browser_results.get("wechat_mp")
        if isinstance(mp_b, dict) and mp_b.get("ok"):
            sync_results["wechat_mp"] = {
                "lastSyncAt": now,
                "status": mp_b.get("status") or "ok",
                "message": mp_b.get("message") or "",
                "missingFields": mp_b.get("missingFields") or [],
                "fetchedCount": len(mp_b.get("items") or []),
            }
            live_cache["wechat_mp"] = {
                "items": mp_b.get("items") or [],
                "account": mp_b.get("account") or {},
                "syncedAt": now,
                "mode": "browser",
            }
        else:
            mp_res = _sync_wechat_mp_live()
            msg = mp_res["message"]
            st = mp_res["status"]
            if st == "limited" and isinstance(mp_b, dict) and mp_b.get("status") == "auth_required":
                st = "auth_required"
                msg = f"{mp_b.get('message')}；同时官方 datacube API 报 48001（个人未认证号无权限）"
            sync_results["wechat_mp"] = {
                "lastSyncAt": now,
                "status": st,
                "message": msg,
                "missingFields": mp_res.get("missingFields") or [],
                "fetchedCount": len(mp_res.get("items") or []),
            }
            if mp_res.get("items") or mp_res.get("account"):
                live_cache["wechat_mp"] = {
                    "items": mp_res.get("items") or [],
                    "account": mp_res.get("account") or {},
                    "syncedAt": now,
                    "mode": "api",
                }

    if "wechat_channels" in targets:
        wx_b = browser_results.get("wechat_channels")
        if isinstance(wx_b, dict) and wx_b.get("ok"):
            sync_results["wechat_channels"] = {
                "lastSyncAt": now,
                "status": wx_b.get("status") or "ok",
                "message": wx_b.get("message") or "",
                "missingFields": wx_b.get("missingFields") or [],
                "fetchedCount": len(wx_b.get("items") or []),
            }
            live_cache["wechat_channels"] = {
                "items": wx_b.get("items") or [],
                "account": wx_b.get("account") or {},
                "syncedAt": now,
                "mode": "browser",
            }
        elif isinstance(wx_b, dict) and wx_b.get("status") == "auth_required":
            sync_results["wechat_channels"] = {
                "lastSyncAt": now,
                "status": "auth_required",
                "message": wx_b.get("message") or "视频号助手未登录，请扫码后再同步",
                "missingFields": wx_b.get("missingFields") or ["视频号实时数据(需扫码登录)"],
                "fetchedCount": 0,
            }
        else:
            with _DASH_LOCK:
                has_manual_wx = bool((_load_manual_store_unlocked().get("wechat_channels") or {}))
            sync_results["wechat_channels"] = {
                "lastSyncAt": now,
                "status": "local_only",
                "message": (
                    (wx_b.get("message") if isinstance(wx_b, dict) and wx_b.get("message") else "")
                    or ("仅展示历史手动补录快照，未连接视频号实时后台" if has_manual_wx else "仅汇总本地剧集数据，尚未同步视频号后台")
                ),
                "missingFields": ["视频号官方实时同步(请登录视频号助手或粘贴导入)"],
                "fetchedCount": 0,
            }

    if "toutiao" in targets:
        tt_b = browser_results.get("toutiao")
        if isinstance(tt_b, dict) and tt_b.get("ok"):
            sync_results["toutiao"] = {
                "lastSyncAt": now,
                "status": tt_b.get("status") or "ok",
                "message": tt_b.get("message") or "",
                "missingFields": tt_b.get("missingFields") or [],
                "fetchedCount": len(tt_b.get("items") or []),
            }
            live_cache["toutiao"] = {
                "items": tt_b.get("items") or [],
                "account": tt_b.get("account") or {},
                "syncedAt": now,
                "mode": "browser",
            }
        elif isinstance(tt_b, dict) and tt_b.get("status") == "auth_required":
            sync_results["toutiao"] = {
                "lastSyncAt": now,
                "status": "auth_required",
                "message": tt_b.get("message") or "头条号创作者后台未登录，请扫码后再同步",
                "missingFields": tt_b.get("missingFields") or ["头条号实时数据(需扫码登录)"],
                "fetchedCount": 0,
            }
        else:
            with _DASH_LOCK:
                has_manual_tt = bool((_load_manual_store_unlocked().get("toutiao") or {}))
            sync_results["toutiao"] = {
                "lastSyncAt": now,
                "status": "local_only",
                "message": (
                    (tt_b.get("message") if isinstance(tt_b, dict) and tt_b.get("message") else "")
                    or (
                        "仅展示本地 toutiao_articles/ 与手动导入快照，未连接头条实时后台"
                        if has_manual_tt
                        else "仅汇总本地 toutiao_articles/，尚未同步头条实时后台"
                    )
                ),
                "missingFields": ["头条后台实时同步(请登录头条号或粘贴导入)"],
                "fetchedCount": 0,
            }

    for pid in targets:
        if pid not in ("douyin", "wechat_mp", "wechat_channels", "toutiao"):
            sync_results[pid] = {
                "lastSyncAt": now,
                "status": "ok",
                "message": "已刷新自定义平台快照数据",
                "missingFields": [],
                "fetchedCount": 0,
            }

    # Assemble unified items and write today's snapshot
    ws_meta = load_workspace_meta()
    episodes = list_all_episodes(ws_meta, slim=True)
    articles = list_all_articles(ws_meta)
    promoted_toutiao: list[dict[str, Any]] = []
    promoted_episodes: list[dict[str, Any]] = []
    promoted_articles: list[dict[str, Any]] = []
    if "toutiao" in targets and (sync_results.get("toutiao") or {}).get("status") == "ok":
        tt_articles = list_toutiao_articles_for_dashboard(ws_meta)
        tt_live_items = (live_cache.get("toutiao") or {}).get("items") or []
        promoted_toutiao = reconcile_toutiao_scheduled_from_live(ws_meta, tt_articles, tt_live_items)
    for ep_pid in ("douyin", "wechat_channels"):
        if ep_pid in targets and (sync_results.get(ep_pid) or {}).get("status") == "ok":
            ep_live_items = (live_cache.get(ep_pid) or {}).get("items") or []
            promoted_episodes.extend(reconcile_episodes_scheduled_from_live(ws_meta, episodes, ep_pid, ep_live_items))
    if "wechat_mp" in targets and (sync_results.get("wechat_mp") or {}).get("status") == "ok":
        mp_live_items = (live_cache.get("wechat_mp") or {}).get("items") or []
        promoted_articles = reconcile_articles_scheduled_from_live(ws_meta, articles, mp_live_items)
    if promoted_toutiao or promoted_episodes or promoted_articles:
        from ..storage import save_workspace_meta
        save_workspace_meta(ws_meta)
        if promoted_episodes:
            episodes = list_all_episodes(ws_meta, slim=True)
        if promoted_articles:
            articles = list_all_articles(ws_meta)

    with _DASH_LOCK:
        reg = _load_registry_unlocked()
        reg.setdefault("syncStatus", {}).update(sync_results)
        _save_registry_unlocked(reg)
        manual_store = _load_manual_store_unlocked()
        manual_account = _load_manual_account_unlocked()

    items = _collect_unified_items(ws_meta, episodes, articles, live_cache, manual_store)
    platform_totals: dict[str, Any] = {}
    for p in all_plats:
        pid = p["id"]
        extra_acc = _merged_account((live_cache.get(pid) or {}).get("account") or {}, manual_account.get(pid))
        platform_totals[pid] = _summarize_platform_totals(items, pid, extra_acc)

    snapshot = {
        "date": today,
        "updatedAt": now,
        "platformTotals": platform_totals,
        "liveCache": live_cache,
        "itemCount": len(items),
    }
    with _DASH_LOCK:
        _save_snapshot_unlocked(today, snapshot)

    return {
        "ok": True,
        "date": today,
        "updatedAt": now,
        "syncResults": sync_results,
        "itemCount": len(items),
        "promotedToutiao": promoted_toutiao,
        "promotedEpisodes": promoted_episodes,
        "promotedArticles": promoted_articles,
    }


def ingest_items(platform_id: str, rows: list[dict[str, Any]], snapshot_date: str | None = None) -> dict[str, Any]:
    """通用数据接入入口：支持视频号、抖音、公众号及任意自定义平台批量导入或外部脚本推送。"""
    all_ids = {p["id"] for p in list_platforms()}
    if platform_id not in all_ids:
        raise ValueError(f"未知平台 {platform_id}，请先注册该平台")
    if not rows:
        raise ValueError("导入数据不能为空")

    now = _now_str()
    date_str = snapshot_date if (snapshot_date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", snapshot_date)) else _today_str()
    ingested = 0

    ws_meta = load_workspace_meta()
    episodes = list_all_episodes(ws_meta, slim=True)
    articles = list_all_articles(ws_meta)
    tt_articles = list_toutiao_articles_for_dashboard(ws_meta) if platform_id == "toutiao" else []

    def _auto_match_id(title_str: str) -> tuple[str, str]:
        nt = re.sub(r"[\s\W_]+", "", (title_str or "").lower())
        if len(nt) < 4:
            return "", ""
        if platform_id in ("wechat_channels", "douyin"):
            for ep in episodes:
                et = re.sub(r"[\s\W_]+", "", str(ep.get("title") or "").lower())
                if et and (et == nt or (len(et) >= 6 and (et[:10] in nt or nt[:10] in et))):
                    prefix = "wx_" if platform_id == "wechat_channels" else "ep_"
                    return f"{prefix}{ep['dirSlug']}", ep["dirSlug"]
        elif platform_id == "wechat_mp":
            for art in articles:
                at = re.sub(r"[\s\W_]+", "", str(art.get("title") or "").lower())
                if at and (at == nt or (len(at) >= 6 and (at[:10] in nt or nt[:10] in at))):
                    return f"mp_{art['slug']}", art["slug"]
        elif platform_id == "toutiao":
            for art in tt_articles:
                at = re.sub(r"[\s\W_]+", "", str(art.get("title") or "").lower())
                if at and (at == nt or (len(at) >= 6 and (at[:10] in nt or nt[:10] in at))):
                    return f"tt_{art['slug']}", art["slug"]
        return "", ""

    with _DASH_LOCK:
        manual_store = _load_manual_store_unlocked()
        plat_bucket = manual_store.setdefault(platform_id, {})
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            title = str(row.get("title") or "").strip()
            raw_id = str(row.get("id") or row.get("externalId") or row.get("slug") or "").strip()
            if not raw_id and not title:
                continue
            matched_id, matched_slug = ("", "") if raw_id else _auto_match_id(title)
            item_id = raw_id or matched_id or f"{platform_id}_{abs(hash(title)) % 100000000}_{idx}"
            cur = dict(plat_bucket.get(item_id) or {})
            cur["id"] = item_id
            cur["platform"] = platform_id
            if matched_slug and not cur.get("slug"):
                cur["slug"] = matched_slug
            if platform_id == "toutiao" and not cur.get("linkType"):
                cur["linkType"] = "toutiao"
            if title:
                cur["title"] = title
            for str_k in ("slug", "category", "publishedAt", "publishedDate", "coverUrl", "url", "notes"):
                if row.get(str_k) not in (None, ""):
                    cur[str_k] = str(row[str_k]).strip()
            if cur.get("publishedAt") and not cur.get("publishedDate"):
                cur["publishedDate"] = cur["publishedAt"][:10]
            for int_k in ("views", "likes", "collects", "comments", "shares", "followersGain", "recommend48h", "search7d"):
                if row.get(int_k) not in (None, ""):
                    v = _safe_int(row[int_k])
                    if v is not None:
                        cur[int_k] = v
            for flt_k in ("completionRate", "fiveSecRate", "twoSecBounce", "avgWatchSec", "coverCtr", "revenueYuan", "rpm"):
                if row.get(flt_k) not in (None, ""):
                    v = _safe_num(row[flt_k])
                    if v is not None:
                        cur[flt_k] = v
            if isinstance(row.get("trafficSources"), list):
                cur["trafficSources"] = row["trafficSources"]
            if isinstance(row.get("retentionCurve"), list):
                cur["retentionCurve"] = row["retentionCurve"]
            if isinstance(row.get("audience"), dict):
                cur["audience"] = row["audience"]
            cur["source"] = str(row.get("source") or "ingest")
            cur["updatedAt"] = now
            plat_bucket[item_id] = cur
            ingested += 1

        _save_manual_store_unlocked(manual_store)
        reg = _load_registry_unlocked()
        reg.setdefault("syncStatus", {})[platform_id] = {
            "lastSyncAt": now,
            "status": "ok",
            "message": f"最近导入/推送 {ingested} 条数据（快照 {date_str}）",
            "missingFields": [],
            "fetchedCount": ingested,
        }
        _save_registry_unlocked(reg)

    # Refresh snapshot totals for date_str
    ws_meta = load_workspace_meta()
    episodes = list_all_episodes(ws_meta, slim=True)
    articles = list_all_articles(ws_meta)
    live_cache = _seed_live_cache(date_str)
    with _DASH_LOCK:
        manual_account = _load_manual_account_unlocked()
    items = _collect_unified_items(ws_meta, episodes, articles, live_cache, manual_store)
    platform_totals = {
        p["id"]: _summarize_platform_totals(items, p["id"], _merged_account((live_cache.get(p["id"]) or {}).get("account") or {}, manual_account.get(p["id"])))
        for p in list_platforms()
    }
    with _DASH_LOCK:
        _save_snapshot_unlocked(date_str, {
            "date": date_str,
            "updatedAt": now,
            "platformTotals": platform_totals,
            "liveCache": live_cache,
            "itemCount": len(items),
        })

    return {"ok": True, "platform": platform_id, "ingestedCount": ingested, "snapshotDate": date_str}


def update_single_item(platform_id: str, item_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    row = dict(patch)
    row["id"] = item_id
    row["source"] = "manual_edit"
    return ingest_items(platform_id, [row])

