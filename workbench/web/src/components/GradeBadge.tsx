import React, { useState } from 'react';
import type { TopicGrade, TopicScoreCard } from '../types';

interface Props {
  scoreCard?: TopicScoreCard | null;
  fallbackGrade?: string;
  compact?: boolean;
  showLabel?: boolean;
}

const DIM_META: Array<{ key: keyof TopicScoreCard['dimensions']; label: string }> = [
  { key: 'heat', label: '时效热度' },
  { key: 'fit', label: '赛道匹配' },
  { key: 'hook', label: '爆款钩子' },
  { key: 'execution', label: '可执行性' },
];

export const GradeBadge: React.FC<Props> = ({
  scoreCard,
  fallbackGrade,
  compact = false,
  showLabel = false,
}) => {
  const [open, setOpen] = useState(false);

  const rawGrade = (scoreCard?.grade || fallbackGrade || '').toUpperCase();
  const grade: TopicGrade =
    rawGrade === 'S' || rawGrade === 'A' || rawGrade === 'B' || rawGrade === 'C' || rawGrade === 'D'
      ? rawGrade
      : 'B';

  if (!scoreCard && !fallbackGrade) return null;

  const total = scoreCard?.total;
  const label = scoreCard?.label;
  const dims = scoreCard?.dimensions;
  const reasons = scoreCard?.reasons || [];

  return (
    <span
      className="grade-badge-wrap"
      onClick={(e) => {
        if (!scoreCard) return;
        e.stopPropagation();
        setOpen((v) => !v);
      }}
      onMouseLeave={() => setOpen(false)}
    >
      <span
        className={`grade-badge grade-${grade.toLowerCase()} ${compact ? 'grade-badge-sm' : ''}`}
        title={
          scoreCard
            ? `${grade} 级 · ${total}分（${label}）— 点击查看四维拆解`
            : `${grade} 级`
        }
      >
        <span className="grade-letter">{grade}</span>
        {typeof total === 'number' && <span className="grade-score">{total}</span>}
        {showLabel && label && <span className="grade-label">{label}</span>}
      </span>

      {open && scoreCard && (
        <div className="grade-popover" onClick={(e) => e.stopPropagation()}>
          <div className="grade-popover-head">
            <span className={`grade-badge grade-${grade.toLowerCase()} grade-badge-sm`}>
              <span className="grade-letter">{grade}</span>
              <span className="grade-score">{total}</span>
            </span>
            <span className="grade-popover-title">{label}</span>
            {scoreCard.manualOverride && <span className="grade-manual-tag">人工定级</span>}
          </div>

          {dims && (
            <div className="grade-dims">
              {DIM_META.map((d) => {
                const val = dims[d.key] ?? 0;
                const pct = Math.max(0, Math.min(100, Math.round((val / 25) * 100)));
                return (
                  <div key={d.key} className="grade-dim-row">
                    <span className="grade-dim-name">{d.label}</span>
                    <span className="grade-dim-bar">
                      <span className="grade-dim-fill" style={{ width: `${pct}%` }} />
                    </span>
                    <span className="grade-dim-val">{val}/25</span>
                  </div>
                );
              })}
            </div>
          )}

          {reasons.length > 0 && (
            <ul className="grade-reasons">
              {reasons.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </span>
  );
};
