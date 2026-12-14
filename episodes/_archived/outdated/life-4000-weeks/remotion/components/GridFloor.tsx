import React, { useLayoutEffect, useRef } from 'react';
import { HEIGHT, WIDTH } from '../timeline';

export interface GridFloorProps {
  /** Horizon Y in px (e.g. 295 for sunrise panorama, 230 for flyover) */
  horizonY: number;
  /** Camera forward travel along Z (continuously increases for push-in / flyover) */
  zOffset: number;
  /** Camera altitude multiplier (1 = standard, 0.45 = low flyover, 0.28 = close dive) */
  cameraHeight?: number;
  /** Sunrise horizon warmth 0..1 */
  sunriseIntensity?: number;
  /** Distant vertical "以后" light beam intensity 0..1 */
  beamIntensity?: number;
  /** Hero golden cell visibility 0..1 */
  heroGoldCell?: number;
  /** Dimming of non-hero cells (0 = bright blue-violet, 1 = nearly dark) */
  surroundDim?: number;
  /** 46.9% random dim flyover mode (0..1) */
  flyoverWandering?: number;
  /** Radial golden expansion wave progress from hero cell (0..1) */
  goldWave?: number;
  /** Overall floor opacity 0..1 */
  opacity?: number;
  /** Frame number for shimmer particles */
  frame: number;
}

function hash2D(ix: number, iz: number): number {
  const n = Math.sin(ix * 127.1 + iz * 311.7) * 43758.5453123;
  return n - Math.floor(n);
}

/**
 * 3D perspective glowing grid floor + deep-space-to-sunrise horizon sky +
 * golden hero cell + radial golden light expansion + flyover streaming dots.
 */
export const GridFloor: React.FC<GridFloorProps> = ({
  horizonY,
  zOffset,
  cameraHeight = 1,
  sunriseIntensity = 1,
  beamIntensity = 0,
  heroGoldCell = 1,
  surroundDim = 0,
  flyoverWandering = 0,
  goldWave = 0,
  opacity = 1,
  frame,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useLayoutEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || opacity <= 0.01) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    if (canvas.width !== WIDTH || canvas.height !== HEIGHT) {
      canvas.width = WIDTH;
      canvas.height = HEIGHT;
    }

    ctx.clearRect(0, 0, WIDTH, HEIGHT);

    // 1. Sky gradient (#14102E -> purple-rose -> orange-pink -> warm gold near horizon)
    const skyGrad = ctx.createLinearGradient(0, 0, 0, horizonY + 120);
    skyGrad.addColorStop(0, '#0E0B24');
    skyGrad.addColorStop(0.36, '#1B1442');
    skyGrad.addColorStop(
      0.66,
      sunriseIntensity > 0.1
        ? `rgba(116, 48, 108, ${(0.35 + 0.65 * sunriseIntensity).toFixed(2)})`
        : '#1E1747'
    );
    skyGrad.addColorStop(
      0.86,
      sunriseIntensity > 0.1
        ? `rgba(226, 122, 92, ${(0.18 + 0.82 * sunriseIntensity).toFixed(2)})`
        : '#231B50'
    );
    skyGrad.addColorStop(
      1,
      sunriseIntensity > 0.1
        ? `rgba(255, 224, 152, ${(0.12 + 0.88 * sunriseIntensity).toFixed(2)})`
        : '#171236'
    );
    ctx.fillStyle = skyGrad;
    ctx.fillRect(0, 0, WIDTH, HEIGHT);

    // Subtle stars in upper dark sky
    for (let i = 0; i < 48; i++) {
      const sx = hash2D(i, 1.3) * WIDTH;
      const sy = hash2D(i, 7.9) * (horizonY * 0.72);
      const twinkle = 0.25 + 0.55 * (0.5 + 0.5 * Math.sin(frame * 0.07 + i * 2.1));
      const sr = 0.7 + hash2D(i, 3.7) * 1.4;
      ctx.fillStyle = `rgba(235, 240, 255, ${twinkle.toFixed(2)})`;
      ctx.beginPath();
      ctx.arc(sx, sy, sr, 0, Math.PI * 2);
      ctx.fill();
    }

    // 2. Right-of-center pink-white sunrise glow on horizon (matches ANALYSIS.md cover & REPLICATION.md)
    if (sunriseIntensity > 0.02) {
      const sunX = WIDTH * 0.62;
      const sunGrad = ctx.createRadialGradient(
        sunX,
        horizonY,
        12,
        sunX,
        horizonY,
        460
      );
      sunGrad.addColorStop(0, `rgba(255, 246, 225, ${(0.9 * sunriseIntensity).toFixed(2)})`);
      sunGrad.addColorStop(0.22, `rgba(255, 196, 152, ${(0.62 * sunriseIntensity).toFixed(2)})`);
      sunGrad.addColorStop(0.52, `rgba(218, 108, 150, ${(0.28 * sunriseIntensity).toFixed(2)})`);
      sunGrad.addColorStop(1, 'rgba(218, 108, 150, 0)');
      ctx.fillStyle = sunGrad;
      ctx.fillRect(0, 0, WIDTH, horizonY + 220);
    }

    // 3. Distant vertical "以后" light pillar on horizon
    if (beamIntensity > 0.02) {
      const bx = WIDTH * 0.56;
      const beamGrad = ctx.createLinearGradient(bx - 95, 0, bx + 95, 0);
      beamGrad.addColorStop(0, 'rgba(255, 225, 155, 0)');
      beamGrad.addColorStop(0.35, `rgba(255, 220, 150, ${(0.18 * beamIntensity).toFixed(2)})`);
      beamGrad.addColorStop(0.5, `rgba(255, 246, 210, ${(0.72 * beamIntensity).toFixed(2)})`);
      beamGrad.addColorStop(0.65, `rgba(255, 220, 150, ${(0.18 * beamIntensity).toFixed(2)})`);
      beamGrad.addColorStop(1, 'rgba(255, 225, 155, 0)');
      ctx.fillStyle = beamGrad;
      ctx.fillRect(bx - 95, 0, 190, horizonY + 6);
    }

    // 4. Lower deep-space floor base
    const floorGrad = ctx.createLinearGradient(0, horizonY, 0, HEIGHT);
    floorGrad.addColorStop(0, '#1B153D');
    floorGrad.addColorStop(0.25, '#120E2C');
    floorGrad.addColorStop(1, '#0A081D');
    ctx.fillStyle = floorGrad;
    ctx.fillRect(0, horizonY, WIDTH, HEIGHT - horizonY);

    // 5. Project 3D perspective grid cells
    const cx = WIDTH * 0.5;
    const focal = 430;
    const camY = 2.4 * cameraHeight;
    const project = (wx: number, wz: number): [number, number] => {
      const z = Math.max(0.25, wz);
      const sx = cx + (wx * focal) / z;
      const sy = horizonY + (camY * focal) / z;
      return [sx, sy];
    };

    const minCol = -14;
    const maxCol = 14;
    const zStart = Math.floor(zOffset);
    const maxDepth = 26;

    // Hero cell sits in front of camera at fixed visual row when zOffset is static/slow
    const heroCol = -1; // slightly left-of-center to match composition
    const heroWorldZ = zStart + 4;

    for (let dz = maxDepth; dz >= 1; dz--) {
      const wzFar = zStart + dz + 1 - zOffset;
      const wzNear = zStart + dz - zOffset;
      if (wzNear <= 0.35) continue;

      const worldZIdx = zStart + dz;
      const depthFade = Math.max(0, Math.min(1, 1 - (wzNear - 2) / (maxDepth - 2)));

      for (let col = minCol; col < maxCol; col++) {
        const inset = 0.075;
        const [x1, y1] = project(col + inset, wzFar);
        const [x2, y2] = project(col + 1 - inset, wzFar);
        const [x3, y3] = project(col + 1 - inset, wzNear);
        const [x4, y4] = project(col + inset, wzNear);

        // Quick frustum cull
        if (Math.max(x1, x2, x3, x4) < -40 || Math.min(x1, x2, x3, x4) > WIDTH + 40) {
          continue;
        }
        if (Math.min(y1, y2, y3, y4) > HEIGHT + 20) continue;

        const isHero = heroGoldCell > 0.05 && col === heroCol && worldZIdx === heroWorldZ;
        const isNearHeroGold =
          heroGoldCell > 0.05 &&
          ((col === heroCol - 1 && worldZIdx === heroWorldZ) ||
            (col === heroCol && worldZIdx === heroWorldZ + 1));

        // Distance from hero cell for golden radial wave
        const distFromHero = Math.hypot(col - heroCol, worldZIdx - heroWorldZ);
        const waveRadius = goldWave * 24;
        const inGoldWave = goldWave > 0.01 && distFromHero < waveRadius;
        const waveEdge = inGoldWave
          ? Math.max(0, Math.min(1, (waveRadius - distFromHero) / 2.2))
          : 0;

        // Determine cell color
        let fillR = 114;
        let fillG = 132;
        let fillB = 224;
        let fillA = 0.28 + 0.34 * depthFade;

        // Subtle purple-blue tint variation per cell
        const rnd = hash2D(col, worldZIdx);
        if (rnd > 0.65) {
          fillR = 148;
          fillG = 128;
          fillB = 232;
        } else if (rnd < 0.28) {
          fillR = 92;
          fillG = 118;
          fillB = 216;
        }

        // Surround dimming (Beats 11-13)
        if (surroundDim > 0.01 && !isHero) {
          fillA *= 1 - 0.84 * surroundDim;
          fillR *= 1 - 0.55 * surroundDim;
          fillG *= 1 - 0.55 * surroundDim;
          fillB *= 1 - 0.35 * surroundDim;
        }

        // Flyover 46.9% wandering dimming (Beats 8-9)
        if (flyoverWandering > 0.01) {
          const isDim = rnd < 0.469;
          if (isDim) {
            fillR = 32;
            fillG = 28;
            fillB = 64;
            fillA = 0.22 * depthFade;
          } else {
            fillA = (0.42 + 0.42 * depthFade);
          }
        }

        // Hero cell & companion warm accents
        if (isHero) {
          fillR = 255;
          fillG = 216;
          fillB = 104;
          fillA = 0.94 * heroGoldCell;
        } else if (isNearHeroGold && surroundDim < 0.4) {
          fillR = 248;
          fillG = 198;
          fillB = 102;
          fillA = (0.58 * (1 - surroundDim * 2)) * heroGoldCell;
        }

        // Radial golden wave overrides everything into radiant gold
        if (waveEdge > 0.01) {
          const shimmer = 0.85 + 0.15 * Math.sin(frame * 0.1 + distFromHero * 0.9);
          fillR = fillR * (1 - waveEdge) + 255 * waveEdge;
          fillG = fillG * (1 - waveEdge) + 216 * waveEdge;
          fillB = fillB * (1 - waveEdge) + 106 * waveEdge;
          fillA = Math.min(0.95, fillA * (1 - waveEdge) + (0.72 + 0.24 * depthFade) * shimmer * waveEdge);
        }

        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.lineTo(x3, y3);
        ctx.lineTo(x4, y4);
        ctx.closePath();

        ctx.fillStyle = `rgba(${fillR | 0}, ${fillG | 0}, ${fillB | 0}, ${fillA.toFixed(3)})`;
        ctx.fill();

        // Crisp glowing inner border highlight
        const borderAlpha = isHero || waveEdge > 0.3
          ? 0.85 * depthFade
          : (0.32 * depthFade) * (1 - 0.7 * surroundDim);
        ctx.strokeStyle =
          isHero || waveEdge > 0.3
            ? `rgba(255, 245, 195, ${borderAlpha.toFixed(2)})`
            : `rgba(182, 198, 255, ${borderAlpha.toFixed(2)})`;
        ctx.lineWidth = isHero ? 2.2 : 1;
        ctx.stroke();

        // Flyover streaming light dots inside lit cells (Beat 8-9)
        if (flyoverWandering > 0.3 && rnd >= 0.469 && wzNear < 12) {
          const mx = (x1 + x2 + x3 + x4) * 0.25;
          const my = (y1 + y2 + y3 + y4) * 0.25;
          const dotR = Math.max(1.2, (3.6 / wzNear) * 2.2);
          ctx.fillStyle = `rgba(230, 238, 255, ${(0.75 * depthFade * flyoverWandering).toFixed(2)})`;
          ctx.beginPath();
          ctx.arc(mx, my, dotR, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    }

    // 6. Horizon atmospheric mist blend line so grid dissolves softly into sunrise
    const mistGrad = ctx.createLinearGradient(0, horizonY - 22, 0, horizonY + 84);
    mistGrad.addColorStop(0, 'rgba(255, 224, 158, 0)');
    mistGrad.addColorStop(
      0.32,
      sunriseIntensity > 0.1
        ? `rgba(255, 210, 155, ${(0.55 * sunriseIntensity).toFixed(2)})`
        : 'rgba(126, 147, 232, 0.22)'
    );
    mistGrad.addColorStop(1, 'rgba(20, 16, 46, 0)');
    ctx.fillStyle = mistGrad;
    ctx.fillRect(0, horizonY - 22, WIDTH, 106);
  }, [
    horizonY,
    zOffset,
    cameraHeight,
    sunriseIntensity,
    beamIntensity,
    heroGoldCell,
    surroundDim,
    flyoverWandering,
    goldWave,
    opacity,
    frame,
  ]);

  if (opacity <= 0.01) return null;

  return (
    <canvas
      ref={canvasRef}
      style={{
        position: 'absolute',
        inset: 0,
        width: WIDTH,
        height: HEIGHT,
        opacity,
        pointerEvents: 'none',
      }}
    />
  );
};
