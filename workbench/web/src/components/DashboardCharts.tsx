import React, { useMemo, useState } from 'react';
import type { DashboardCategoryStat, DashboardDailyPoint, DashboardItem } from '../types';

export function formatCompact(n: number | null | undefined): string {
  if (n == null || Number.isNaN(n)) return '--';
  const abs = Math.abs(n);
  if (abs >= 100000000) return `${(n / 100000000).toFixed(1)}亿`;
  if (abs >= 10000) return `${(n / 10000).toFixed(1)}万`;
  return n.toLocaleString();
}

export const CategoryBarChart: React.FC<{
  categories: DashboardCategoryStat[];
}> = ({ categories }) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const useFpk = useMemo(() => categories.some((c) => c.followersPer1kViews != null), [categories]);

  const rows = useMemo(() => {
    return categories.map((c) => ({
      ...c,
      metricVal: useFpk ? (c.followersPer1kViews ?? 0) : c.avgWeightedScore,
    }));
  }, [categories, useFpk]);

  const maxVal = Math.max(1, ...rows.map((r) => r.metricVal));

  if (rows.length === 0) {
    return <div className="text-muted text-sm p-20 text-center">暂无分类统计数据</div>;
  }

  return (
    <div className="dash-chart-box">
      <div className="flex justify-between items-center mb-10">
        <div className="fw-medium">
          {useFpk ? '各分类 · 每千播放涨粉对比' : '各分类 · 平均综合互动分对比（补录播放与涨粉后自动切换为每千播放涨粉）'}
        </div>
        <span className="text-xs text-muted">悬停查看明细</span>
      </div>
      <div className="flex-col gap-10">
        {rows.map((r, idx) => {
          const pct = Math.max(3, Math.round((r.metricVal / maxVal) * 100));
          const isHover = hoverIdx === idx;
          return (
            <div
              key={r.name}
              className={`dash-bar-row ${isHover ? 'hover' : ''}`}
              onMouseEnter={() => setHoverIdx(idx)}
              onMouseLeave={() => setHoverIdx(null)}
            >
              <div className="dash-bar-label">
                <span className="dash-color-dot" style={{ background: r.color }} />
                <span className="fw-medium">{r.name}</span>
                <span className="text-xs text-muted">({r.count})</span>
              </div>
              <div className="dash-bar-track">
                <div
                  className="dash-bar-fill"
                  style={{ width: `${pct}%`, background: r.color }}
                />
              </div>
              <div className="dash-bar-val font-mono">
                {useFpk
                  ? r.followersPer1kViews != null
                    ? `${r.followersPer1kViews}`
                    : '--'
                  : r.avgWeightedScore}
              </div>
              {isHover && (
                <div className="dash-inline-tooltip">
                  <strong>{r.name}</strong> · 作品 {r.count} 条 · 播放/阅读 {formatCompact(r.views)} · 涨粉{' '}
                  {formatCompact(r.followersGain)} · 互动 {formatCompact(r.interactions)}
                  {r.medianCompletionRate != null ? ` · 中位完播 ${r.medianCompletionRate}%` : ''}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

export const DailyTrendChart: React.FC<{
  points: DashboardDailyPoint[];
}> = ({ points }) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [metric, setMetric] = useState<'views' | 'interactions' | 'followers'>('views');

  const hasViews = points.some((p) => p.views != null || p.deltaViews != null);
  const hasFollowers = points.some((p) => p.followersGain != null || p.deltaFollowers != null);
  const effectiveMetric =
    metric === 'views' && !hasViews ? 'interactions' : metric === 'followers' && !hasFollowers ? 'interactions' : metric;

  if (points.length === 0) {
    return (
      <div className="card p-24 text-center text-muted">
        暂无每日快照记录。点击右上角「一键同步数据」保存今日快照，连续 2 天后即可在此查看每日新增趋势。
      </div>
    );
  }

  const values = points.map((p) => {
    if (effectiveMetric === 'views') return p.deltaViews ?? p.views ?? 0;
    if (effectiveMetric === 'followers') return p.deltaFollowers ?? p.followersGain ?? 0;
    return p.deltaInteractions ?? p.interactions ?? 0;
  });
  const maxVal = Math.max(1, ...values.map((v) => Math.abs(v)));
  const W = 680;
  const H = 200;
  const padL = 46;
  const padR = 16;
  const padT = 18;
  const padB = 30;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;
  const stepX = points.length > 1 ? innerW / (points.length - 1) : innerW / 2;

  const coords = points.map((p, i) => {
    const val = values[i];
    const x = points.length > 1 ? padL + i * stepX : padL + innerW / 2;
    const y = padT + innerH - (Math.max(0, val) / maxVal) * innerH;
    return { x, y, val, point: p };
  });

  const polyPoints = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ');
  const active = hoverIdx != null ? coords[hoverIdx] : null;

  return (
    <div className="card">
      <div className="flex justify-between items-center flex-wrap gap-8 mb-14">
        <div>
          <div className="fw-medium">每日快照趋势（最近 {points.length} 天）</div>
          <div className="text-xs text-muted mt-2">
            {points.length >= 2 ? '优先展示日增变化（今日快照 - 上一快照）' : '单日快照基准（次日同步后切换为日增曲线）'}
          </div>
        </div>
        <div className="pill-group">
          <button
            className={`filter-pill ${effectiveMetric === 'views' ? 'active' : ''}`}
            disabled={!hasViews}
            onClick={() => setMetric('views')}
          >
            播放/阅读
          </button>
          <button
            className={`filter-pill ${effectiveMetric === 'interactions' ? 'active' : ''}`}
            onClick={() => setMetric('interactions')}
          >
            互动总量
          </button>
          <button
            className={`filter-pill ${effectiveMetric === 'followers' ? 'active' : ''}`}
            disabled={!hasFollowers}
            onClick={() => setMetric('followers')}
          >
            涨粉数
          </button>
        </div>
      </div>

      <div className="dash-svg-wrap">
        <svg viewBox={`0 0 ${W} ${H}`} className="dash-svg">
          {[0, 0.5, 1].map((t) => {
            const y = padT + innerH * (1 - t);
            return (
              <g key={t}>
                <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="var(--border)" strokeDasharray="3 3" />
                <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10" fill="var(--muted)">
                  {formatCompact(Math.round(maxVal * t))}
                </text>
              </g>
            );
          })}

          {coords.length > 1 && (
            <polyline fill="none" stroke="var(--accent)" strokeWidth="2.2" points={polyPoints} />
          )}

          {coords.map((c, idx) => (
            <g
              key={c.point.date}
              className="cursor-pointer"
              onMouseEnter={() => setHoverIdx(idx)}
              onMouseLeave={() => setHoverIdx(null)}
            >
              <rect
                x={c.x - 12}
                y={padT}
                width={24}
                height={innerH}
                fill="transparent"
              />
              <circle
                cx={c.x}
                cy={c.y}
                r={hoverIdx === idx ? 5.5 : 3.5}
                fill={hoverIdx === idx ? 'var(--accent)' : 'var(--bg)'}
                stroke="var(--accent)"
                strokeWidth="2"
              />
              {(points.length <= 10 || idx === 0 || idx === points.length - 1 || idx % Math.ceil(points.length / 6) === 0) && (
                <text x={c.x} y={H - 8} textAnchor="middle" fontSize="10" fill="var(--muted)">
                  {c.point.date.slice(5)}
                </text>
              )}
            </g>
          ))}
        </svg>

        {active && (
          <div className="dash-chart-tip">
            <span className="font-mono fw-strong">{active.point.date}</span>
            <span>播放/阅读：{formatCompact(active.point.views)}{active.point.deltaViews != null ? ` (日增 ${active.point.deltaViews >= 0 ? '+' : ''}${formatCompact(active.point.deltaViews)})` : ''}</span>
            <span>互动：{formatCompact(active.point.interactions)}{active.point.deltaInteractions != null ? ` (日增 ${active.point.deltaInteractions >= 0 ? '+' : ''}${formatCompact(active.point.deltaInteractions)})` : ''}</span>
            {active.point.followersGain != null && (
              <span>涨粉：{formatCompact(active.point.followersGain)}</span>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

export const PerformanceScatterChart: React.FC<{
  items: DashboardItem[];
  onSelectItem: (item: DashboardItem) => void;
}> = ({ items, onSelectItem }) => {
  const [hoverId, setHoverId] = useState<string | null>(null);

  const hasFpk = useMemo(
    () => items.some((x) => x.views != null && x.views > 0 && x.followersPer1kViews != null),
    [items]
  );

  const points = useMemo(() => {
    return items
      .map((item) => {
        const xVal = item.views ?? item.interactions ?? 0;
        const yVal = hasFpk
          ? item.followersPer1kViews
          : item.engagementRate != null
          ? item.engagementRate
          : item.weightedScore;
        if (yVal == null) return null;
        return { item, xVal, yVal };
      })
      .filter((p): p is { item: DashboardItem; xVal: number; yVal: number } => p !== null && (p.xVal > 0 || p.yVal > 0));
  }, [items, hasFpk]);

  if (points.length === 0) {
    return (
      <div className="card p-24 text-center text-muted">
        暂无足够数据绘制散点图（需至少 1 条带播放或互动数据的作品）。
      </div>
    );
  }

  const maxX = Math.max(1, ...points.map((p) => p.xVal));
  const maxY = Math.max(1, ...points.map((p) => p.yVal));
  const sortedX = [...points.map((p) => p.xVal)].sort((a, b) => a - b);
  const sortedY = [...points.map((p) => p.yVal)].sort((a, b) => a - b);
  const medX = sortedX[Math.floor(sortedX.length / 2)];
  const medY = sortedY[Math.floor(sortedY.length / 2)];

  const W = 680;
  const H = 260;
  const padL = 52;
  const padR = 20;
  const padT = 18;
  const padB = 34;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;

  const toX = (v: number) => padL + (v / maxX) * innerW;
  const toY = (v: number) => padT + innerH - (v / maxY) * innerH;

  const hovered = points.find((p) => `${p.item.platform}:${p.item.id}` === hoverId) || null;
  const xLabel = items.some((i) => i.views != null) ? '播放 / 阅读量' : '总互动量';
  const yLabel = hasFpk ? '每千播放涨粉' : items.some((i) => i.engagementRate != null) ? '互动率 (%)' : '综合互动分';

  return (
    <div className="card">
      <div className="flex justify-between items-center flex-wrap gap-8 mb-14">
        <div>
          <div className="fw-medium">作品效率分布散点图（横轴：{xLabel} · 纵轴：{yLabel}）</div>
          <div className="text-xs text-muted mt-2">虚线为当前样本中位数基准 · 点击任意圆点查看单条作品详情</div>
        </div>
      </div>

      <div className="dash-svg-wrap">
        <svg viewBox={`0 0 ${W} ${H}`} className="dash-svg">
          {/* Grid */}
          {[0, 0.5, 1].map((t) => (
            <g key={`y-${t}`}>
              <line x1={padL} y1={padT + innerH * (1 - t)} x2={W - padR} y2={padT + innerH * (1 - t)} stroke="var(--border)" strokeDasharray="3 3" />
              <text x={padL - 8} y={padT + innerH * (1 - t) + 4} textAnchor="end" fontSize="10" fill="var(--muted)">
                {(maxY * t).toFixed(maxY >= 10 ? 0 : 1)}
              </text>
            </g>
          ))}
          {[0, 0.5, 1].map((t) => (
            <text key={`x-${t}`} x={padL + innerW * t} y={H - 10} textAnchor="middle" fontSize="10" fill="var(--muted)">
              {formatCompact(Math.round(maxX * t))}
            </text>
          ))}

          {/* Median crosshairs */}
          <line x1={toX(medX)} y1={padT} x2={toX(medX)} y2={padT + innerH} stroke="var(--accent)" strokeOpacity="0.45" strokeDasharray="4 4" />
          <line x1={padL} y1={toY(medY)} x2={W - padR} y2={toY(medY)} stroke="var(--accent)" strokeOpacity="0.45" strokeDasharray="4 4" />

          {points.map((p) => {
            const key = `${p.item.platform}:${p.item.id}`;
            const isHover = hoverId === key;
            return (
              <circle
                key={key}
                cx={toX(p.xVal)}
                cy={toY(p.yVal)}
                r={isHover ? 7.5 : 5}
                fill={p.item.categoryColor}
                fillOpacity={isHover ? 1 : 0.82}
                stroke={isHover ? 'var(--text)' : 'var(--bg)'}
                strokeWidth={isHover ? 2 : 1.2}
                className="cursor-pointer"
                onMouseEnter={() => setHoverId(key)}
                onMouseLeave={() => setHoverId(null)}
                onClick={() => onSelectItem(p.item)}
              />
            );
          })}
        </svg>

        {hovered && (
          <div className="dash-chart-tip">
            <span className="dash-color-dot" style={{ background: hovered.item.categoryColor }} />
            <span className="fw-strong">{hovered.item.title.slice(0, 32)}</span>
            <span>{xLabel}：{formatCompact(hovered.xVal)}</span>
            <span>{yLabel}：{hovered.yVal}</span>
            <span className="text-muted">[{hovered.item.category}]</span>
          </div>
        )}
      </div>
    </div>
  );
};
