import React from 'react';
import type { EpisodeMeta } from '../../types';

interface Props {
  metaDraft: EpisodeMeta;
  onChange: (next: EpisodeMeta) => void;
  onSave: (next: EpisodeMeta) => void;
}

export const MetricsTab: React.FC<Props> = ({ metaDraft, onChange, onSave }) => {
  return (
    <div className="flex-col gap-16">
      <div className="form-grid-2">
        {(
          [
            ['douyin', '🎵 抖音实测数据'],
            ['wechat', '💚 微信视频号实测数据'],
          ] as const
        ).map(([plat, title]) => {
          const m = metaDraft.metrics[plat];
          const setField = (k: keyof typeof m, raw: string) => {
            const valNum = raw.trim() === '' ? null : Number(raw);
            onChange({
              ...metaDraft,
              metrics: {
                ...metaDraft.metrics,
                [plat]: { ...m, [k]: Number.isNaN(valNum) ? null : valNum },
              },
            });
          };
          return (
            <div className="card flex-col gap-12" key={plat}>
              <h3 className="m-0 text-md">{title}</h3>
              <div className="form-grid-2">
                <label className="field">
                  <span className="field-label">播放量</span>
                  <input
                    type="number"
                    className="input"
                    placeholder="如 15800"
                    value={m.views ?? ''}
                    onChange={(e) => setField('views', e.target.value)}
                  />
                </label>
                <label className="field">
                  <span className="field-label">完播率 (%)</span>
                  <input
                    type="number"
                    step="0.1"
                    className="input"
                    placeholder="如 34.5"
                    value={m.completionRate ?? ''}
                    onChange={(e) => setField('completionRate', e.target.value)}
                  />
                </label>
                <label className="field">
                  <span className="field-label">5s 完播率 (%)</span>
                  <input
                    type="number"
                    step="0.1"
                    className="input"
                    placeholder="目标 45~52"
                    value={m.fiveSecRate ?? ''}
                    onChange={(e) => setField('fiveSecRate', e.target.value)}
                  />
                </label>
                <label className="field">
                  <span className="field-label">2s 跳出率 (%)</span>
                  <input
                    type="number"
                    step="0.1"
                    className="input"
                    placeholder="红线 ≤30"
                    value={m.twoSecBounce ?? ''}
                    onChange={(e) => setField('twoSecBounce', e.target.value)}
                  />
                </label>
                <label className="field">
                  <span className="field-label">点赞数</span>
                  <input
                    type="number"
                    className="input"
                    value={m.likes ?? ''}
                    onChange={(e) => setField('likes', e.target.value)}
                  />
                </label>
                <label className="field">
                  <span className="field-label">转发数</span>
                  <input
                    type="number"
                    className="input"
                    value={m.shares ?? ''}
                    onChange={(e) => setField('shares', e.target.value)}
                  />
                </label>
              </div>
            </div>
          );
        })}
      </div>

      <div className="card flex-col gap-10">
        <label className="field">
          <span className="field-label">本期复盘笔记（为什么爆了 / 哪里掉了完播 / 下期如何改）</span>
          <textarea
            className="textarea"
            style={{ minHeight: 110 }}
            placeholder="例如：前 3 秒实机演示拉高了 5s 完播率，第 5 镜收藏胶囊显著提升互动..."
            value={metaDraft.notes || ''}
            onChange={(e) => onChange({ ...metaDraft, notes: e.target.value })}
          />
        </label>
        <div className="flex justify-end">
          <button className="btn btn-primary" onClick={() => onSave(metaDraft)}>
            💾 保存复盘数据
          </button>
        </div>
      </div>
    </div>
  );
};
