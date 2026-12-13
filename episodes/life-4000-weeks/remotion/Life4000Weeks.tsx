import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Easing,
  interpolate,
  staticFile,
  useCurrentFrame,
} from 'remotion';
import {
  COLORS,
  DURATION_IN_FRAMES,
  HEIGHT,
  REFERENCES_TEXT,
  REMAINING_CELLS,
  TOTAL_CELLS,
  USED_CELLS,
  WIDTH,
} from './timeline';
import { GridFloor } from './components/GridFloor';
import { GridWall, WALL_STEP, WALL_W, WALL_H } from './components/GridWall';
import { Figure } from './components/Figure';
import { Caption } from './components/Caption';
import {
  CalloutTag,
  FloatingPillTag,
  PhonePromptCard,
} from './components/TagLabel';
import { RingProgress } from './components/RingProgress';

const FONT_ZH =
  '"Noto Sans SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';

const WEEKDAYS = ['一', '二', '三', '四', '五', '六', '日'];

const clamp = (v: number, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));

const smooth = (frame: number, a: number, b: number, outA = 0, outB = 1) =>
  interpolate(frame, [a, b], [outA, outB], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.inOut(Easing.cubic),
  });

/**
 * 55-second 1280x720 30fps continuous-camera visual essay:
 * 《人这一辈子，只有约4000个星期》（30岁锚点版）
 */
export const Life4000Weeks: React.FC = () => {
  const frame = useCurrentFrame();

  // ---- LAYER VISIBILITY (smooth cross-morphs, zero hard cuts) ----
  // Floor is visible in Act 1 (0..225), Act 3 flyover & horizon (725..1515)
  const floorAct1Opacity = interpolate(frame, [195, 228], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const floorAct3Opacity =
    frame < 715
      ? 0
      : Math.min(
          smooth(frame, 715, 748, 0, 1),
          smooth(frame, 1480, 1525, 1, 0)
        );
  const floorOpacity = Math.max(floorAct1Opacity, floorAct3Opacity);

  // Wall is visible in Act 2 (205..748) and Act 4 finale (1485..1650)
  const wallAct2Opacity =
    frame < 200 || frame > 755
      ? 0
      : Math.min(
          smooth(frame, 202, 232, 0, 1),
          smooth(frame, 720, 750, 1, 0)
        );
  const wallFinaleOpacity = smooth(frame, 1482, 1525, 0, 1);
  const wallOpacity = Math.max(wallAct2Opacity, wallFinaleOpacity);

  // ---- FLOOR CAMERA & ATMOSPHERE PARAMETERS ----
  let horizonY = 295;
  let zOffset = 0;
  let cameraHeight = 1.0;
  let sunriseIntensity = 1.0;
  let beamIntensity = 0;
  let heroGoldCell = 1.0;
  let surroundDim = 0;
  let flyoverWandering = 0;
  let goldWave = 0;

  if (frame < 240) {
    // Beat 1 (0-105): slow push-in toward sunrise + golden cell
    // Beat 2 (105-210): dive close into the golden cell
    zOffset = smooth(frame, 0, 105, 0, 0.75) + smooth(frame, 105, 210, 0, 0.95);
    cameraHeight =
      frame < 105
        ? smooth(frame, 0, 105, 1.05, 0.92)
        : smooth(frame, 105, 200, 0.92, 0.42);
    horizonY = smooth(frame, 105, 200, 295, 210);
    sunriseIntensity = smooth(frame, 130, 205, 1.0, 0.25);
    heroGoldCell = 1.0;
  } else if (frame >= 715) {
    if (frame < 930) {
      // Beats 8-9 (735-930): low-altitude flyover across lit/dimmed cells
      const flyT = (frame - 715) / 30; // seconds
      zOffset = 4.0 + flyT * 1.65;
      horizonY = 248;
      cameraHeight = 0.48;
      sunriseIntensity = smooth(frame, 860, 930, 0.18, 0.65);
      beamIntensity = smooth(frame, 855, 930, 0, 0.65);
      heroGoldCell = 0;
      flyoverWandering = smooth(frame, 900, 930, 1, 0);
    } else {
      // Beats 10-14 (930-1525): sunrise panorama -> dim -> push-in single golden cell -> radial gold wave
      const tPano = smooth(frame, 930, 965, 0, 1);
      horizonY = interpolate(tPano, [0, 1], [248, 296]);
      cameraHeight =
        frame < 1260
          ? interpolate(tPano, [0, 1], [0.48, 1.0])
          : frame < 1350
          ? smooth(frame, 1260, 1350, 1.0, 0.62)
          : smooth(frame, 1350, 1485, 0.62, 1.08);
      zOffset =
        16.0 +
        smooth(frame, 930, 1260, 0, 0.35) +
        smooth(frame, 1260, 1350, 0, 0.55);
      sunriseIntensity =
        frame < 1170
          ? smooth(frame, 930, 975, 0.65, 1.0)
          : frame < 1350
          ? smooth(frame, 1170, 1330, 1.0, 0.2)
          : smooth(frame, 1365, 1465, 0.2, 0.95);
      beamIntensity =
        frame < 1255
          ? smooth(frame, 930, 975, 0.65, 1.0)
          : smooth(frame, 1255, 1335, 1.0, 0.08);
      heroGoldCell = 1.0;
      surroundDim =
        frame < 1050
          ? 0
          : frame < 1260
          ? smooth(frame, 1050, 1170, 0, 0.88)
          : frame < 1355
          ? smooth(frame, 1260, 1320, 0.88, 1.0)
          : smooth(frame, 1355, 1420, 1.0, 0.1);
      goldWave = smooth(frame, 1355, 1475, 0, 1);
    }
  }

  // ---- BEAT 2: SINGLE GOLDEN CELL + 7 WEEKDAY DOTS OVERLAY (105..215) ----
  const weekCellOpacity =
    frame < 108 || frame > 218
      ? 0
      : Math.min(
          smooth(frame, 108, 132, 0, 1),
          smooth(frame, 196, 218, 1, 0)
        );
  const weekCellScale =
    frame < 190
      ? smooth(frame, 108, 142, 0.55, 1.0)
      : smooth(frame, 190, 218, 1.0, 0.28);

  // ---- ACT 2 & ACT 4: GRID WALL (80x52 = 4160 EXACT) ----
  const isFinale = frame >= 1480;
  const wallReveal = isFinale ? 1 : smooth(frame, 212, 290, 0, 1);
  const wallUsed = isFinale ? 0 : smooth(frame, 318, 392, 0, 1);
  const wallRemainingHi = isFinale
    ? 0
    : Math.min(
        smooth(frame, 422, 465, 0, 1),
        smooth(frame, 520, 545, 1, 0)
      );
  const wallWanderingDim = isFinale ? 0 : smooth(frame, 634, 692, 0, 1);
  const wallGolden = isFinale ? smooth(frame, 1485, 1545, 0.55, 1) : 0;

  const wallShiftX = isFinale
    ? 0
    : smooth(frame, 630, 668, 0, -132);
  const wallScale = isFinale
    ? smooth(frame, 1485, 1650, 1.08, 0.94)
    : frame < 238
    ? smooth(frame, 202, 238, 1.24, 0.96)
    : frame > 720
    ? smooth(frame, 720, 750, 0.96, 1.25)
    : 0.96;

  // Rolling counter values: exact end values 4160 / 1560 / 2600
  let counterLabel = '';
  let counterValue: number | undefined = undefined;
  let counterColor = COLORS.presentGoldBright;
  let counterOpacity = 0;

  if (frame >= 215 && frame < 318) {
    counterLabel = '80年总计';
    counterValue = interpolate(frame, [218, 295], [0, TOTAL_CELLS], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    });
    counterColor = COLORS.futureCellGlow;
    counterOpacity = Math.min(
      smooth(frame, 215, 232, 0, 1),
      smooth(frame, 306, 318, 1, 0)
    );
  } else if (frame >= 318 && frame < 422) {
    counterLabel = '30岁已用';
    counterValue = interpolate(frame, [320, 395], [0, USED_CELLS], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    });
    counterColor = COLORS.usedCellGlow;
    counterOpacity = Math.min(
      smooth(frame, 318, 332, 0, 1),
      smooth(frame, 410, 422, 1, 0)
    );
  } else if (frame >= 422 && frame < 528) {
    counterLabel = '剩余时间';
    counterValue = interpolate(frame, [424, 498], [0, REMAINING_CELLS], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    });
    counterColor = COLORS.futureCellGlow;
    counterOpacity = Math.min(
      smooth(frame, 422, 436, 0, 1),
      smooth(frame, 514, 528, 1, 0)
    );
  }

  // ---- CALLOUT TAG: "你在这里 · 30岁" pointing directly to Column 30 of GridWall ----
  const age30TagOpacity =
    frame < 355 || frame > 515
      ? 0
      : Math.min(
          smooth(frame, 355, 378, 0, 1),
          smooth(frame, 495, 515, 1, 0)
        );
  // Exact column 30 X position on screen when GridWall is centered at (640, 415) with scale 0.96
  const wallLeftScreen = 640 - ((WALL_W + 24) * 0.96) / 2 + 12 * 0.96;
  const age30AnchorX = wallLeftScreen + 30 * WALL_STEP * 0.96;
  const age30AnchorY = 415 - ((WALL_H + 24) * 0.96) / 2 + 12 * 0.96 + 70;

  // ---- BEAT 6: PHONE PROMPT CARD (525..632) ----
  const phoneOpacity =
    frame < 525 || frame > 635
      ? 0
      : Math.min(
          smooth(frame, 525, 548, 0, 1),
          smooth(frame, 616, 635, 1, 0)
        );
  const phoneScale = smooth(frame, 525, 552, 0.88, 1.0);
  const phoneHighlightSecond = smooth(frame, 574, 600, 0, 1);

  // ---- BEAT 7: RING PROGRESS 46.9% (630..748) ----
  const ringOpacity =
    frame < 632 || frame > 750
      ? 0
      : Math.min(
          smooth(frame, 632, 656, 0, 1),
          smooth(frame, 720, 746, 1, 0)
        );
  const ringProgress = smooth(frame, 638, 704, 0, 1);

  // ---- WHITE FIGURE POSITIONING ----
  const figAct1Opacity = interpolate(frame, [105, 135], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const figAct3Opacity =
    frame < 932
      ? 0
      : Math.min(
          smooth(frame, 932, 965, 0, 1),
          smooth(frame, 1480, 1515, 1, 0)
        );
  const figureOpacity = Math.max(figAct1Opacity, figAct3Opacity);
  const figureScale =
    frame < 140
      ? smooth(frame, 0, 105, 0.95, 1.08)
      : frame < 1260
      ? 0.98
      : frame < 1350
      ? smooth(frame, 1260, 1350, 0.98, 1.24)
      : smooth(frame, 1350, 1485, 1.24, 0.92);
  const figureX = frame < 140 ? 580 : 582;
  const figureY =
    frame < 140
      ? smooth(frame, 0, 105, 566, 580)
      : frame < 1260
      ? 566
      : frame < 1350
      ? smooth(frame, 1260, 1350, 566, 598)
      : smooth(frame, 1350, 1485, 598, 558);

  // ---- FLOATING LABELS: "以后 →" & POSTPONEMENT TAGS ----
  const laterArrowOpacity =
    frame < 845 || frame > 932
      ? 0
      : Math.min(
          smooth(frame, 845, 868, 0, 1),
          smooth(frame, 912, 932, 1, 0)
        );
  const laterArrowX = smooth(frame, 845, 930, 920, 985);

  // Beat 10 tags (930..1050): 等项目忙完 / 等孩子上学
  const tag10aOpacity =
    frame < 948 || frame > 1055
      ? 0
      : Math.min(smooth(frame, 948, 970, 0, 1), smooth(frame, 1035, 1055, 1, 0));
  const tag10bOpacity =
    frame < 982 || frame > 1055
      ? 0
      : Math.min(smooth(frame, 982, 1004, 0, 1), smooth(frame, 1035, 1055, 1, 0));

  // Beat 11 tags (1050..1170): 等房贷还完 / 等父母安顿好 / 等退休了
  const tag11aOpacity =
    frame < 1058 || frame > 1172
      ? 0
      : Math.min(smooth(frame, 1058, 1078, 0, 1), smooth(frame, 1152, 1172, 1, 0));
  const tag11bOpacity =
    frame < 1084 || frame > 1172
      ? 0
      : Math.min(smooth(frame, 1084, 1104, 0, 1), smooth(frame, 1152, 1172, 1, 0));
  const tag11cOpacity =
    frame < 1110 || frame > 1172
      ? 0
      : Math.min(smooth(frame, 1110, 1130, 0, 1), smooth(frame, 1152, 1172, 1, 0));

  // Distant horizon "以后" beacon label (Beats 10-12)
  const beaconLabelOpacity =
    frame < 945 || frame > 1258
      ? 0
      : Math.min(smooth(frame, 945, 972, 0, 1), smooth(frame, 1235, 1258, 1, 0));

  // Audio fade in (1.5s) and fade out (2.5s), target ~-14 LUFS (source is -13.7 LUFS)
  const bgmVolume = (f: number) => {
    const fadeIn = clamp(f / 45, 0, 1);
    const fadeOut = clamp((DURATION_IN_FRAMES - f) / 75, 0, 1);
    return 0.95 * fadeIn * fadeOut;
  };

  return (
    <AbsoluteFill
      style={{
        width: WIDTH,
        height: HEIGHT,
        backgroundColor: COLORS.bgDeep,
        overflow: 'hidden',
      }}
    >
      {/* Continuous ambient healing BGM from existing repo library */}
      <Audio src={staticFile('bgm/deep_ocean.mp3')} volume={bgmVolume} />

      {/* Subtle deep-space backdrop for GridWall acts */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'radial-gradient(ellipse at 50% 48%, #21194F 0%, #14102E 58%, #0B081F 100%)',
        }}
      />

      {/* 3D Perspective Grid Floor + Sunrise Horizon */}
      <GridFloor
        horizonY={horizonY}
        zOffset={zOffset}
        cameraHeight={cameraHeight}
        sunriseIntensity={sunriseIntensity}
        beamIntensity={beamIntensity}
        heroGoldCell={heroGoldCell}
        surroundDim={surroundDim}
        flyoverWandering={flyoverWandering}
        goldWave={goldWave}
        opacity={floorOpacity}
        frame={frame}
      />

      {/* Beat 2: Close-up Golden Week Cell with 7 Sequential Dots (一二三四五六日) */}
      {weekCellOpacity > 0.01 && (
        <div
          style={{
            position: 'absolute',
            left: '50%',
            top: '56%',
            transform: `translate(-50%, -50%) scale(${weekCellScale})`,
            opacity: weekCellOpacity,
            width: 390,
            height: 220,
            borderRadius: 24,
            background:
              'linear-gradient(145deg, rgba(255, 224, 130, 0.24), rgba(255, 184, 72, 0.14))',
            border: '2.5px solid rgba(255, 225, 130, 0.92)',
            boxShadow:
              '0 0 54px rgba(255, 208, 92, 0.42), inset 0 0 32px rgba(255, 232, 160, 0.22)',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 24,
            zIndex: 25,
            pointerEvents: 'none',
          }}
        >
          <div
            style={{
              fontFamily: FONT_ZH,
              fontSize: 20,
              fontWeight: 800,
              color: COLORS.presentGoldBright,
              letterSpacing: '0.12em',
            }}
          >
            1 格 = 7 天
          </div>
          <div style={{ display: 'flex', gap: 18, alignItems: 'center' }}>
            {WEEKDAYS.map((day, i) => {
              const dotLit = smooth(frame, 122 + i * 9, 132 + i * 9, 0, 1);
              return (
                <div
                  key={day}
                  style={{
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    gap: 10,
                  }}
                >
                  <div
                    style={{
                      width: 30,
                      height: 30,
                      borderRadius: '50%',
                      background:
                        dotLit > 0.1
                          ? `radial-gradient(circle at 35% 35%, #FFF9DC, #FFD76A 65%, #E89E34)`
                          : 'rgba(255, 255, 255, 0.12)',
                      border: '1.5px solid rgba(255, 234, 168, 0.7)',
                      boxShadow:
                        dotLit > 0.1
                          ? `0 0 ${16 * dotLit}px rgba(255, 215, 106, ${0.85 * dotLit})`
                          : 'none',
                      transform: `scale(${0.75 + 0.3 * dotLit})`,
                    }}
                  />
                  <span
                    style={{
                      fontFamily: FONT_ZH,
                      fontSize: 15,
                      fontWeight: 700,
                      color:
                        dotLit > 0.5
                          ? COLORS.presentGoldBright
                          : 'rgba(255,255,255,0.4)',
                    }}
                  >
                    {day}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Exact 80x52 = 4160 GridWall */}
      <GridWall
        opacity={wallOpacity}
        scale={wallScale}
        shiftX={wallShiftX}
        revealProgress={wallReveal}
        usedProgress={wallUsed}
        remainingHighlight={wallRemainingHi}
        wanderingDim={wallWanderingDim}
        goldenProgress={wallGolden}
        counterLabel={counterLabel}
        counterValue={counterValue}
        counterColor={counterColor}
        counterOpacity={counterOpacity}
        frame={frame}
      />

      {/* Callout leader line: 你在这里 · 30岁 */}
      <CalloutTag
        anchorX={age30AnchorX}
        anchorY={age30AnchorY}
        dx={-42}
        dy={-52}
        text="你在这里 · 30岁"
        subtext="已走过 1,560 格"
        accentColor={COLORS.presentGold}
        opacity={age30TagOpacity}
      />

      {/* Beat 6: Experience-sampling phone prompt card */}
      <PhonePromptCard
        opacity={phoneOpacity}
        scale={phoneScale}
        highlightSecond={phoneHighlightSecond}
      />

      {/* Beat 7: 46.9% RingProgress + legend */}
      <RingProgress progress={ringProgress} opacity={ringOpacity} />

      {/* Minimalist White Vector Figure */}
      <Figure
        x={figureX}
        y={figureY}
        scale={figureScale}
        opacity={figureOpacity}
        haloIntensity={frame >= 1350 ? 1.0 : 0.85}
        phase={frame * 0.08}
      />

      {/* Beat 9: Floating "以后 →" label */}
      <FloatingPillTag
        x={laterArrowX}
        y={375}
        text="以后 →"
        opacity={laterArrowOpacity}
        gold
      />

      {/* Horizon "以后" light-pillar label (Beats 10-12) */}
      <FloatingPillTag
        x={WIDTH * 0.56}
        y={238}
        text="以后"
        opacity={beaconLabelOpacity}
        scale={0.9}
        gold
      />

      {/* Beat 10 postponement tags */}
      <FloatingPillTag
        x={330}
        y={340}
        text="等项目忙完"
        opacity={tag10aOpacity}
      />
      <FloatingPillTag
        x={920}
        y={360}
        text="等孩子上学"
        opacity={tag10bOpacity}
      />

      {/* Beat 11 postponement tags */}
      <FloatingPillTag
        x={280}
        y={355}
        text="等房贷还完"
        opacity={tag11aOpacity}
      />
      <FloatingPillTag
        x={960}
        y={330}
        text="等父母安顿好"
        opacity={tag11bOpacity}
      />
      <FloatingPillTag
        x={890}
        y={445}
        text="等退休了"
        opacity={tag11cOpacity}
      />

      {/* Top-centered bilingual caption */}
      <Caption frame={frame} />

      {/* Persistent corner metadata (safe-zone compliant) */}
      <div
        style={{
          position: 'absolute',
          left: 36,
          bottom: 20,
          fontFamily: FONT_ZH,
          fontSize: 12,
          fontWeight: 500,
          color: 'rgba(220, 226, 250, 0.68)',
          textShadow: '0 1px 6px rgba(0, 0, 0, 0.85)',
          zIndex: 45,
          pointerEvents: 'none',
        }}
      >
        {REFERENCES_TEXT}
      </div>

      <div
        style={{
          position: 'absolute',
          right: 36,
          top: 22,
          fontFamily: FONT_ZH,
          fontSize: 12,
          fontWeight: 700,
          letterSpacing: '0.14em',
          color: 'rgba(255, 228, 158, 0.62)',
          textShadow: '0 1px 6px rgba(0, 0, 0, 0.8)',
          zIndex: 45,
          pointerEvents: 'none',
        }}
      >
        4000 WEEKS
      </div>

      <div
        style={{
          position: 'absolute',
          right: 36,
          bottom: 20,
          fontFamily: FONT_ZH,
          fontSize: 12,
          fontWeight: 500,
          color: 'rgba(220, 226, 250, 0.55)',
          textShadow: '0 1px 6px rgba(0, 0, 0, 0.85)',
          zIndex: 45,
          pointerEvents: 'none',
        }}
      >
        示意
      </div>
    </AbsoluteFill>
  );
};
