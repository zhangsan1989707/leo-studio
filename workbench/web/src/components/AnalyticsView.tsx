import React, { useMemo } from 'react';
import type { EpisodeSummary } from '../types';

interface Props {
  episodes: EpisodeSummary[];
  onOpenEpisode: (slug: string, tab: 'metrics') => void;
}

function avg(nums: (number | null | undefined)[]): number | null {
  const valid = nums.filter((n): n is number => typeof n === 'number' && !Number.isNaN(n));
  if (valid.length === 0) return null;
  return Number((valid.reduce((a, b) => a + b, 0) / valid.length).toFixed(1));
}

export const AnalyticsView: React.FC<Props> = ({ episodes, onOpenEpisode }) => {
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

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">双平台数据复盘</h1>
          <p className="page-subtitle">
            横向对比抖音与微信视频号的播放量、完播率、2s 跳出率，用实测数据验证短爆款 vs 深度长片策略
          </p>
        </div>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">已录入复盘数据</div>
          <div className="kpi-value">{summary.recordedCount}</div>
          <div className="kpi-hint">共 {episodes.length} 期剧集</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">短爆款 · 抖音平均完播</div>
          <div className="kpi-value" style={{ color: 'var(--accent)' }}>
            {summary.dyCompShort != null ? `${summary.dyCompShort}%` : '--'}
          </div>
          <div className="kpi-hint">48~60s 主力形态</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">短爆款 · 视频号平均完播</div>
          <div className="kpi-value" style={{ color: 'var(--green)' }}>
            {summary.wxCompShort != null ? `${summary.wxCompShort}%` : '--'}
          </div>
          <div className="kpi-hint">目标 26%~42%+</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">短爆款 · 抖音 2s 跳出率</div>
          <div
            className="kpi-value"
            style={{
              color:
                summary.dyBounceShort != null && summary.dyBounceShort <= 30
                  ? 'var(--green)'
                  : 'var(--amber)',
            }}
          >
            {summary.dyBounceShort != null ? `${summary.dyBounceShort}%` : '--'}
          </div>
          <div className="kpi-hint">红线目标 ≤30%</div>
        </div>
      </div>

      <div className="card" style={{ padding: 0, overflowX: 'auto' }}>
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
                    <div style={{ fontWeight: 600 }}>{ep.title}</div>
                    <div className="ep-slug">{ep.dirSlug}</div>
                  </td>
                  <td>
                    <span className="badge badge-neutral">
                      {ep.contentFormat === 'deep' ? '深度' : '短爆款'} · {dur}s
                    </span>
                  </td>
                  <td>
                    <div style={{ display: 'flex', gap: 4 }}>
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
                        <div style={{ fontSize: 12, marginBottom: 3 }}>{dm.completionRate}%</div>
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
                        <div style={{ fontSize: 12, marginBottom: 3 }}>{wm.completionRate}%</div>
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
    </div>
  );
};
