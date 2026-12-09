import React, { useState } from 'react';

interface Props {
  slug: string;
  hasFinal: boolean;
  onStartClip: (payload: {
    slug: string;
    start: number;
    end: number;
    line1: string;
    line2: string;
    tag?: string;
  }) => void;
  onCleanTemp: (slug: string) => void;
}

export const Y2dToolsPanel: React.FC<Props> = ({
  slug,
  hasFinal,
  onStartClip,
  onCleanTemp,
}) => {
  const [startSec, setStartSec] = useState('60');
  const [endSec, setEndSec] = useState('115');
  const [line1, setLine1] = useState('');
  const [line2, setLine2] = useState('');
  const [tag, setTag] = useState('海外硬核科普');

  const canClip =
    hasFinal &&
    Number(endSec) > Number(startSec) &&
    line1.trim().length > 0 &&
    line2.trim().length > 0;

  return (
    <div className="card flex-col gap-12">
      <div className="flex justify-between items-center flex-wrap gap-8">
        <div>
          <h3 className="m-0 text-md">✂️ y2d 专属：一鱼两吃 9:16 高潮短切 & 磁盘清理</h3>
          <p className="page-subtitle">
            从 16:9 终版截取 45~60s 竖屏引流短切，或在交付后一键清理 _dry.mp4 及中间 WAV 释放空间
          </p>
        </div>
        <button className="btn btn-sm" onClick={() => onCleanTemp(slug)}>
          🧹 清理中间大文件
        </button>
      </div>

      <div className="form-grid-3">
        <label className="field">
          <span className="field-label">开始秒数 (start)</span>
          <input
            type="number"
            className="input"
            value={startSec}
            onChange={(e) => setStartSec(e.target.value)}
          />
        </label>
        <label className="field">
          <span className="field-label">结束秒数 (end)</span>
          <input
            type="number"
            className="input"
            value={endSec}
            onChange={(e) => setEndSec(e.target.value)}
          />
        </label>
        <label className="field">
          <span className="field-label">顶部角标 (tag)</span>
          <input
            className="input"
            value={tag}
            onChange={(e) => setTag(e.target.value)}
          />
        </label>
      </div>

      <div className="form-grid-2">
        <label className="field">
          <span className="field-label">竖屏顶部大字第 1 行（纯白）</span>
          <input
            className="input"
            placeholder="如 为什么47岁最难熬?!"
            value={line1}
            onChange={(e) => setLine1(e.target.value)}
          />
        </label>
        <label className="field">
          <span className="field-label">竖屏顶部大字第 2 行（明黄）</span>
          <input
            className="input"
            placeholder="如 连黑猩猩都逃不过U型低谷"
            value={line2}
            onChange={(e) => setLine2(e.target.value)}
          />
        </label>
      </div>

      <div className="flex justify-end">
        <button
          className="btn btn-primary"
          disabled={!canClip}
          onClick={() =>
            onStartClip({
              slug,
              start: Number(startSec),
              end: Number(endSec),
              line1: line1.trim(),
              line2: line2.trim(),
              tag: tag.trim() || undefined,
            })
          }
        >
          ✂️ 一键生成 9:16 抖音高潮短切
        </button>
      </div>
    </div>
  );
};
