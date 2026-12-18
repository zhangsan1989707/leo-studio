#!/usr/bin/env python3
"""通过 ego-browser 只读同步四大创作者后台（抖音创作者中心 / 微信公众号 / 微信视频号 / 头条号）。

严格只读原则：
- 绝不点击发布、编辑、删除、置顶等任何写操作按钮，也不发送任何写请求。
- 若某平台未登录或登录态过期，仅明确返回 status="auth_required" 与原因，绝不尝试绕过登录或验证码。
- 读不到的字段保持 None，绝不编造估算。
- 每次执行结束自动清理自身创建的临时 TaskSpace，不关闭用户自己的页面。

用法：
  /opt/homebrew/bin/python3.13 scripts/browser_dashboard_sync.py --platforms douyin wechat_mp wechat_channels toutiao
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any
from urllib.parse import urlsplit

DEFAULT_MP_PAGES = 3
DEFAULT_DY_MAX_PAGES = 12
DEFAULT_TT_MAX_PAGES = 5


def _resolve_toutiao_origin() -> str:
    """复用 scripts/toutiao/fill_draft.py 中已配置的头条创作者后台源地址。"""
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from toutiao import fill_draft as tt_fill  # type: ignore
    parts = urlsplit(str(getattr(tt_fill, "PUBLISH_URL", "")))
    if parts.scheme and parts.netloc:
        return f"{parts.scheme}://{parts.netloc}"
    return ""


def _resolve_ego_browser() -> str | None:
    env_bin = os.environ.get("EGO_BROWSER_BIN", "").strip()
    if env_bin and os.path.isfile(env_bin):
        return env_bin
    for cand in (
        shutil.which("ego-browser"),
        "/opt/homebrew/bin/ego-browser",
        "/usr/local/bin/ego-browser",
        os.path.expanduser("~/.local/bin/ego-browser"),
    ):
        if cand and os.path.isfile(cand):
            return cand
    return None


_NODE_SYNC_SCRIPT = r"""
const CONFIG = __CONFIG_JSON__;
const TARGETS = new Set(CONFIG.platforms || ["douyin", "wechat_mp", "wechat_channels", "toutiao"]);
const MP_PAGES = Number(CONFIG.mpPages || 3);
const DY_MAX_PAGES = Number(CONFIG.dyMaxPages || 12);
const TT_MAX_PAGES = Number(CONFIG.ttMaxPages || 5);
const TT_ORIGIN = String(CONFIG.ttOrigin || "");
const SPACE_NAME = `dashboard-sync-ro-${Date.now()}-${Math.floor(Math.random() * 10000)}`;

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function tsToBjt(tsSec) {
  const n = Number(tsSec || 0);
  if (!Number.isFinite(n) || n <= 0) return { at: "", date: "" };
  const ms = n > 1e11 ? n : n * 1000;
  // Convert to UTC+8 explicitly so timezone is consistent
  const d = new Date(ms + 8 * 3600 * 1000);
  const pad = (x) => String(x).padStart(2, "0");
  const date = `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
  const at = `${date} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
  return { at, date };
}

function nowBjtStr() {
  const d = new Date(Date.now() + 8 * 3600 * 1000);
  const pad = (x) => String(x).padStart(2, "0");
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}`;
}

function toInt(v) {
  if (v === null || v === undefined || v === "") return null;
  if (typeof v === "number") return Number.isFinite(v) ? Math.round(v) : null;
  const s = String(v).trim().replace(/,/g, "");
  if (!s || s === "-" || s === "--") return null;
  const wm = s.match(/^([0-9.]+)\s*万$/);
  if (wm) return Math.round(parseFloat(wm[1]) * 10000);
  const n = parseFloat(s);
  return Number.isFinite(n) ? Math.round(n) : null;
}

function toPct(v) {
  if (v === null || v === undefined || v === "") return null;
  const n = Number(v);
  if (!Number.isFinite(n)) return null;
  return Math.round(n * 10000) / 100;
}

function toFloat2(v) {
  if (v === null || v === undefined || v === "") return null;
  const n = Number(v);
  if (!Number.isFinite(n)) return null;
  return Math.round(n * 100) / 100;
}

async function syncDouyin(page) {
  try {
    await page.goto("https://creator.douyin.com/creator-micro/content/manage", {
      waitUntil: "domcontentloaded",
      timeout: 25000,
    });
    await sleep(3000);
    const curUrl = await page.url();
    if (/login|passport/i.test(curUrl)) {
      return {
        ok: false,
        status: "auth_required",
        message: "抖音创作者中心未登录或登录已过期，请在 ego-browser 打开 creator.douyin.com 扫码登录后再同步",
        account: {},
        items: [],
        missingFields: ["全部创作者后台数据(未登录)"],
      };
    }

    // Step 1: Fetch user info in its own fast evaluate call
    const uiCheck = await page.evaluate(async () => {
      const uiRes = await fetch("/web/api/media/user/info/?device_platform=web");
      const ui = await uiRes.json();
      if (!ui || ui.status_code !== 0 || !ui.user || !ui.user.uid) {
        return { authRequired: true, statusCode: ui?.status_code };
      }
      return {
        authRequired: false,
        user: {
          nickname: ui.user.nickname || "",
          uniqueId: ui.user.unique_id || "",
          followerCount: ui.user.follower_count ?? null,
          totalFavorited: ui.user.total_favorited ?? null,
          awemeCount: ui.user.aweme_count ?? null,
        },
      };
    });

    if (uiCheck.authRequired) {
      return {
        ok: false,
        status: "auth_required",
        message: "抖音创作者中心会话已失效，请在 ego-browser 重新登录 creator.douyin.com",
        account: {},
        items: [],
        missingFields: ["全部创作者后台数据(未登录)"],
      };
    }

    // Step 2: Paginate work_list page-by-page (1 fast evaluate per page to avoid 15s evaluate timeout)
    const works = [];
    let cursor = 0;
    let total = 0;
    let privateCount = 0;
    let scheduledCount = 0;
    const seenIds = new Set();

    for (let p = 0; p < DY_MAX_PAGES; p++) {
      const pageChunk = await page.evaluate(async (cur) => {
        const res = await fetch(
          `/janus/douyin/creator/pc/work_list?status=0&count=30&max_cursor=${cur}&scene=star_atlas&device_platform=android&aid=1128`
        );
        const data = await res.json();
        const awemes = Array.isArray(data?.aweme_list) ? data.aweme_list : [];
        const items = Array.isArray(data?.items) ? data.items : [];

        // 按作品 ID / 时间+文案建立索引，绝不按数组下标 items[i] 盲配（有定时发布或异常条目时两数组长度不同会整页错位）
        const normText = (s) => String(s || "").replace(/\s+/g, "").toLowerCase();
        const itemsById = new Map();
        const itemsByTimeDesc = new Map();
        const itemsByDesc = new Map();
        const descCounts = new Map();
        const itemsByTime = new Map();
        const timeCounts = new Map();
        for (const cand of items) {
          if (!cand || typeof cand !== "object") continue;
          for (const idVal of [cand.item_id_plain, cand.aweme_id, cand.item_id]) {
            const sid = String(idVal || "").trim();
            if (sid && /^\d+$/.test(sid)) {
              itemsById.set(sid, cand);
            }
          }
          const dKey = normText(cand.description || cand.desc || cand.title || "").slice(0, 40);
          const ct = Number(cand.create_time || 0);
          if (dKey) {
            descCounts.set(dKey, (descCounts.get(dKey) || 0) + 1);
            itemsByDesc.set(dKey, cand);
            if (ct > 0) itemsByTimeDesc.set(`${ct}::${dKey}`, cand);
          }
          if (ct > 0) {
            timeCounts.set(ct, (timeCounts.get(ct) || 0) + 1);
            itemsByTime.set(ct, cand);
          }
        }

        const rows = [];
        let priv = 0;
        let sched = 0;
        for (let i = 0; i < awemes.length; i++) {
          const aw = awemes[i] || {};
          const aid = String(aw.aweme_id || aw.item_id || "").trim();
          if (!aid) continue;
          const st = aw.status || {};
          if (st.is_delete || st.is_prohibited) continue;
          if (st.is_private || Number(st.private_status || 0) !== 0 || st.self_see) {
            priv++;
            continue;
          }
          const isScheduledFlag = Boolean(
            Number(aw.timer_status || st.timer_status || 0) > 0 ||
            aw.is_scheduled ||
            st.is_scheduled ||
            st.in_reviewing
          );
          if (isScheduledFlag) {
            sched++;
            continue;
          }

          const awDescKey = normText(aw.desc || aw.item_title || "").slice(0, 40);
          const awCt = Number(aw.create_time || 0);
          let matchedIt = itemsById.get(aid) || null;
          if (!matchedIt && awDescKey && awCt > 0) {
            matchedIt = itemsByTimeDesc.get(`${awCt}::${awDescKey}`) || null;
          }
          if (!matchedIt && awDescKey && descCounts.get(awDescKey) === 1) {
            const cand = itemsByDesc.get(awDescKey);
            const candCt = Number(cand?.create_time || 0);
            const diff = Math.abs(awCt - candCt);
            if (cand && (!awCt || !candCt || diff <= 300 || Math.abs(diff - 16 * 3600) <= 300)) {
              matchedIt = cand;
            }
          }
          if (!matchedIt && awCt > 0 && timeCounts.get(awCt) === 1) {
            const cand = itemsByTime.get(awCt);
            const candDescKey = normText(cand?.description || cand?.desc || cand?.title || "").slice(0, 40);
            if (cand && (!awDescKey || !candDescKey || awDescKey.slice(0, 8) === candDescKey.slice(0, 8))) {
              matchedIt = cand;
            }
          }

          const it = matchedIt || {};
          const m = it.metrics || {};
          const s = aw.statistics || {};
          const desc = String(aw.desc || it.description || "").trim();
          let title = String(aw.item_title || "").trim().replace(/\n+/g, " ");
          if (!title) {
            title = (desc.split("\n")[0] || "").trim().slice(0, 60) || `抖音作品 ${aid.slice(-6)}`;
          }
          // 优先取 aweme 自身封面，彻底杜绝跨条目封面串台
          let coverUrl = "";
          if (aw.video?.cover?.url_list?.length) {
            coverUrl = String(aw.video.cover.url_list[0]);
          } else if (aw.video?.origin_cover?.url_list?.length) {
            coverUrl = String(aw.video.origin_cover.url_list[0]);
          } else if (aw.images?.[0]?.url_list?.length) {
            coverUrl = String(aw.images[0].url_list[0]);
          } else if (matchedIt?.cover?.url_list?.length) {
            coverUrl = String(matchedIt.cover.url_list[0]);
          }
          const statPlay = s.play_count ?? null;
          const metView = m.view_count ?? null;
          const bestView =
            statPlay !== null && metView !== null
              ? Math.max(Number(statPlay), Number(metView))
              : (statPlay ?? metView ?? null);
          rows.push({
            aweme_id: aid,
            title,
            desc,
            create_time: Number(aw.create_time || it.create_time || 0),
            has_matched_item: Boolean(matchedIt),
            share_url: String(aw.share_url || aw.share_info?.share_url || ""),
            coverUrl,
            view_count: bestView,
            raw_metrics_view_count: metView,
            raw_stat_play_count: statPlay,
            like_count: m.like_count ?? s.digg_count ?? null,
            favorite_count: m.favorite_count ?? s.collect_count ?? null,
            comment_count: m.comment_count ?? s.comment_count ?? null,
            share_count: m.share_count ?? s.share_count ?? null,
            subscribe_count: m.subscribe_count ?? null,
            completion_rate: m.completion_rate ?? null,
            completion_rate_5s: m.completion_rate_5s ?? null,
            bounce_rate_2s: m.bounce_rate_2s ?? null,
            avg_view_second: m.avg_view_second ?? null,
          });
        }
        return {
          total: Number(data?.total || 0),
          rawCount: awemes.length,
          hasMore: Boolean(data?.has_more),
          nextCursor: Number(data?.max_cursor || 0),
          priv,
          sched,
          rows,
        };
      }, cursor);

      if (p === 0 && pageChunk.total > 0) total = pageChunk.total;
      privateCount += pageChunk.priv || 0;
      scheduledCount += pageChunk.sched || 0;
      if (!pageChunk.rawCount) break;
      for (const w of pageChunk.rows || []) {
        if (!seenIds.has(w.aweme_id)) {
          seenIds.add(w.aweme_id);
          works.push(w);
        }
      }
      if (!pageChunk.hasMore || !pageChunk.nextCursor || pageChunk.nextCursor === cursor) break;
      cursor = pageChunk.nextCursor;
    }

    const syncedAt = nowBjtStr();
    const nowSec = Math.floor(Date.now() / 1000);
    const outItems = [];
    for (const w of works) {
      let createTs = Number(w.create_time || 0);
      // 未来时间戳区分：仅当符合跨时区(+16h)且已发布特征时校准，否则视为定时待发作品予以过滤，绝不改写为上传时间误报已发布
      if (createTs > nowSec + 300) {
        let awemeTs = 0;
        try {
          if (/^\d+$/.test(String(w.aweme_id || ""))) {
            awemeTs = Number(BigInt(w.aweme_id) >> 32n);
          }
        } catch {}
        const shifted16h = createTs - 16 * 3600;
        const isPst16hPublished =
          awemeTs > 0 &&
          shifted16h >= awemeTs - 600 &&
          shifted16h <= awemeTs + 4 * 3600 &&
          (Boolean(w.has_matched_item) || Number(w.raw_stat_play_count || 0) > 0);
        if (isPst16hPublished) {
          createTs = shifted16h;
        } else {
          scheduledCount++;
          continue;
        }
      }
      const t = tsToBjt(createTs);
      outItems.push({
        id: `dy_${w.aweme_id}`,
        externalId: w.aweme_id,
        platform: "douyin",
        title: w.title,
        desc: w.desc,
        publishedAt: t.at,
        publishedDate: t.date,
        url: w.share_url,
        coverUrl: w.coverUrl,
        views: toInt(w.view_count),
        likes: toInt(w.like_count),
        collects: toInt(w.favorite_count),
        comments: toInt(w.comment_count),
        shares: toInt(w.share_count),
        followersGain: toInt(w.subscribe_count),
        completionRate: toPct(w.completion_rate),
        fiveSecRate: toPct(w.completion_rate_5s),
        twoSecBounce: toPct(w.bounce_rate_2s),
        avgWatchSec: toFloat2(w.avg_view_second),
        source: "douyin_creator_browser",
        updatedAt: syncedAt,
      });
    }

    const raw = { total, privateCount, scheduledCount, user: uiCheck.user, works };
    const followers = toInt(raw.user.followerCount);
    const totalFavorited = toInt(raw.user.totalFavorited);
    const awemeCount = toInt(raw.user.awemeCount);
    const schedNote = raw.scheduledCount > 0 ? `、定时待发 ${raw.scheduledCount}` : "";
    const account = {
      followers,
      totalFavorited,
      awemeCount,
      nickname: raw.user.nickname || "",
      updatedAt: syncedAt,
      source: "douyin_creator_browser",
      notes: `抖音创作者中心实时只读同步（${syncedAt}）：粉丝 ${followers ?? "--"} / 总获赞 ${totalFavorited ?? "--"} / 公开作品 ${outItems.length}（后台共 ${raw.total}，已过滤私密 ${raw.privateCount}${schedNote}）`,
    };

    return {
      ok: true,
      status: "ok",
      message: `已通过抖音创作者后台实时同步 ${outItems.length} 条公开作品（过滤私密 ${raw.privateCount} 条${raw.scheduledCount > 0 ? `、定时待发 ${raw.scheduledCount} 条` : ""}，含播放/完播/2秒跳出/吸粉；粉丝 ${followers ?? "--"}）`,
      account,
      items: outItems,
      missingFields: [],
    };
  } catch (err) {
    return {
      ok: false,
      status: "error",
      message: `同步抖音创作者后台异常: ${err?.message || String(err)}`,
      account: {},
      items: [],
      missingFields: ["抖音创作者后台数据"],
    };
  }
}

async function syncWechatMp(page) {
  try {
    await page.goto("https://mp.weixin.qq.com/", {
      waitUntil: "domcontentloaded",
      timeout: 25000,
    });
    await sleep(2500);
    const homeUrl = await page.url();
    const tokMatch = homeUrl.match(/[?&]token=(\d+)/);
    if (!tokMatch) {
      return {
        ok: false,
        status: "auth_required",
        message: "微信公众号后台未登录或登录已过期，请在 ego-browser 打开 mp.weixin.qq.com 扫码登录后再同步",
        account: {},
        items: [],
        missingFields: ["总粉丝", "昨日阅读与涨粉", "已发表文章真实阅读与互动"],
      };
    }
    const tok = tokMatch[1];

    // 1. Read home account summary JSON
    const homeMeta = await page.evaluate(async (token) => {
      const res = await fetch(`/cgi-bin/home?t=home/index&lang=zh_CN&token=${token}&f=json&ajax=1`);
      const data = await res.json();
      return {
        ret: data?.base_resp?.ret,
        homeInfo: data?.home_info || {},
        yesterday: data?.yesterday_summary || {},
        originalCnt: data?.original_cnt ?? null,
      };
    }, tok);

    if (homeMeta.ret !== 0) {
      return {
        ok: false,
        status: "auth_required",
        message: "微信公众号后台会话失效，请重新扫码登录 mp.weixin.qq.com",
        account: {},
        items: [],
        missingFields: ["总粉丝", "已发表文章真实阅读与互动"],
      };
    }

    // 2. Paginate published articles (DOM stats + JSON metadata)
    const collectedByKey = new Map();
    let totalPublishCount = 0;

    for (let p = 0; p < MP_PAGES; p++) {
      const begin = p * 20;
      await page.goto(
        `https://mp.weixin.qq.com/cgi-bin/appmsgpublish?sub=list&begin=${begin}&count=20&token=${tok}&lang=zh_CN`,
        { waitUntil: "domcontentloaded", timeout: 25000 }
      );
      await sleep(2200);

      const pageData = await page.evaluate(async ({ token, beginOffset }) => {
        // Fetch matching JSON metadata
        let metaList = [];
        let totalCount = 0;
        try {
          const jr = await fetch(
            `/cgi-bin/appmsgpublish?sub=list&search_field=null&begin=${beginOffset}&count=20&query=&type=101_1&free_publish_type=1&sub_action=list_ex&token=${token}&lang=zh_CN&f=json&ajax=1`
          );
          const jj = await jr.json();
          const pp = typeof jj?.publish_page === "string" ? JSON.parse(jj.publish_page) : jj?.publish_page || {};
          totalCount = Number(pp.total_count || 0);
          for (const entry of pp.publish_list || []) {
            let pinfo = entry.publish_info;
            if (typeof pinfo === "string") {
              try { pinfo = JSON.parse(pinfo); } catch { continue; }
            }
            const sentTime = Number(pinfo?.sent_info?.time || 0);
            for (const app of pinfo?.appmsgex || []) {
              metaList.push({
                aid: String(app.aid || `${app.appmsgid}_${app.itemidx}` || ""),
                title: String(app.title || "").trim(),
                link: String(app.link || "").trim(),
                cover: String(app.pic_cdn_url_235_1 || app.cover || "").trim(),
                updateTime: Number(app.update_time || sentTime || 0),
                isDeleted: Boolean(app.is_deleted),
              });
            }
          }
        } catch (e) {
          // ignore json parse error, fallback to DOM only
        }

        // Parse DOM stats
        const links = Array.from(document.querySelectorAll("a.weui-desktop-mass-appmsg__title"));
        const domRows = links.map((a) => {
          let box = a.parentElement;
          while (box && !box.querySelector(".weui-desktop-mass-media__data-list")) {
            box = box.parentElement;
          }
          const getRaw = (sel) => {
            const el = box?.querySelector(`${sel} .weui-desktop-mass-media__data__inner`);
            return el ? el.textContent.trim() : null;
          };
          const titleSpan = a.querySelector("span") || a;
          const rowWrap = a.closest(".publish_hover_content") || box?.parentElement || box;
          const rowText = rowWrap?.innerText || "";
          const isUnpublishedRow = /定时发表|待发表|将于\d{4}年|未发表|审核中|已撤回|已取消/.test(rowText);
          return {
            title: (titleSpan.textContent || "").trim(),
            url: (a.href || "").trim(),
            deleted: rowText.includes("已删除"),
            scheduled: isUnpublishedRow,
            viewsRaw: getRaw(".appmsg-view"),
            likesRaw: getRaw(".appmsg-like"),
            sharesRaw: getRaw(".appmsg-share"),
            recommendsRaw: getRaw(".appmsg-haokan"),
            commentsRaw: getRaw(".appmsg-comment"),
          };
        });

        return { totalCount, metaList, domRows };
      }, { token: tok, beginOffset: begin });

      if (p === 0 && pageData.totalCount > 0) {
        totalPublishCount = pageData.totalCount;
      }

      const normTitle = (s) => String(s || "").replace(/\s+/g, "").toLowerCase();
      const metaByUrl = new Map();
      const metaByTitle = new Map();
      for (const m of pageData.metaList || []) {
        if (m.link) metaByUrl.set(m.link.split("?")[0], m);
        if (m.title) metaByTitle.set(normTitle(m.title), m);
      }

      if (!pageData.domRows || pageData.domRows.length === 0) break;

      const nowSecMp = Math.floor(Date.now() / 1000);
      for (const r of pageData.domRows) {
        const cleanUrl = (r.url || "").split("?")[0];
        const m = metaByUrl.get(cleanUrl) || metaByTitle.get(normTitle(r.title)) || null;
        if (r.deleted || r.scheduled || m?.isDeleted) continue;
        if (Number(m?.updateTime || 0) > nowSecMp + 300) continue;
        const aid = m?.aid || cleanUrl.split("/").pop() || normTitle(r.title).slice(0, 24);
        if (!aid || collectedByKey.has(aid)) continue;
        const t = tsToBjt(m?.updateTime || 0);
        collectedByKey.set(aid, {
          aid,
          title: m?.title || r.title,
          url: m?.link || r.url,
          coverUrl: m?.cover || "",
          publishedAt: t.at,
          publishedDate: t.date,
          views: toInt(r.viewsRaw),
          likes: toInt(r.likesRaw),
          shares: toInt(r.sharesRaw),
          recommend48h: toInt(r.recommendsRaw),
          comments: toInt(r.commentsRaw),
        });
      }

      if ((pageData.domRows || []).length < 15) break;
    }

    const syncedAt = nowBjtStr();
    const outItems = Array.from(collectedByKey.values()).map((it) => ({
      id: `mp_aid_${it.aid}`,
      externalId: it.aid,
      platform: "wechat_mp",
      title: it.title,
      publishedAt: it.publishedAt,
      publishedDate: it.publishedDate,
      url: it.url,
      coverUrl: it.coverUrl || null,
      views: it.views,
      likes: it.likes,
      shares: it.shares,
      comments: it.comments,
      recommend48h: it.recommend48h,
      source: "wechat_mp_browser",
      updatedAt: syncedAt,
    }));

    const followers = toInt(homeMeta.homeInfo?.total_friend_cnt);
    const followersGain = toInt(homeMeta.yesterday?.subscribe);
    const yesterdayViews = toInt(homeMeta.yesterday?.pv);
    const yesterdayShares = toInt(homeMeta.yesterday?.share);
    const account = {
      followers,
      followersGain,
      yesterdayViews,
      yesterdayShares,
      originalCount: toInt(homeMeta.originalCnt),
      totalPublished: totalPublishCount || null,
      updatedAt: syncedAt,
      source: "wechat_mp_browser",
      notes: `公众号后台实时只读同步（${syncedAt}）：总粉丝 ${followers ?? "--"} / 昨日涨粉 ${followersGain ?? "--"} / 昨日阅读 ${yesterdayViews ?? "--"} / 昨日分享 ${yesterdayShares ?? "--"}`,
    };

    return {
      ok: true,
      status: "ok",
      message: `已通过公众号后台实时同步最近 ${outItems.length} 篇已发表文章（总发表 ${totalPublishCount || outItems.length} 次；总粉丝 ${followers ?? "--"}，昨日阅读 ${yesterdayViews ?? "--"}）`,
      account,
      items: outItems,
      missingFields: [],
    };
  } catch (err) {
    return {
      ok: false,
      status: "error",
      message: `同步微信公众号后台异常: ${err?.message || String(err)}`,
      account: {},
      items: [],
      missingFields: ["公众号后台实时数据"],
    };
  }
}

async function syncWechatChannels(page) {
  try {
    await page.goto("https://channels.weixin.qq.com/platform", {
      waitUntil: "domcontentloaded",
      timeout: 25000,
    });
    await sleep(3500);
    const curUrl = await page.url();
    const pageText = await page.evaluate(() => (document.body?.innerText || "").slice(0, 1200));
    if (
      /login/i.test(curUrl) ||
      pageText.includes("登录视频号助手") ||
      pageText.includes("微信扫码登录")
    ) {
      return {
        ok: false,
        status: "auth_required",
        message: "视频号助手未登录或登录已过期，请在 ego-browser 打开 channels.weixin.qq.com 扫码登录后再点「一键同步」",
        account: {},
        items: [],
        missingFields: ["视频号后台实时数据(登录已过期，需扫码)"],
      };
    }

    // Logged in: fetch home auth_data + post list via same-origin API
    const raw = await page.evaluate(async () => {
      const postJson = async (url, body) => {
        const res = await fetch(url, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body || {}),
        });
        return await res.json();
      };

      let authData = null;
      try {
        authData = await postJson("/cgi-bin/mmfinderassistant-bin/auth/auth_data", {});
      } catch {}

      let posts = [];
      let totalCount = 0;
      try {
        for (let pageNo = 1; pageNo <= 3; pageNo++) {
          const resp = await postJson("/cgi-bin/mmfinderassistant-bin/post/post_list", {
            pageSize: 20,
            currentPage: pageNo,
            needAllCommentCount: true,
            onlyMediaType: 0,
            tabType: 0,
          });
          const d = resp?.data || {};
          if (pageNo === 1) totalCount = Number(d.totalCount || 0);
          const list = Array.isArray(d.list) ? d.list : [];
          if (!list.length) break;
          posts.push(...list);
          if (list.length < 20) break;
        }
      } catch {}

      return { authData, posts, totalCount, bodyText: (document.body?.innerText || "").slice(0, 2000) };
    });

    // Cross-check scheduled posts directly on /platform/post/list DOM ("将于YYYY年MM月DD日 HH:MM发表")
    let domScheduledPrefixes = [];
    try {
      await page.goto("https://channels.weixin.qq.com/platform/post/list", {
        waitUntil: "domcontentloaded",
        timeout: 20000,
      });
      await sleep(2200);
      domScheduledPrefixes = await page.evaluate(() => {
        const hits = [];
        const cards = document.querySelectorAll(".post-feed-item, .finder-post-item, [class*='post-item'], [class*='feed-item'], li");
        for (const el of cards) {
          const txt = (el.innerText || "").trim();
          if (!txt || txt.length > 1200) continue;
          if (/将于\s*\d{4}年\d{1,2}月\d{1,2}日|定时发表|待发表|审核中|草稿/.test(txt)) {
            const norm = txt.replace(/\s+/g, "").toLowerCase();
            if (norm.length >= 6) hits.push(norm);
          }
        }
        return hits.slice(0, 40);
      });
    } catch {}

    const syncedAt = nowBjtStr();
    const nowSecWx = Math.floor(Date.now() / 1000);
    const finderUser = raw.authData?.data?.finderUser || {};
    const followers = toInt(finderUser.fansCount ?? finderUser.followerCount);
    const outItems = [];
    let wxScheduledCount = 0;
    let wxSkippedOther = 0;
    for (const p of raw.posts || []) {
      const oid = String(p.objectId || p.exportId || "").trim();
      if (!oid) continue;
      // Filter scheduled / unpublished / private / deleted posts so views=0 never pollutes baselines
      const effTs = Number(
        p.effectiveTime || p.timingTime || p.scheduleTime || p.scheduledTime || p.publishTime || p.postTime || 0
      );
      const isFutureEff = effTs > nowSecWx + 120;
      const isFutureCreate = Number(p.createTime || 0) > nowSecWx + 300;
      const statusStr = String(p.statusDesc || p.statusText || p.postStatusDesc || "");
      const isScheduledMeta = Boolean(
        isFutureEff ||
        isFutureCreate ||
        p.isTiming ||
        p.isScheduled ||
        p.isTimingPost ||
        Number(p.timingFlag || p.timerStatus || 0) > 0 ||
        /定时|待发表|将于/.test(statusStr)
      );
      const isHiddenMeta = Boolean(
        p.isDeleted ||
        p.deleted ||
        p.isDraft ||
        p.isPrivate ||
        Number(p.privateFlag || p.deleteFlag || 0) > 0 ||
        /草稿|审核中|未通过|已删除|仅自己可见|私密/.test(statusStr)
      );
      if (isScheduledMeta) {
        wxScheduledCount++;
        continue;
      }
      if (isHiddenMeta) {
        wxSkippedOther++;
        continue;
      }
      const descObj = p.desc || {};
      const title = String(descObj.description || p.title || "").trim().replace(/\n+/g, " ").slice(0, 80) || `视频号作品 ${oid.slice(-6)}`;
      const viewsVal = toInt(p.readCount ?? p.playCount);
      const likesVal = toInt(p.likeCount ?? p.favCount);
      const normTitle = title.replace(/\s+/g, "").toLowerCase().slice(0, 16);
      if (
        normTitle.length >= 6 &&
        (viewsVal === 0 || viewsVal === null) &&
        (likesVal === 0 || likesVal === null) &&
        domScheduledPrefixes.some((cardNorm) => cardNorm.includes(normTitle))
      ) {
        wxScheduledCount++;
        continue;
      }
      const pubTs = effTs > 0 && effTs <= nowSecWx + 120 ? effTs : Number(p.createTime || 0);
      const t = tsToBjt(pubTs);
      const media0 = (descObj.media || [])[0] || {};
      outItems.push({
        id: `wx_oid_${oid}`,
        externalId: oid,
        platform: "wechat_channels",
        title,
        publishedAt: t.at,
        publishedDate: t.date,
        coverUrl: media0.thumbUrl || media0.coverUrl || null,
        views: viewsVal,
        likes: likesVal,
        collects: toInt(p.favCount),
        comments: toInt(p.commentCount),
        shares: toInt(p.forwardCount),
        recommend48h: null,
        source: "wechat_channels_browser",
        updatedAt: syncedAt,
      });
    }

    if (outItems.length === 0 && followers === null) {
      return {
        ok: false,
        status: "limited",
        message: "已进入视频号助手，但未解析到作品接口字段，请检查页面或使用粘贴导入",
        account: {},
        items: [],
        missingFields: ["视频号作品明细"],
      };
    }

    const wxFilterNote = wxScheduledCount > 0 ? `，已过滤定时待发 ${wxScheduledCount} 条` : "";
    const wxOtherNote = wxSkippedOther > 0 ? `、草稿/私密 ${wxSkippedOther} 条` : "";
    const account = {
      followers,
      totalPublished: outItems.length || null,
      nickname: finderUser.nickname || "",
      updatedAt: syncedAt,
      source: "wechat_channels_browser",
      notes: `视频号助手实时只读同步（${syncedAt}）：粉丝 ${followers ?? "--"} / 公开作品 ${outItems.length} 条${wxFilterNote}${wxOtherNote}`,
    };

    return {
      ok: true,
      status: "ok",
      message: `已通过视频号助手实时同步 ${outItems.length} 条公开作品（粉丝 ${followers ?? "--"}${wxFilterNote}${wxOtherNote}）`,
      account,
      items: outItems,
      missingFields: [],
    };
  } catch (err) {
    return {
      ok: false,
      status: "error",
      message: `同步视频号助手异常: ${err?.message || String(err)}`,
      account: {},
      items: [],
      missingFields: ["视频号后台实时数据"],
    };
  }
}

async function syncToutiao(page) {
  try {
    if (!TT_ORIGIN) {
      return {
        ok: false,
        status: "error",
        message: "未解析到头条创作者后台地址（请检查 scripts/toutiao/fill_draft.py 配置）",
        account: {},
        items: [],
        missingFields: ["头条号实时数据"],
      };
    }
    await page.goto(`${TT_ORIGIN}/profile_v4/index`, {
      waitUntil: "domcontentloaded",
      timeout: 25000,
    });
    await sleep(2500);
    const curUrl = await page.url();
    if (/auth|login|passport/i.test(curUrl)) {
      return {
        ok: false,
        status: "auth_required",
        message: "头条号创作者后台未登录或登录已过期，请在 ego-browser 打开头条创作者后台扫码登录后再同步",
        account: {},
        items: [],
        missingFields: ["头条号实时数据(未登录)"],
      };
    }

    // Step 1: Login check + home overview + 30-day revenue summary
    const homeBundle = await page.evaluate(async () => {
      const getJson = async (url) => {
        const res = await fetch(url, { credentials: "include" });
        return await res.json();
      };
      const auth = await getJson("/user/profile/auth/info/v2/");
      if (!auth || auth.err_no !== 0 || !auth.data || auth.data.guest === true) {
        return { authRequired: true };
      }
      let merge = null;
      try {
        merge = await getJson("/mp/fe_api/home/merge_v2?app_id=1231");
      } catch {}
      let income = null;
      try {
        income = await getJson("/pgc/mp/income/income_statement_abstract?only_mid_income=false&days=30&app_id=1231");
      } catch {}
      return {
        authRequired: false,
        user: {
          nickname: auth.data.user_name || "",
          certStatus: Boolean(auth.data.cert_info?.cert_status),
        },
        statistic: merge?.data?.statistic?.data || {},
        recentWorks: Array.isArray(merge?.data?.works?.contents) ? merge.data.works.contents : [],
        totalWorksCount: merge?.data?.works?.total_count ?? null,
        incomeRows: Array.isArray(income?.data) ? income.data : [],
      };
    });

    if (homeBundle.authRequired) {
      return {
        ok: false,
        status: "auth_required",
        message: "头条号创作者后台会话已失效，请在 ego-browser 重新登录头条创作者后台",
        account: {},
        items: [],
        missingFields: ["头条号实时数据(未登录)"],
      };
    }

    // Step 2: Visit content management to discover visited_uid dynamically and paginate all works
    let feedWorks = [];
    let feedTotal = 0;
    try {
      await page.goto(`${TT_ORIGIN}/profile_v4/manage/content/all`, {
        waitUntil: "domcontentloaded",
        timeout: 25000,
      });
      await sleep(2500);

      const feedInfo = await page.evaluate(() => {
        const entries = performance.getEntriesByType("resource") || [];
        for (const e of entries) {
          const name = String(e.name || "");
          if (name.includes("/api/feed/mp_provider/v1/") && name.includes("visited_uid=")) {
            const m = name.match(/[?&]visited_uid=(\d+)/);
            if (m) return { visitedUid: m[1] };
          }
        }
        return { visitedUid: "" };
      });

      if (feedInfo.visitedUid) {
        let offset = 0;
        const seenGids = new Set();
        for (let p = 1; p <= TT_MAX_PAGES; p++) {
          const chunk = await page.evaluate(async ({ uid, pageIdx, off }) => {
            const genreSwitch = JSON.stringify({
              repost: 1,
              small_video: 1,
              toutiao_graphic: 1,
              weitoutiao: 1,
              xigua_video: 1,
            });
            const clientExtra = JSON.stringify({
              category: "mp_all",
              real_app_id: "1231",
              need_forward: "true",
              offset_mode: "1",
              page_index: String(pageIdx),
              status: "8",
              source: "0",
            });
            const qs = new URLSearchParams({
              provider_type: "mp_provider",
              aid: "13",
              app_name: "news_article",
              category: "mp_all",
              stream_api_version: "88",
              genre_type_switch: genreSwitch,
              device_platform: "pc",
              platform_id: "0",
              visited_uid: uid,
              offset: String(off),
              count: "20",
              client_extra_params: clientExtra,
              app_id: "1231",
            });
            const res = await fetch(`/api/feed/mp_provider/v1/?${qs.toString()}`, { credentials: "include" });
            const data = await res.json();
            const rows = [];
            for (const entry of data?.data || []) {
              const cell = entry?.assembleCell?.itemCell || {};
              const base = cell.articleBase || {};
              const cnt = cell.itemCounter || {};
              const gid = String(base.gidStr || base.groupID || "").trim();
              if (!gid) continue;
              let origin = {};
              try {
                if (cell.extra?.origin_content) origin = JSON.parse(cell.extra.origin_content);
              } catch {}
              const oAttr = origin.ArticleAttr || {};
              const oExtra = oAttr.Extra || {};
              let originGroupId = "";
              try {
                if (oExtra.text_to_text_target) {
                  const ttt = JSON.parse(oExtra.text_to_text_target);
                  originGroupId = String(ttt.origin_group_id || "");
                }
              } catch {}
              const coverUrl =
                cell.imageList?.thumbImageList?.[0]?.url ||
                cell.imageList?.staggerFeedCover?.[0]?.url ||
                oAttr.CoverImage?.ImageURL ||
                "";
              rows.push({
                gid,
                title: String(base.title || oAttr.Title || "").trim(),
                publishTime: Number(base.publishTime || base.createTime || oAttr.CreateTime || 0),
                url: String(base.articleURL || base.displayURL || "").split("?")[0],
                coverUrl,
                typeDesc: String(oAttr.TypeDesc || ""),
                articleType: String(oAttr.ArticleType || ""),
                statusDesc: String(oAttr.StatusDesc || ""),
                originGroupId,
                showCount: cnt.showCount ?? null,
                readCount: cnt.readCount ?? null,
                videoWatchCount: cnt.videoWatchCount ?? null,
                diggCount: cnt.diggCount ?? null,
                commentCount: cnt.commentCount ?? null,
                repinCount: cnt.repinCount ?? null,
              });
            }
            return {
              totalNumber: Number(data?.total_number || 0),
              hasMore: Boolean(data?.has_more),
              nextOffset: Number(data?.offset || 0),
              rows,
            };
          }, { uid: feedInfo.visitedUid, pageIdx: p, off: offset });

          if (p === 1 && chunk.totalNumber > 0) feedTotal = chunk.totalNumber;
          if (!chunk.rows || !chunk.rows.length) break;
          for (const r of chunk.rows) {
            if (!seenGids.has(r.gid)) {
              seenGids.add(r.gid);
              feedWorks.push(r);
            }
          }
          if (!chunk.hasMore || !chunk.nextOffset || chunk.nextOffset === offset) break;
          offset = chunk.nextOffset;
        }
      }
    } catch {}

    // Merge feedWorks (primary) + merge_v2 recentWorks (fallback)
    const byGid = new Map();
    for (const w of feedWorks) {
      byGid.set(w.gid, w);
    }
    for (const entry of homeBundle.recentWorks || []) {
      const attr = entry?.article_attr || {};
      const stat = entry?.article_stat || {};
      const gid = String(attr.gid || attr.item_id || "").trim();
      if (!gid || byGid.has(gid)) continue;
      byGid.set(gid, {
        gid,
        title: String(attr.title || "").trim(),
        publishTime: Number(attr.create_time || 0),
        url: "",
        coverUrl: String(attr.cover_image?.image_url || attr.cover_image?.image_u_r_l || ""),
        typeDesc: String(attr.type_desc || ""),
        articleType: String(attr.article_type || ""),
        statusDesc: String(attr.status_desc || ""),
        originGroupId: "",
        showCount: stat.impression_count ?? null,
        readCount: stat.go_detail_count ?? null,
        videoWatchCount: stat.play_count ?? null,
        diggCount: stat.digg_count ?? null,
        commentCount: stat.comment_count ?? null,
        repinCount: stat.repin_count ?? null,
      });
    }

    const syncedAt = nowBjtStr();
    const nowSecTt = Math.floor(Date.now() / 1000);
    const outItems = [];
    let ttFilteredCount = 0;
    for (const w of byGid.values()) {
      const stDesc = String(w.statusDesc || "");
      const pubTsTt = Number(w.publishTime || 0);
      if (
        pubTsTt > nowSecTt + 300 ||
        /定时|草稿|审核|未通过|撤回|删除|待发布|仅自己可见|下线/.test(stDesc)
      ) {
        ttFilteredCount++;
        continue;
      }
      const showCount = toInt(w.showCount);
      let views = toInt(w.readCount);
      const watchCount = toInt(w.videoWatchCount);
      if ((views === null || views === 0) && watchCount !== null && watchCount > 0) {
        views = watchCount;
      }
      const coverCtr =
        showCount !== null && showCount > 0 && views !== null
          ? Math.round((views / showCount) * 10000) / 100
          : null;
      const isGenerated = String(w.statusDesc || "").includes("由文章生成") || Boolean(w.originGroupId);
      const isWtt = w.articleType === "weitoutiao" || w.typeDesc === "微头条";
      const cleanTitle = (w.title || `头条作品 ${w.gid.slice(-6)}`).replace(/\s+/g, " ").slice(0, 80);
      const displayTitle = isGenerated && !cleanTitle.startsWith("[微头条]") ? `[微头条] ${cleanTitle}` : cleanTitle;
      const t = tsToBjt(w.publishTime);
      const noteParts = [];
      if (w.typeDesc) noteParts.push(w.typeDesc);
      if (isGenerated) noteParts.push("由文章生成");
      if (showCount !== null) noteParts.push(`展现 ${showCount}`);
      outItems.push({
        id: `tt_gid_${w.gid}`,
        externalId: w.gid,
        platform: "toutiao",
        title: displayTitle,
        contentType: isWtt ? "weitoutiao" : (w.articleType || "article"),
        typeDesc: w.typeDesc || (isWtt ? "微头条" : "文章"),
        statusDesc: w.statusDesc || "",
        isGeneratedFromArticle: isGenerated,
        publishedAt: t.at,
        publishedDate: t.date,
        url: w.url || "",
        coverUrl: w.coverUrl || null,
        impressions: showCount,
        views,
        coverCtr,
        likes: toInt(w.diggCount),
        collects: toInt(w.repinCount),
        comments: toInt(w.commentCount),
        shares: null,
        followersGain: null,
        revenueYuan: null,
        rpm: null,
        notes: noteParts.join(" · "),
        source: "toutiao_creator_browser",
        updatedAt: syncedAt,
      });
    }

    const st = homeBundle.statistic || {};
    const followers = toInt(st.total_subscribe_count ?? st.fans_data?.toutiao_stat ?? st.fans_data?.total);
    const totalReadPlay = toInt(st.total_read_play_count);
    const totalIncome = toFloat2(st.total_income);
    let yesterdayIncome = toFloat2(st.yesterday_income);
    let periodIncome30d = null;
    let monthlyIncome = null;
    for (const row of homeBundle.incomeRows || []) {
      if (row.type === "period_income") {
        if (yesterdayIncome === null && row.lastday !== undefined) yesterdayIncome = toFloat2(row.lastday);
        periodIncome30d = toFloat2(row.period);
      } else if (row.type === "monthly_income") {
        monthlyIncome = toFloat2(row.total);
      }
    }
    const totalPublished = feedTotal || toInt(homeBundle.totalWorksCount) || outItems.length || null;
    const account = {
      followers,
      totalReadPlay,
      totalIncome,
      yesterdayIncome,
      monthlyIncome,
      periodIncome30d,
      totalPublished,
      nickname: homeBundle.user?.nickname || "",
      updatedAt: syncedAt,
      source: "toutiao_creator_browser",
      notes: `头条号创作者后台实时只读同步（${syncedAt}）：粉丝 ${followers ?? "--"} / 昨日收益 ¥${yesterdayIncome ?? "--"} / 本月收益 ¥${monthlyIncome ?? "--"} / 同步作品 ${outItems.length} 条`,
    };

    return {
      ok: true,
      status: "ok",
      message: `已通过头条号后台实时同步 ${outItems.length} 条作品（含展现与真实点击率；粉丝 ${followers ?? "--"}，本月收益 ¥${monthlyIncome ?? "--"}）`,
      account,
      items: outItems,
      missingFields: ["单篇收益/RPM(列表接口未返回)", "单篇涨粉/转发(列表接口未返回)"],
    };
  } catch (err) {
    return {
      ok: false,
      status: "error",
      message: `同步头条号后台异常: ${err?.message || String(err)}`,
      account: {},
      items: [],
      missingFields: ["头条号实时数据"],
    };
  }
}

let task = null;
const results = {};
try {
  task = await createTaskSpace(SPACE_NAME);
  const p1 = task.page("p1");
  const pages = {};
  const list = Array.from(TARGETS);
  for (let i = 0; i < list.length; i++) {
    pages[list[i]] = i === 0 ? p1 : await task.newPage();
  }

  const jobs = [];
  if (TARGETS.has("douyin")) {
    jobs.push(syncDouyin(pages.douyin).then((r) => { results.douyin = r; }));
  }
  if (TARGETS.has("wechat_mp")) {
    jobs.push(syncWechatMp(pages.wechat_mp).then((r) => { results.wechat_mp = r; }));
  }
  if (TARGETS.has("wechat_channels")) {
    jobs.push(syncWechatChannels(pages.wechat_channels).then((r) => { results.wechat_channels = r; }));
  }
  if (TARGETS.has("toutiao")) {
    jobs.push(syncToutiao(pages.toutiao).then((r) => { results.toutiao = r; }));
  }
  await Promise.all(jobs);
} finally {
  if (task) {
    try { await task.finish({ keep: [] }); } catch {}
  }
}

const fs = await import("node:fs/promises");
await fs.writeFile(CONFIG.outFile, JSON.stringify({ ok: true, results }), "utf8");
console.log("BROWSER_SYNC_WRITTEN:" + CONFIG.outFile);
"""


def sync_via_ego_browser(
    platforms: list[str] | None = None,
    *,
    mp_pages: int = DEFAULT_MP_PAGES,
    dy_max_pages: int = DEFAULT_DY_MAX_PAGES,
    tt_max_pages: int = DEFAULT_TT_MAX_PAGES,
    timeout: int = 90,
) -> dict[str, Any]:
    """调用 ego-browser 只读抓取指定平台创作者后台实时数据。"""
    ego_bin = _resolve_ego_browser()
    if not ego_bin:
        return {"ok": False, "error": "未检测到 ego-browser CLI", "results": {}}

    valid_plats = ("douyin", "wechat_mp", "wechat_channels", "toutiao")
    target_list = [p for p in (platforms or list(valid_plats)) if p in valid_plats]
    if not target_list:
        return {"ok": True, "results": {}}

    fd, out_file = tempfile.mkstemp(prefix="dashboard_browser_sync_", suffix=".json")
    os.close(fd)
    try:
        cfg = {
            "platforms": target_list,
            "mpPages": max(1, int(mp_pages)),
            "dyMaxPages": max(1, int(dy_max_pages)),
            "ttMaxPages": max(1, int(tt_max_pages)),
            "ttOrigin": _resolve_toutiao_origin() if "toutiao" in target_list else "",
            "outFile": os.path.abspath(out_file),
        }
        script = _NODE_SYNC_SCRIPT.replace("__CONFIG_JSON__", json.dumps(cfg, ensure_ascii=False))

        try:
            proc = subprocess.run(
                [ego_bin, "nodejs"],
                input=script,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": f"ego-browser 只读同步超时（>{timeout}s）", "results": {}}
        except Exception as exc:
            return {"ok": False, "error": f"调用 ego-browser 失败: {exc}", "results": {}}

        if not os.path.isfile(out_file) or os.path.getsize(out_file) == 0:
            err_msg = (proc.stderr or proc.stdout or "").strip()[-400:]
            return {
                "ok": False,
                "error": f"ego-browser 未写出结果文件（exit={proc.returncode}）: {err_msg}",
                "results": {},
            }

        try:
            with open(out_file, "r", encoding="utf-8") as f:
                parsed = json.load(f)
            if isinstance(parsed, dict) and isinstance(parsed.get("results"), dict):
                return parsed
            return {"ok": False, "error": "ego-browser 返回格式非法", "results": {}}
        except Exception as exc:
            return {"ok": False, "error": f"解析 ego-browser JSON 失败: {exc}", "results": {}}
    finally:
        try:
            if os.path.exists(out_file):
                os.unlink(out_file)
        except OSError:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="通过 ego-browser 只读同步四大创作者后台数据")
    parser.add_argument(
        "--platforms",
        nargs="*",
        default=["douyin", "wechat_mp", "wechat_channels", "toutiao"],
        help="要同步的平台（douyin / wechat_mp / wechat_channels / toutiao）",
    )
    parser.add_argument("--mp-pages", type=int, default=DEFAULT_MP_PAGES)
    parser.add_argument("--dy-pages", type=int, default=DEFAULT_DY_MAX_PAGES)
    parser.add_argument("--tt-pages", type=int, default=DEFAULT_TT_MAX_PAGES)
    parser.add_argument("--json", action="store_true", help="输出完整 JSON")
    args = parser.parse_args()

    t0 = time.time()
    res = sync_via_ego_browser(
        args.platforms,
        mp_pages=args.mp_pages,
        dy_max_pages=args.dy_pages,
        tt_max_pages=args.tt_pages,
    )
    elapsed = round(time.time() - t0, 1)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if not res.get("ok"):
        print(f"❌ 同步失败 ({elapsed}s): {res.get('error')}", file=sys.stderr)
        return 1

    print(f"📊 ego-browser 只读同步完成（耗时 {elapsed}s）")
    for pid, info in (res.get("results") or {}).items():
        st = info.get("status", "unknown")
        icon = "✅" if st == "ok" else ("⚠️" if st in ("auth_required", "limited") else "❌")
        print(f"  {icon} {pid}: [{st}] items={len(info.get('items') or [])} | {info.get('message', '')}")
        if info.get("account"):
            print(f"     account: {json.dumps(info['account'], ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
