import React, { useEffect, useState } from 'react';
import type { SceneTypeInfo } from '../../types';

interface Props {
  scene: Record<string, any>;
  idx: number;
  total: number;
  actualSec?: number;
  sceneTypes: SceneTypeInfo[];
  onPatchScene: (idx: number, patch: Record<string, any>) => void;
  onMove: (idx: number, dir: -1 | 1) => void;
  onDelete: (idx: number) => void;
}

/** React.memo 隔离的单个分镜卡片：编辑本镜口播/visual 时，其余分镜 0 重渲染。 */
export const SceneCard: React.FC<Props> = React.memo(({
  scene: sc,
  idx,
  total,
  actualSec,
  sceneTypes,
  onPatchScene,
  onMove,
  onDelete,
}) => {
  const [visOpen, setVisOpen] = useState(false);
  const [visDraft, setVisDraft] = useState<string | null>(null);
  const [visErr, setVisErr] = useState<string | null>(null);

  const vis = sc.visual || {};
  const narLen = String(sc.narration || '').replace(/\s+/g, '').length;
  const isFirst = idx === 0;
  const isOutro = sc.type === 'outro';
  const narWarn = (isFirst && narLen > 55) || (isOutro && narLen > 35);

  // 分镜顺序或身份变化时重置局部 JSON 草稿
  useEffect(() => {
    setVisDraft(null);
    setVisErr(null);
  }, [sc.id, idx]);

  const patchVisual = (vPatch: Record<string, any>) => {
    setVisDraft(null);
    setVisErr(null);
    onPatchScene(idx, { visual: { ...vis, ...vPatch } });
  };

  return (
    <div className="scene-card">
      <div className="scene-card-header">
        <div className="flex items-center gap-8 flex-wrap">
          <span className="badge badge-accent">#{idx + 1}</span>
          <select
            className="select input-compact"
            style={{ width: 195 }}
            value={sc.type || 'hook'}
            onChange={(e) => onPatchScene(idx, { type: e.target.value })}
          >
            {sceneTypes.map((st) => (
              <option key={st.id} value={st.id}>{st.label}</option>
            ))}
          </select>
          <input
            className="input input-compact textarea-mono"
            style={{ width: 165 }}
            value={sc.id || ''}
            onChange={(e) => onPatchScene(idx, { id: e.target.value })}
          />
          {actualSec != null && <span className="badge badge-info">实测 {actualSec}s</span>}
        </div>

        <div className="flex gap-4">
          <button className="btn btn-sm btn-ghost" onClick={() => onMove(idx, -1)} disabled={idx === 0}>↑</button>
          <button className="btn btn-sm btn-ghost" onClick={() => onMove(idx, 1)} disabled={idx === total - 1}>↓</button>
          <button
            className="btn btn-sm"
            onClick={() => {
              const next = !visOpen;
              setVisOpen(next);
              if (!next) { setVisDraft(null); setVisErr(null); }
            }}
          >
            {visOpen ? '收起 visual JSON' : '{ } visual JSON'}
          </button>
          <button className="btn btn-sm btn-danger" onClick={() => onDelete(idx)}>删</button>
        </div>
      </div>

      <label className="field">
        <span className="field-label">
          <span>配音口播 (narration)</span>
          <span className={narWarn ? 'text-red' : 'text-muted'}>
            {narLen} 字{isFirst ? '（首镜红线 ≤55字）' : isOutro ? '（片尾红线 ≤35字）' : ''}
          </span>
        </span>
        <textarea
          className="textarea"
          style={{ minHeight: 62 }}
          value={sc.narration || ''}
          onChange={(e) => onPatchScene(idx, { narration: e.target.value })}
        />
      </label>

      <div className="form-grid-3">
        <label className="field">
          <span className="field-label">角标 (kicker)</span>
          <input className="input" value={vis.kicker || ''} onChange={(e) => patchVisual({ kicker: e.target.value })} />
        </label>
        <label className="field">
          <span className="field-label">高亮黄词 (逗号分隔)</span>
          <input
            className="input"
            value={(vis.emphasis || []).join('，')}
            onChange={(e) => patchVisual({ emphasis: e.target.value.split(/[,，]/).map((s) => s.trim()).filter(Boolean) })}
          />
        </label>
        <label className="field">
          <span className="field-label">警示红词 (逗号分隔)</span>
          <input
            className="input"
            value={(vis.redWords || []).join('，')}
            onChange={(e) => patchVisual({ redWords: e.target.value.split(/[,，]/).map((s) => s.trim()).filter(Boolean) })}
          />
        </label>
      </div>

      {sc.type === 'video' && (
        <div className="card-subtle flex-col gap-8">
          <div className="form-grid-2">
            <label className="field">
              <span className="field-label">视频相对路径 (public/ 下)</span>
              <input className="input" value={vis.video?.src || ''} onChange={(e) => patchVisual({ video: { ...(vis.video || {}), src: e.target.value } })} />
            </label>
            <label className="field">
              <span className="field-label">画幅布局</span>
              <select className="select" value={vis.video?.layout || 'fullscreen'} onChange={(e) => patchVisual({ video: { ...(vis.video || {}), layout: e.target.value } })}>
                <option value="fullscreen">fullscreen · 9:16 满屏沉浸</option>
                <option value="framed">framed · 卡片画框</option>
              </select>
            </label>
          </div>
          <label className="field">
            <span className="field-label">Veo / Flow 镜头提示词 (placeholderPrompt)</span>
            <input className="input" value={vis.video?.placeholderPrompt || ''} onChange={(e) => patchVisual({ video: { ...(vis.video || {}), placeholderPrompt: e.target.value } })} />
          </label>
        </div>
      )}

      {sc.type === 'outro' && (
        <div className="form-grid-2">
          <label className="field">
            <span className="field-label">结尾互动反问 (question)</span>
            <input className="input" value={vis.question || ''} onChange={(e) => patchVisual({ question: e.target.value })} />
          </label>
          <label className="field">
            <span className="field-label">引导行动 (cta)</span>
            <input className="input" value={vis.cta || ''} onChange={(e) => patchVisual({ cta: e.target.value })} />
          </label>
        </div>
      )}

      {visOpen && (
        <div className="field">
          <span className="field-label">
            <span>分镜 visual JSON（完整字段自由编辑）</span>
            {visErr && <span className="text-red">{visErr}</span>}
          </span>
          <textarea
            className="textarea textarea-mono"
            style={{ minHeight: 180 }}
            value={visDraft ?? JSON.stringify(vis, null, 2)}
            onChange={(e) => {
              const txt = e.target.value;
              setVisDraft(txt);
              try {
                const parsed = JSON.parse(txt);
                if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
                  setVisErr('visual 必须是 JSON 对象');
                  return;
                }
                setVisErr(null);
                onPatchScene(idx, { visual: parsed });
              } catch (err: any) {
                setVisErr(`JSON 语法错误：${err?.message || '解析失败'}`);
              }
            }}
          />
        </div>
      )}
    </div>
  );
});
