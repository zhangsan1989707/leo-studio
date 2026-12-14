#!/usr/bin/env python3
"""通过 ego-browser 只读同步三大创作者后台（抖音创作者中心 / 微信公众号 / 微信视频号）。

严格只读原则：
- 绝不点击发布、编辑、删除、置顶等任何写操作按钮，也不发送任何写请求。
- 若某平台未登录或登录态过期，仅明确返回 status="auth_required" 与原因，绝不尝试绕过登录或验证码。
- 读不到的字段保持 None，绝不编造估算。
- 每次执行结束自动清理自身创建的临时 TaskSpace，不关闭用户自己的页面。

用法：
  /opt/homebrew/bin/python3.13 scripts/browser_dashboard_sync.py --platforms douyin wechat_mp wechat_channels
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

DEFAULT_MP_PAGES = 3
DEFAULT_DY_MAX_PAGES = 12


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
const TARGETS = new Set(CONFIG.platforms || ["douyin", "wechat_mp", "wechat_channels"]);
const MP_PAGES = Number(CONFIG.mpPages || 3);
const DY_MAX_PAGES = Number(CONFIG.dyMaxPages || 12);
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
    const seenIds = new Set();

    for (let p = 0; p < DY_MAX_PAGES; p++) {
      const pageChunk = await page.evaluate(async (cur) => {
        const res = await fetch(
          `/janus/douyin/creator/pc/work_list?status=0&count=30&max_cursor=${cur}&scene=star_atlas&device_platform=android&aid=1128`
        );
        const data = await res.json();
        const awemes = Array.isArray(data?.aweme_list) ? data.aweme_list : [];
        const items = Array.isArray(data?.items) ? data.items : [];
        const rows = [];
        let priv = 0;
        for (let i = 0; i < awemes.length; i++) {
          const aw = awemes[i] || {};
          const it = items[i] || {};
          const aid = String(aw.aweme_id || aw.item_id || "").trim();
          if (!aid) continue;
          const st = aw.status || {};
          if (st.is_delete) continue;
          if (st.is_private || Number(st.private_status || 0) !== 0 || st.self_see) {
            priv++;
            continue;
          }
          const m = it.metrics || {};
          const s = aw.statistics || {};
          const desc = String(aw.desc || it.description || "").trim();
          let title = String(aw.item_title || "").trim().replace(/\n+/g, " ");
          if (!title) {
            title = (desc.split("\n")[0] || "").trim().slice(0, 60) || `抖音作品 ${aid.slice(-6)}`;
          }
          let coverUrl = "";
          if (it.cover?.url_list?.length) {
            coverUrl = String(it.cover.url_list[0]);
          } else if (aw.video?.cover?.url_list?.length) {
            coverUrl = String(aw.video.cover.url_list[0]);
          }
          rows.push({
            aweme_id: aid,
            title,
            desc,
            create_time: Number(aw.create_time || it.create_time || 0),
            share_url: String(aw.share_url || aw.share_info?.share_url || ""),
            coverUrl,
            view_count: m.view_count ?? s.play_count ?? null,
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
          rows,
        };
      }, cursor);

      if (p === 0 && pageChunk.total > 0) total = pageChunk.total;
      privateCount += pageChunk.priv || 0;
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

    const raw = { total, privateCount, user: uiCheck.user, works };

    const syncedAt = nowBjtStr();
    const outItems = raw.works.map((w) => {
      const t = tsToBjt(w.create_time);
      return {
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
      };
    });

    const followers = toInt(raw.user.followerCount);
    const totalFavorited = toInt(raw.user.totalFavorited);
    const awemeCount = toInt(raw.user.awemeCount);
    const account = {
      followers,
      totalFavorited,
      awemeCount,
      nickname: raw.user.nickname || "",
      updatedAt: syncedAt,
      source: "douyin_creator_browser",
      notes: `抖音创作者中心实时只读同步（${syncedAt}）：粉丝 ${followers ?? "--"} / 总获赞 ${totalFavorited ?? "--"} / 公开作品 ${outItems.length}（后台共 ${raw.total}，已过滤私密 ${raw.privateCount}）`,
    };

    return {
      ok: true,
      status: "ok",
      message: `已通过抖音创作者后台实时同步 ${outItems.length} 条公开作品（过滤私密 ${raw.privateCount} 条，含播放/完播/2秒跳出/吸粉；粉丝 ${followers ?? "--"}）`,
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
          return {
            title: (titleSpan.textContent || "").trim(),
            url: (a.href || "").trim(),
            deleted: rowText.includes("已删除"),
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

      for (const r of pageData.domRows) {
        const cleanUrl = (r.url || "").split("?")[0];
        const m = metaByUrl.get(cleanUrl) || metaByTitle.get(normTitle(r.title)) || null;
        if (r.deleted || m?.isDeleted) continue;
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

    const syncedAt = nowBjtStr();
    const finderUser = raw.authData?.data?.finderUser || {};
    const followers = toInt(finderUser.fansCount ?? finderUser.followerCount);
    const outItems = [];
    for (const p of raw.posts || []) {
      const oid = String(p.objectId || p.exportId || "").trim();
      if (!oid) continue;
      const descObj = p.desc || {};
      const title = String(descObj.description || p.title || "").trim().replace(/\n+/g, " ").slice(0, 80) || `视频号作品 ${oid.slice(-6)}`;
      const t = tsToBjt(p.createTime || 0);
      const media0 = (descObj.media || [])[0] || {};
      outItems.push({
        id: `wx_oid_${oid}`,
        externalId: oid,
        platform: "wechat_channels",
        title,
        publishedAt: t.at,
        publishedDate: t.date,
        coverUrl: media0.thumbUrl || media0.coverUrl || null,
        views: toInt(p.readCount ?? p.playCount),
        likes: toInt(p.likeCount ?? p.favCount),
        collects: toInt(p.favCount),
        comments: toInt(p.commentCount),
        shares: toInt(p.forwardCount),
        recommend48h: toInt(p.likeCount),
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

    const account = {
      followers,
      totalPublished: raw.totalCount || outItems.length || null,
      nickname: finderUser.nickname || "",
      updatedAt: syncedAt,
      source: "wechat_channels_browser",
      notes: `视频号助手实时只读同步（${syncedAt}）：粉丝 ${followers ?? "--"} / 同步作品 ${outItems.length} 条`,
    };

    return {
      ok: true,
      status: "ok",
      message: `已通过视频号助手实时同步 ${outItems.length} 条作品（粉丝 ${followers ?? "--"}）`,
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
    timeout: int = 90,
) -> dict[str, Any]:
    """调用 ego-browser 只读抓取指定平台创作者后台实时数据。"""
    ego_bin = _resolve_ego_browser()
    if not ego_bin:
        return {"ok": False, "error": "未检测到 ego-browser CLI", "results": {}}

    target_list = [p for p in (platforms or ["douyin", "wechat_mp", "wechat_channels"]) if p in ("douyin", "wechat_mp", "wechat_channels")]
    if not target_list:
        return {"ok": True, "results": {}}

    fd, out_file = tempfile.mkstemp(prefix="dashboard_browser_sync_", suffix=".json")
    os.close(fd)
    try:
        cfg = {
            "platforms": target_list,
            "mpPages": max(1, int(mp_pages)),
            "dyMaxPages": max(1, int(dy_max_pages)),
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
    parser = argparse.ArgumentParser(description="通过 ego-browser 只读同步三大创作者后台数据")
    parser.add_argument(
        "--platforms",
        nargs="*",
        default=["douyin", "wechat_mp", "wechat_channels"],
        help="要同步的平台（douyin / wechat_mp / wechat_channels）",
    )
    parser.add_argument("--mp-pages", type=int, default=DEFAULT_MP_PAGES)
    parser.add_argument("--dy-pages", type=int, default=DEFAULT_DY_MAX_PAGES)
    parser.add_argument("--json", action="store_true", help="输出完整 JSON")
    args = parser.parse_args()

    t0 = time.time()
    res = sync_via_ego_browser(args.platforms, mp_pages=args.mp_pages, dy_max_pages=args.dy_pages)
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
