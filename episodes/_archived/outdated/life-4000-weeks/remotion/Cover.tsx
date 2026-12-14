import React from 'react';
import { AbsoluteFill } from 'remotion';
import { COLORS, HEIGHT, WIDTH } from './timeline';
import { GridFloor } from './components/GridFloor';
import { Figure } from './components/Figure';

const FONT_ZH =
  '"Noto Sans SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';
const FONT_EN = '"Georgia", "Times New Roman", serif';

/**
 * Programmatic 1280x720 Cover (cover.png):
 * Sunrise horizon + perspective blue-violet grid floor + minimalist white figure
 * on a glowing golden cell + high-contrast programmatic typography readable at 200px width.
 */
export const Life4000WeeksCover: React.FC = () => {
  return (
    <AbsoluteFill
      style={{
        width: WIDTH,
        height: HEIGHT,
        backgroundColor: COLORS.bgDeep,
        overflow: 'hidden',
      }}
    >
      {/* Sunrise horizon + glowing perspective grid floor */}
      <GridFloor
        horizonY={322}
        zOffset={0.18}
        cameraHeight={0.96}
        sunriseIntensity={1.0}
        beamIntensity={0.42}
        heroGoldCell={1.0}
        surroundDim={0}
        flyoverWandering={0}
        goldWave={0}
        opacity={1}
        frame={18}
      />

      {/* Subtle top vignette for razor-sharp title contrast */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          left: 0,
          right: 0,
          height: 310,
          background:
            'linear-gradient(180deg, rgba(12, 9, 32, 0.72) 0%, rgba(12, 9, 32, 0.25) 68%, rgba(12, 9, 32, 0) 100%)',
          pointerEvents: 'none',
        }}
      />

      {/* Minimalist white figure standing on golden cell (lower-center-left) */}
      <Figure
        x={576}
        y={604}
        scale={1.08}
        opacity={1}
        haloIntensity={0.95}
        phase={0.2}
      />

      {/* Programmatic Cover Title (Upper 8% - 42%, ultra-readable at 200px thumbnail) */}
      <div
        style={{
          position: 'absolute',
          top: 56,
          left: 64,
          right: 64,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          textAlign: 'center',
          zIndex: 30,
        }}
      >
        {/* Line 1: Crisp bold white */}
        <div
          style={{
            fontFamily: FONT_ZH,
            fontSize: 58,
            fontWeight: 900,
            color: '#FFFFFF',
            letterSpacing: '0.08em',
            lineHeight: 1.15,
            textShadow:
              '0 4px 20px rgba(10, 8, 28, 0.92), 0 0 4px rgba(10, 8, 28, 0.95)',
            WebkitTextStroke: '1.5px rgba(16, 12, 38, 0.65)',
            paintOrder: 'stroke fill',
          }}
        >
          人这一辈子
        </div>

        {/* Line 2: Large gold-gradient headline with extra-bold 4000 */}
        <div
          style={{
            marginTop: 6,
            display: 'flex',
            alignItems: 'baseline',
            justifyContent: 'center',
            gap: 10,
            fontFamily: FONT_ZH,
            lineHeight: 1.08,
            filter: 'drop-shadow(0 6px 22px rgba(10, 8, 28, 0.88))',
          }}
        >
          <span
            style={{
              fontSize: 70,
              fontWeight: 900,
              background:
                'linear-gradient(180deg, #FFF7CC 0%, #FFD76A 52%, #F09C34 100%)',
              WebkitBackgroundClip: 'text',
              WebkitTextFillColor: 'transparent',
            }}
          >
            只有约
          </span>
          <span
            style={{
              fontSize: 102,
              fontWeight: 900,
              letterSpacing: '0.02em',
              background:
                'linear-gradient(180deg, #FFFFFF 0%, #FFE88E 38%, #FFC247 74%, #E88B24 100%)',
              WebkitBackgroundClip: 'text',
              WebkitTextFillColor: 'transparent',
              filter: 'drop-shadow(0 0 26px rgba(255, 206, 84, 0.55))',
            }}
          >
            4000
          </span>
          <span
            style={{
              fontSize: 70,
              fontWeight: 900,
              background:
                'linear-gradient(180deg, #FFF7CC 0%, #FFD76A 52%, #F09C34 100%)',
              WebkitBackgroundClip: 'text',
              WebkitTextFillColor: 'transparent',
            }}
          >
            个星期
          </span>
        </div>

        {/* Line 3: English italic subtitle */}
        <div
          style={{
            marginTop: 12,
            fontFamily: FONT_EN,
            fontSize: 22,
            fontStyle: 'italic',
            color: 'rgba(244, 246, 255, 0.9)',
            letterSpacing: '0.06em',
            textShadow: '0 2px 12px rgba(10, 8, 28, 0.9)',
          }}
        >
          Four Thousand Weeks · Every Single Square Is the Main Feature
        </div>
      </div>

      {/* Subtle 30-year anchor badge (bottom-right) */}
      <div
        style={{
          position: 'absolute',
          right: 42,
          bottom: 34,
          background: 'rgba(18, 14, 42, 0.76)',
          border: '1.5px solid rgba(255, 215, 106, 0.65)',
          borderRadius: 999,
          padding: '8px 20px',
          fontFamily: FONT_ZH,
          fontSize: 18,
          fontWeight: 800,
          color: COLORS.presentGoldBright,
          letterSpacing: '0.05em',
          boxShadow: '0 6px 20px rgba(0,0,0,0.5)',
        }}
      >
        30岁 · 已用 1,560 格
      </div>
    </AbsoluteFill>
  );
};
