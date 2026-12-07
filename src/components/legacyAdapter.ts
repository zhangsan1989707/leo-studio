import { DiagramLane, SceneItem, SceneVisual } from '../types';

export type LegacyAdapted = { target: 'diagram' | 'hook'; visual: SceneVisual };

const diagramOf = (v: SceneVisual, stageTag: string, lanes: DiagramLane[], summary?: SceneVisual['explain']): LegacyAdapted => ({
  target: 'diagram',
  visual: {
    kicker: v.kicker, title: v.title, titleAt: v.titleAt, emphasis: v.emphasis, redWords: v.redWords,
    sticker: v.sticker, bgImage: v.bgImage, sfxCues: v.sfxCues, engagePrompt: v.engagePrompt,
    diagram: { stageTag, lanes, summary },
  },
});

export function adaptLegacyScene(scene: SceneItem): LegacyAdapted {
  const v = scene.visual ?? {};
  switch (scene.type) {
    case 'bignumber': {
      const n = v.number;
      return {
        target: 'hook',
        visual: {
          ...v,
          lines: [
            ...(v.title ? [{ text: v.title, tone: 'white' as const }] : []),
            ...(v.caption ? [{ text: v.caption.text, tone: v.caption.tone ?? ('yellow' as const), at: v.caption.at }] : []),
          ],
          stat: n ? { value: n.value, decimals: n.decimals, prefix: n.prefix, suffix: n.suffix, label: n.label, at: n.at } : undefined,
        },
      };
    }
    case 'flow':
      return diagramOf(v, 'PROCESS FLOW', [{
        label: v.kicker ?? '核心流程', status: 'STEP BY STEP', tone: 'cyan',
        nodes: (v.nodes ?? []).slice(0, 4).map((nd) => ({ icon: nd.icon || '⚡', label: nd.title, sub: nd.desc })),
      }], v.explain ?? v.caption);
    case 'versus': {
      const lanes: DiagramLane[] = [];
      if (v.left) lanes.push({ label: v.left.name, status: v.left.badge ?? v.left.tag ?? '旧方案', tone: 'red', at: v.left.at, blocked: true, nodes: v.left.points.slice(0, 3).map((pt, i) => ({ icon: i === 0 ? '❌' : '⚠️', label: pt.text })) });
      if (v.right) lanes.push({ label: v.right.name, status: v.right.badge ?? v.right.tag ?? '新方案', tone: 'green', at: v.right.at, nodes: v.right.points.slice(0, 3).map((pt, i) => ({ icon: i === 0 ? '✅' : '⚡', label: pt.text })) });
      return diagramOf(v, 'VS 对比', lanes, v.verdict);
    }
    case 'bars':
      return diagramOf(v, 'DATA BENCHMARK', [{
        label: v.title ?? '实测数据对比', status: '实测指标', tone: 'yellow',
        nodes: (v.bars ?? []).slice(0, 4).map((b) => ({ icon: b.tone === 'red' ? '📉' : '🚀', label: b.label, sub: b.display ?? `${b.value}${b.suffix ?? ''}` })),
      }], v.caption);
    case 'timeline': {
      const events = (v.events ?? []).slice(0, 4);
      const mid = Math.ceil(events.length / 2);
      const toNode = (e: NonNullable<SceneVisual['events']>[number]) => ({ icon: e.highlight ? '⚡' : '📌', label: `${e.year} · ${e.title}`, sub: e.desc });
      const lanes: DiagramLane[] = events.length > 2
        ? [{ label: '早期演进', status: events[0]?.year, tone: 'cyan', nodes: events.slice(0, mid).map(toNode) }, { label: '关键突破', status: events[events.length - 1]?.year, tone: 'yellow', at: events[mid]?.at, nodes: events.slice(mid).map(toNode) }]
        : [{ label: '时间线演进', tone: 'yellow', nodes: events.map(toNode) }];
      return diagramOf(v, 'TIMELINE', lanes);
    }
    case 'quote':
      return diagramOf(v, v.quote?.badge ?? 'CORE INSIGHT', [{
        label: v.quote?.author ? `— ${v.quote.author}` : '核心观点', status: v.quote?.role, tone: 'yellow', at: v.quote?.at,
        nodes: [{ icon: '💬', label: v.quote?.text ?? scene.narration.slice(0, 50) }],
      }], v.explain);
    case 'analogy':
      return diagramOf(v, '通俗类比', [{
        label: '本质映射', status: 'A → B', tone: 'cyan', at: v.to?.at,
        nodes: [...(v.from ? [{ icon: v.from.emoji || '💭', label: v.from.label }] : []), ...(v.to ? [{ icon: v.to.emoji || '💡', label: v.to.label }] : [])],
      }], v.explain);
    case 'stickman': {
      const sm = v.stickman;
      const beats = (sm?.beats ?? []).slice(0, 4);
      const lanes: DiagramLane[] = [];
      if (beats.length > 0) {
        const b0 = beats[0];
        lanes.push({ label: b0.speaker === 'guest' ? (sm?.guestLabel ?? '角色 B') : (sm?.hostLabel ?? '科普君'), status: b0.propTitle ?? '场景导入', tone: b0.tone ?? 'cyan', nodes: [{ icon: b0.propEmoji ?? '💬', label: b0.bubble ?? b0.propText ?? v.title ?? '场景演示', sub: b0.propText }] });
        if (beats.length > 1) {
          lanes.push({ label: sm?.hostLabel ?? '核心拆解', status: '真相揭秘', tone: beats[1].tone ?? 'yellow', at: beats[1].at, nodes: beats.slice(1, 4).map((b) => ({ icon: b.propEmoji ?? '⚡', label: b.bubble ?? b.propTitle ?? '关键转折', sub: b.propText })) });
        }
      }
      return diagramOf(v, sm?.stageTag ?? '原理拆解', lanes);
    }
    case 'riemann':
      return diagramOf(v, 'MATH ENGINE', [
        { label: '素数分布与波形叠加', status: 'STEP 01', tone: 'cyan', nodes: [{ icon: '✨', label: '素数星点分布', sub: '看似随机实则暗藏规律' }, { icon: '🌊', label: '黎曼波浪展开', sub: '频率叠加精准拟合' }] },
        { label: '1/2 临界线零点锁定', status: 'VERIFIED', tone: 'yellow', at: v.riemann?.lineAt ?? v.riemann?.zerosAt, nodes: [{ icon: '🧲', label: '1/2 临界直线', sub: '全部非平凡零点吸附' }, { icon: '🔢', label: v.riemann?.counterLabel ?? '10 万亿+ 零点落线' }] },
      ], v.riemann?.counterLabel ? { text: v.riemann.counterLabel, tone: 'yellow', at: v.riemann.counterAt } : undefined);
    default:
      return diagramOf(v, 'DETAIL', [{ label: v.title ?? scene.type, nodes: [{ icon: '⚡', label: scene.narration.slice(0, 40) }] }]);
  }
}
