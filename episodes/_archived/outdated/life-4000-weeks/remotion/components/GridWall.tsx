import React, { useLayoutEffect, useRef } from 'react';
import {
  ANCHOR_AGE,
  COLORS,
  GRID_COLS,
  GRID_ROWS,
  REMAINING_CELLS,
  TOTAL_CELLS,
  USED_CELLS,
  WANDERING_PERCENT,
} from '../timeline';

const FONT_ZH =
  '"Noto Sans SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';

// Deterministic permutation mask so EXACTLY Math.round(4160 * 0.469) = 1951 cells dim out
const WANDERING_DIM_COUNT = Math.round((TOTAL_CELLS * WANDERING_PERCENT) / 100); // 1951
const WANDERING_MASK: Uint8Array = (() => {
  const mask = new Uint8Array(TOTAL_CELLS);
  const indices = new Uint32Array(TOTAL_CELLS);
  for (let i = 0; i < TOTAL_CELLS; i++) indices[i] = i;
  // Seeded Fisher-Yates shuffle (LCG)
  let seed = 40002026;
  for (let i = TOTAL_CELLS - 1; i > 0; i--) {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    const j = seed % (i + 1);
    const tmp = indices[i];
    indices[i] = indices[j];
    indices[j] = tmp;
  }
  for (let i = 0; i < WANDERING_DIM_COUNT; i++) {
    mask[indices[i]] = 1;
  }
  return mask;
})();

export interface GridWallProps {
  /** Overall opacity 0..1 */
  opacity: number;
  /** Scale for smooth camera pull-out / push-in */
  scale?: number;
  /** Horizontal shift in px (e.g. -125 when RingProgress enters on right) */
  shiftX?: number;
  /** Vertical shift in px */
  shiftY?: number;
  /** Reveal progress for the 80x52 grid (0..1) */
  revealProgress: number;
  /** Progress of coloring age 0..30 (1560 cells) warm orange-amber (0..1) */
  usedProgress: number;
  /** Highlight progress of remaining 50 cols (2600 cells) luminous blue-violet (0..1) */
  remainingHighlight: number;
  /** Dimming progress for the 46.9% wandering mask (0..1) */
  wanderingDim: number;
  /** Final golden wall illumination progress (0..1) */
  goldenProgress: number;
  /** Rolling counter configuration */
  counterLabel?: string;
  counterValue?: number;
  counterColor?: string;
  counterOpacity?: number;
  /** Subtle shimmer phase */
  frame: number;
}

// Grid geometry constants in 1280x720 coordinate space
export const WALL_CELL = 7.5;
export const WALL_GAP = 2.0;
export const WALL_STEP = WALL_CELL + WALL_GAP; // 9.5px
export const WALL_W = GRID_COLS * WALL_STEP - WALL_GAP; // 758px
export const WALL_H = GRID_ROWS * WALL_STEP - WALL_GAP; // 492px

/**
 * Exact 80-column x 52-row (4,160 cells) life-grid wall with axes & rolling counter.
 */
export const GridWall: React.FC<GridWallProps> = ({
  opacity,
  scale = 1,
  shiftX = 0,
  shiftY = 0,
  revealProgress,
  usedProgress,
  remainingHighlight,
  wanderingDim,
  goldenProgress,
  counterLabel,
  counterValue,
  counterColor = COLORS.presentGoldBright,
  counterOpacity = 0,
  frame,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useLayoutEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || opacity <= 0.01) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = 2;
    const cw = Math.ceil(WALL_W + 24);
    const ch = Math.ceil(WALL_H + 24);
    if (canvas.width !== cw * dpr || canvas.height !== ch * dpr) {
      canvas.width = cw * dpr;
      canvas.height = ch * dpr;
    }

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cw, ch);

    const pad = 12;
    const revealedCols = revealProgress * GRID_COLS;
    const usedCols = usedProgress * ANCHOR_AGE;

    // Soft ambient backdrop glow behind wall
    const glowGrad = ctx.createRadialGradient(
      cw / 2,
      ch / 2,
      40,
      cw / 2,
      ch / 2,
      cw * 0.56
    );
    if (goldenProgress > 0.2) {
      glowGrad.addColorStop(0, `rgba(255, 215, 106, ${0.22 * goldenProgress})`);
      glowGrad.addColorStop(1, 'rgba(255, 215, 106, 0)');
    } else {
      glowGrad.addColorStop(0, 'rgba(126, 147, 232, 0.16)');
      glowGrad.addColorStop(1, 'rgba(126, 147, 232, 0)');
    }
    ctx.fillStyle = glowGrad;
    ctx.fillRect(0, 0, cw, ch);

    for (let col = 0; col < GRID_COLS; col++) {
      if (col > revealedCols) continue;
      const colAlpha = Math.min(1, revealedCols - col);
      const isUsed = col < usedCols;
      const isAnchorCol = col === ANCHOR_AGE && usedProgress > 0.85 && goldenProgress < 0.2;

      for (let row = 0; row < GRID_ROWS; row++) {
        const idx = col * GRID_ROWS + row;
        const x = pad + col * WALL_STEP;
        const y = pad + row * WALL_STEP;

        let r = 126;
        let g = 147;
        let b = 232;
        let a = 0.82 * colAlpha;

        if (goldenProgress > 0.01) {
          // Smooth wave into warm radiant gold
          const distFromCenter = Math.hypot(
            (col - GRID_COLS / 2) / (GRID_COLS / 2),
            (row - GRID_ROWS / 2) / (GRID_ROWS / 2)
          );
          const wave = Math.max(0, Math.min(1, goldenProgress * 1.6 - distFromCenter * 0.45));
          const shimmer = 0.86 + 0.14 * Math.sin(frame * 0.08 + col * 0.23 + row * 0.31);
          r = 126 + (255 - 126) * wave;
          g = 147 + (218 - 147) * wave;
          b = 232 + (112 - 232) * wave;
          a = (0.72 + 0.28 * wave) * shimmer * colAlpha;
        } else {
          if (isUsed) {
            // Warm orange-amber for spent 0..30 years (1560 cells)
            const dimFactor = remainingHighlight > 0 ? 1 - 0.58 * remainingHighlight : 1;
            r = 228;
            g = 134;
            b = 72;
            a = 0.9 * dimFactor * colAlpha;
          } else {
            // Remaining 50 years (2600 cells) luminous blue-violet
            const boost = 1 + 0.22 * remainingHighlight;
            r = Math.min(255, 126 * boost);
            g = Math.min(255, 148 * boost);
            b = Math.min(255, 236 * boost);
            a = (0.78 + 0.22 * remainingHighlight) * colAlpha;
          }

          // Anchor age-30 column highlight
          if (isAnchorCol) {
            r = 255;
            g = 215;
            b = 106;
            a = 0.98;
          }

          // 46.9% mind-wandering dim mask
          if (wanderingDim > 0.01 && WANDERING_MASK[idx] === 1) {
            r = r * (1 - wanderingDim) + 34 * wanderingDim;
            g = g * (1 - wanderingDim) + 30 * wanderingDim;
            b = b * (1 - wanderingDim) + 70 * wanderingDim;
            a = a * (1 - 0.68 * wanderingDim);
          }
        }

        ctx.fillStyle = `rgba(${r | 0}, ${g | 0}, ${b | 0}, ${a.toFixed(3)})`;
        ctx.fillRect(x, y, WALL_CELL, WALL_CELL);
      }
    }

    // Subtle vertical divider at age 30 when usedProgress > 0.9 and not golden
    if (usedProgress > 0.9 && goldenProgress < 0.2 && wanderingDim < 0.5) {
      const divX = pad + ANCHOR_AGE * WALL_STEP - WALL_GAP / 2;
      ctx.strokeStyle = `rgba(255, 224, 130, ${(0.85 * (1 - wanderingDim * 2)).toFixed(2)})`;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(divX, pad - 4);
      ctx.lineTo(divX, pad + WALL_H + 4);
      ctx.stroke();
    }
  }, [
    opacity,
    revealProgress,
    usedProgress,
    remainingHighlight,
    wanderingDim,
    goldenProgress,
    frame,
  ]);

  if (opacity <= 0.01) return null;

  const centerX = 640 + shiftX;
  const centerY = 415 + shiftY;

  return (
    <div
      style={{
        position: 'absolute',
        left: centerX,
        top: centerY,
        transform: `translate(-50%, -50%) scale(${scale})`,
        opacity,
        pointerEvents: 'none',
        zIndex: 20,
      }}
    >
      {/* Rolling counter badge above top-right of wall */}
      {counterOpacity > 0.01 && counterValue !== undefined && (
        <div
          style={{
            position: 'absolute',
            right: 12,
            top: -54,
            display: 'flex',
            alignItems: 'baseline',
            gap: 10,
            opacity: counterOpacity,
            background: 'rgba(16, 12, 38, 0.78)',
            border: `1px solid ${counterColor}66`,
            borderRadius: 12,
            padding: '5px 16px',
            boxShadow: `0 4px 18px rgba(0,0,0,0.45), 0 0 16px ${counterColor}33`,
          }}
        >
          {counterLabel && (
            <span
              style={{
                fontFamily: FONT_ZH,
                fontSize: 15,
                fontWeight: 600,
                color: COLORS.textSub,
              }}
            >
              {counterLabel}
            </span>
          )}
          <span
            style={{
              fontFamily: FONT_ZH,
              fontSize: 32,
              fontWeight: 900,
              fontVariantNumeric: 'tabular-nums',
              color: counterColor,
              textShadow: `0 0 14px ${counterColor}66`,
            }}
          >
            {Math.round(counterValue).toLocaleString('en-US')}
          </span>
          <span
            style={{
              fontFamily: FONT_ZH,
              fontSize: 14,
              fontWeight: 600,
              color: COLORS.textMuted,
            }}
          >
            格
          </span>
        </div>
      )}

      {/* Horizontal age axis labels (0 - 80岁) */}
      <div
        style={{
          position: 'absolute',
          left: 12,
          right: 12,
          top: -22,
          display: 'flex',
          justifyContent: 'space-between',
          fontFamily: FONT_ZH,
          fontSize: 13,
          fontWeight: 600,
          color: COLORS.textMuted,
        }}
      >
        <span>0岁</span>
        <span style={{ position: 'absolute', left: `${(30 / 80) * 100}%`, transform: 'translateX(-50%)', color: usedProgress > 0.8 ? COLORS.presentGold : COLORS.textMuted }}>
          30岁
        </span>
        <span style={{ position: 'absolute', left: `${(60 / 80) * 100}%`, transform: 'translateX(-50%)' }}>
          60岁
        </span>
        <span>80岁（80列）</span>
      </div>

      {/* Vertical week axis label (52周/年) */}
      <div
        style={{
          position: 'absolute',
          left: -42,
          top: '50%',
          transform: 'translateY(-50%) rotate(-90deg)',
          fontFamily: FONT_ZH,
          fontSize: 13,
          fontWeight: 600,
          color: COLORS.textMuted,
          whiteSpace: 'nowrap',
        }}
      >
        52周 / 年（52行）
      </div>

      {/* Exact 80x52 = 4160 canvas */}
      <canvas
        ref={canvasRef}
        style={{
          width: WALL_W + 24,
          height: WALL_H + 24,
          display: 'block',
        }}
      />

      {/* Exact metadata strip below wall */}
      <div
        style={{
          marginTop: 4,
          display: 'flex',
          justifyContent: 'center',
          gap: 20,
          fontFamily: FONT_ZH,
          fontSize: 12,
          fontWeight: 600,
          color: COLORS.textMuted,
        }}
      >
        <span>80列 × 52行 = {TOTAL_CELLS} 格</span>
        {usedProgress > 0.5 && goldenProgress < 0.2 && (
          <>
            <span style={{ color: COLORS.usedCellGlow }}>已用 {USED_CELLS} 格</span>
            <span style={{ color: COLORS.futureCellGlow }}>剩余 {REMAINING_CELLS} 格</span>
          </>
        )}
      </div>
    </div>
  );
};
