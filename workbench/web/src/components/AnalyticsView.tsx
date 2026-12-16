import React, { useMemo, useState } from 'react';
import { api } from '../api';
import type { ArticleSummary, EpisodeSummary } from '../types';

interface Props {
  episodes: EpisodeSummary[];
  articles?: ArticleSummary[];
  onOpenEpisode: (slug: string, tab: 'metrics') => void;
  onOpenArticle?: (slug: string, tab?: 'publish') => void;
  onBatchImported?: () => void;
  onToast?: (msg: string) => void;
}

function avg(nums: (number | null | undefined)[]): number | null {
  const valid = nums.filter((n): n is number => typeof n === 'number' && !Number.isNaN(n));
  if (valid.length === 0) return null;
  return Number((valid.reduce((a, b) => a + b, 0) / valid.length).toFixed(1));
}

function parseMetricNum(raw: string | undefined): number | null {
  if (!raw) return null;
  const s = raw.trim().replace(/[,%％\s]/g, '');
  if (!s || s === '-' || s === '--') return null;
  if (s.endsWith('万') || s.toLowerCase().endsWith('w')) {
    const n = Number(s.slice(0, -1));
    return Number.isNaN(n) ? null : Math.round(n * 10000);
  }
  const n = Number(s);
  return Number.isNaN(n) ? null : n;
}

export const AnalyticsView: React.FC<Props> = ({
  episodes,
  articles = [],
  onOpenEpisode,
  onOpenArticle,
  onBatchImported,
  onToast,
}) => {
  const [viewMode, setViewMode] = useState<'video' | 'mp'>('video');
  const [importOpen, setImportOpen] = useState(false);
  const [importPlat, setImportPlat] = useState<'douyin' | 'wechat'>('douyin');
  const [rawPaste, setRawPaste] = useState('');
  const [importing, setImporting] = useState(false);

  const parsedRows = useMemo(() => {
    const lines = rawPaste
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean);
    const out: Array<{
      matched: EpisodeSummary | null;
      query: string;
      views: number | null;
      completionRate: number | null;
      fiveSecRate: number | null;
      twoSecBounce: number | null;
      likes: number | null;
      shares: number | null;
      comments: number | null;
    }> = [];

    for (const line of lines) {
      const cols = line.includes('\t')
        ? line.split('\t').map((c) => c.trim())
        : line.split(/[,，]/).map((c) => c.trim());
      if (cols.length < 2) continue;
      const q = cols[0].toLowerCase();
      if (q === 'slug' || q === '标题' || q === '剧集' || q === '作品') continue;
      const matched =
        episodes.find((e) => e.dirSlug.toLowerCase() === q || e.slug.toLowerCase() === q) ||
        episodes.find(
          (e) =>
            e.title.toLowerCase().includes(q) ||
            (q.length >= 4 && q.includes(e.title.toLowerCase().slice(0, 8)))
        ) ||
        null;
      out.push({
        matched,
        query: cols[0],
        views: parseMetricNum(cols[1]),
        completionRate: parseMetricNum(cols[2]),
        fiveSecRate: parseMetricNum(cols[3]),
        twoSecBounce: parseMetricNum(cols[4]),
        likes: parseMetricNum(cols[5]),
        shares: parseMetricNum(cols[6]),
        comments: parseMetricNum(cols[7]),
      });
    }
    return out;
  }, [rawPaste, episodes]);

  const matchedRows = useMemo(() => parsedRows.filter((r) => r.matched), [parsedRows]);

  const handleBatchImport = async () => {
    if (matchedRows.length === 0) return;
    setImporting(true);
    try {
      const payload = matchedRows.map((r) => ({
        slug: r.matched!.dirSlug,
        views: r.views,
        completionRate: r.completionRate,
        fiveSecRate: r.fiveSecRate,
        twoSecBounce: r.twoSecBounce,
        likes: r.likes,
        shares: r.shares,
        comments: r.comments,
      }));
      const res = await api.batchImportMetrics(importPlat, payload);
      setRawPaste('');
      setImportOpen(false);
      onBatchImported?.();
      onToast?.(`✅ 已批量导入 ${res.updatedCount} 期${importPlat === 'douyin' ? '抖音' : '视频号'}复盘数据`);
    } catch (err: any) {
      onToast?.(`❌ 导入失败：${err.message}`);
    } finally {
      setImporting(false);
    }
  };

  const summary = useMemo(() => {
    const shortEps = episodes.filter((e) => e.contentFormat !== 'deep');
    const deepEps = episodes.filter((e) => e.contentFormat === 'deep');
    return {
      dyCompShort: avg(shortEps.map((e) => e.meta.metrics.douyin.completionRate)),
      wxCompShort: avg(shortEps.map((e) => e.meta.metrics.wechat.completionRate)),
      dyBounceShort: avg(shortEps.map((e) => e.meta.metrics.douyin.twoSecBounce)),
      dyCompDeep: avg(deepEps.map((e) => e.meta.metrics.douyin.completionRate)),
      wxCompDeep: avg(deepEps.map((e) => e.meta.metrics.wechat.completionRate)),
      recordedCount: episodes.filter(
        (e) =>
          e.meta.metrics.douyin.views != null ||
          e.meta.metrics.wechat.views != null ||
          e.meta.metrics.douyin.completionRate != null ||
          e.meta.metrics.wechat.completionRate != null
      ).length,
    };
  }, [episodes]);

  const mpStats = useMemo(() => {
    const withRev = articles.filter((a) => typeof a.meta.metrics.revenueYuan === 'number');
    const totalRev = withRev.reduce((s, a) => s + (a.meta.metrics.revenueYuan || 0), 0);
    const bigtechRpm = avg(articles.filter((a) => a.track === 'bigtech_capital').map((a) => a.meta.metrics.rpm));
    const toolsRpm = avg(articles.filter((a) => a.track === 'ai_tools_config').map((a) => a.meta.metrics.rpm));
    const breakthroughCount = articles.filter(
      (a) =>
        (a.meta.metrics.recommend48h || 0) >= 100 ||
        (a.meta.metrics.shares48h || 0) >= 5 ||
        (a.meta.metrics.collects48h || 0) >= 3
    ).length;
    return { totalRev: Number(totalRev.toFixed(2)), bigtechRpm, toolsRpm, breakthroughCount };
  }, [articles]);

  return (
    <div>
      {/* Scheme A 统一顶栏 */}
      <div className="dash-topbar">
        <div className="dash-topbar-left">
          <div className="dash-topbar-title-group">
            <h1 className="dash-topbar-title">三平台复盘</h1>
            <span className="dash-date-chip">
              已录入 {summary.recordedCount}/{episodes.length} 期视频 · {articles.length} 篇图文
            </span>
          </div>
          <div className="dash-seg" role="tablist">
            <button
              className={`dash-seg-btn ${viewMode === 'video' ? 'active' : ''}`}
              onClick={() => setViewMode('video')}
            >
              视频双平台 ({episodes.length})
            </button>
            <button
              className={`dash-seg-btn ${viewMode === 'mp' ? 'active' : ''}`}
              onClick={() => setViewMode('mp')}
            >
              公众号流量主 ({articles.length})
            </button>
          </div>
        </div>
        <div className="header-actions">
          {viewMode === 'video' && (
            <button
              className={`btn btn-sm ${importOpen ? 'btn-primary' : ''}`}
              onClick={() => setImportOpen((v) => !v)}
            >
              {importOpen ? '收起批量导入' : '批量粘贴导入'}
            </button>
          )}
        </div>
      </div>

      {viewMode === 'mp' ? (
        <>
          <div className="wb-kpi-strip">
            <div className="wb-kpi-tile">
              <div className="wb-kpi-label">已记录流量主总收入</div>
              <div className="wb-kpi-val">¥{mpStats.totalRev}</div>
              <div className="wb-kpi-sub">共 {articles.length} 篇公众号文章</div>
            </div>
            <div className="wb-kpi-tile">
              <div className="wb-kpi-label">深度热点平均 RPM</div>
              <div className="wb-kpi-val">
                {mpStats.bigtechRpm != null ? `¥${mpStats.bigtechRpm}` : '--'}
              </div>
              <div className="wb-kpi-sub">目标 6–12 元 / 千读</div>
            </div>
            <div className="wb-kpi-tile">
              <div className="wb-kpi-label">工具实测平均 RPM</div>
              <div className="wb-kpi-val">
                {mpStats.toolsRpm != null ? `¥${mpStats.toolsRpm}` : '--'}
              </div>
              <div className="wb-kpi-sub">搜一搜 3–6 个月长尾</div>
            </div>
            <div className="wb-kpi-tile">
              <div className="wb-kpi-label">48h 突破一级池</div>
              <div className="wb-kpi-val">{mpStats.breakthroughCount}</div>
              <div className="wb-kpi-sub">推荐≥100 / 转发≥5 / 收藏≥3</div>
            </div>
          </div>

          <div className="card p-0 overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>文章</th>
                  <th>轨道 / 级别</th>
                  <th>排期 (BJT)</th>
                  <th>48h 推荐</th>
                  <th>48h 转发 / 收藏</th>
                  <th>7d 搜一搜</th>
                  <th>单篇收入</th>
                  <th>RPM (元/千读)</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {articles.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="text-center text-muted p-24">
                      暂无公众号文章记录
                    </td>
                  </tr>
                ) : (
                  articles.map((art) => {
                    const m = art.meta.metrics;
                    return (
                      <tr key={art.slug}>
                        <td>
                          <div className="fw-medium">{art.title}</div>
                          <div className="ep-slug">{art.slug}</div>
                        </td>
                        <td>
                          <span className="badge badge-neutral">
                            {art.track === 'bigtech_capital' ? '深度热点' : '工具实测'} · {art.tier}级
                          </span>
                        </td>
                        <td className="text-xs text-muted">{art.scheduleDateBjt || '--'}</td>
                        <td>{m.recommend48h != null ? m.recommend48h : '--'}</td>
                        <td>
                          {m.shares48h != null || m.collects48h != null
                            ? `${m.shares48h ?? '-'} / ${m.collects48h ?? '-'}`
                            : '--'}
                        </td>
                        <td>{m.search7d != null ? m.search7d : '--'}</td>
                        <td>{m.revenueYuan != null ? `¥${m.revenueYuan}` : '--'}</td>
                        <td>
                          {m.rpm != null ? (
                            <span className={`badge ${m.rpm >= 6 ? 'badge-ok' : 'badge-neutral'}`}>
                              ¥{m.rpm}
                            </span>
                          ) : (
                            '--'
                          )}
                        </td>
                        <td>
                          <button
                            className="btn btn-sm"
                            onClick={() => onOpenArticle?.(art.slug, 'publish')}
                          >
                            录入 / 编辑
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <>

      {importOpen && (
        <div className="card mb-16 flex-col gap-12">
          <div className="flex justify-between items-center flex-wrap gap-8">
            <div className="fw-strong">粘贴创作者中心数据（支持 Tab / 逗号分隔，自动识别「万」和「%」）</div>
            <div className="pill-group">
              <button
                className={`filter-pill ${importPlat === 'douyin' ? 'active-douyin' : ''}`}
                onClick={() => setImportPlat('douyin')}
              >
                📡 导入到抖音
              </button>
              <button
                className={`filter-pill ${importPlat === 'wechat' ? 'active-wechat' : ''}`}
                onClick={() => setImportPlat('wechat')}
              >
                💬 导入到视频号
              </button>
            </div>
          </div>
          <div className="text-xs text-muted">
            列顺序：<code>slug或标题关键词, 播放量, 完播率%, 5s完播%, 2s跳出%, 点赞, 转发, 评论</code>（后面列可省略）
          </div>
          <textarea
            className="textarea textarea-mono"
            style={{ minHeight: 110 }}
            placeholder={'例如：\ncli-anything-github, 9018, 28.4%, 49.6%, 28.3%, 195, 42, 18\nwatermarks-remover-ai, 1.2万, 32.1%, 46.0%, 26.5%, 240'}
            value={rawPaste}
            onChange={(e) => setRawPaste(e.target.value)}
          />
          <div className="flex justify-between items-center flex-wrap gap-8">
            <div className="text-sm text-muted">
              已识别 {parsedRows.length} 行，成功匹配剧集{' '}
              <strong style={{ color: matchedRows.length > 0 ? 'var(--green)' : 'var(--muted)' }}>
                {matchedRows.length}
              </strong>{' '}
              条
              {parsedRows.length > matchedRows.length && (
                <span className="text-amber">
                  （{parsedRows.length - matchedRows.length} 条未匹配到 slug/标题）
                </span>
              )}
            </div>
            <button
              className="btn btn-primary"
              disabled={importing || matchedRows.length === 0}
              onClick={handleBatchImport}
            >
              {importing ? '写入中...' : `⚡ 一键写入 ${matchedRows.length} 条复盘数据`}
            </button>
          </div>
        </div>
      )}

      <div className="wb-kpi-strip">
        <div className="wb-kpi-tile">
          <div className="wb-kpi-label">已录入复盘数据</div>
          <div className="wb-kpi-val">{summary.recordedCount}</div>
          <div className="wb-kpi-sub">共 {episodes.length} 期剧集</div>
        </div>
        <div className="wb-kpi-tile">
          <div className="wb-kpi-label">短爆款 · 抖音平均完播</div>
          <div className="wb-kpi-val">
            {summary.dyCompShort != null ? `${summary.dyCompShort}%` : '--'}
          </div>
          <div className="wb-kpi-sub">48~60s 主力形态</div>
        </div>
        <div className="wb-kpi-tile">
          <div className="wb-kpi-label">短爆款 · 视频号平均完播</div>
          <div className="wb-kpi-val">
            {summary.wxCompShort != null ? `${summary.wxCompShort}%` : '--'}
          </div>
          <div className="wb-kpi-sub">目标 26%~42%+</div>
        </div>
        <div className="wb-kpi-tile">
          <div className="wb-kpi-label">短爆款 · 抖音 2s 跳出率</div>
          <div
            className="wb-kpi-val"
            style={{
              color:
                summary.dyBounceShort != null && summary.dyBounceShort <= 30
                  ? 'var(--green)'
                  : 'var(--amber)',
            }}
          >
            {summary.dyBounceShort != null ? `${summary.dyBounceShort}%` : '--'}
          </div>
          <div className="wb-kpi-sub">红线目标 ≤30%</div>
        </div>
      </div>

      <div className="card p-0 overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th>剧集</th>
              <th>形态 / 时长</th>
              <th>发布状态</th>
              <th>抖音播放</th>
              <th>抖音完播率</th>
              <th>抖音 2s 跳出</th>
              <th>视频号播放</th>
              <th>视频号完播率</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {episodes.map((ep) => {
              const dm = ep.meta.metrics.douyin;
              const wm = ep.meta.metrics.wechat;
              const dur = ep.render.actualDurationSec ?? ep.estDurationSec;
              return (
                <tr key={ep.dirSlug}>
                  <td>
                    <div className="fw-medium">{ep.title}</div>
                    <div className="ep-slug">{ep.dirSlug}</div>
                  </td>
                  <td>
                    <span className="badge badge-neutral">
                      {ep.contentFormat === 'deep' ? '深度' : '短爆款'} · {dur}s
                    </span>
                  </td>
                  <td>
                    <div className="flex gap-4">
                      <span className={`badge ${ep.meta.platforms.douyin.published ? 'badge-ok' : 'badge-neutral'}`}>
                        抖
                      </span>
                      <span className={`badge ${ep.meta.platforms.wechat.published ? 'badge-ok' : 'badge-neutral'}`}>
                        微
                      </span>
                    </div>
                  </td>
                  <td>{dm.views != null ? dm.views.toLocaleString() : '--'}</td>
                  <td style={{ minWidth: 110 }}>
                    {dm.completionRate != null ? (
                      <div>
                        <div className="text-sm mb-4">{dm.completionRate}%</div>
                        <div className="bar-track">
                          <div
                            className="bar-fill"
                            style={{
                              width: `${Math.min(100, dm.completionRate)}%`,
                              background: 'var(--accent)',
                            }}
                          />
                        </div>
                      </div>
                    ) : (
                      '--'
                    )}
                  </td>
                  <td>
                    {dm.twoSecBounce != null ? (
                      <span className={`badge ${dm.twoSecBounce <= 30 ? 'badge-ok' : 'badge-err'}`}>
                        {dm.twoSecBounce}%
                      </span>
                    ) : (
                      '--'
                    )}
                  </td>
                  <td>{wm.views != null ? wm.views.toLocaleString() : '--'}</td>
                  <td style={{ minWidth: 110 }}>
                    {wm.completionRate != null ? (
                      <div>
                        <div className="text-sm mb-4">{wm.completionRate}%</div>
                        <div className="bar-track">
                          <div
                            className="bar-fill"
                            style={{
                              width: `${Math.min(100, wm.completionRate)}%`,
                              background: 'var(--green)',
                            }}
                          />
                        </div>
                      </div>
                    ) : (
                      '--'
                    )}
                  </td>
                  <td>
                    <button
                      className="btn btn-sm"
                      onClick={() => onOpenEpisode(ep.dirSlug, 'metrics')}
                    >
                      录入 / 编辑
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
        </>
      )}
    </div>
  );
};
