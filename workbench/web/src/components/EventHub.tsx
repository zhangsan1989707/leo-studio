import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../api';
import type {
  AihotHotTopic,
  AihotItem,
  AihotStoryDetail,
  DouyinHotWord,
  EventAnalysis,
  EventHubResponse,
  ViewpointAngle,
  WechatChannelsHotItem,
  WeiboHotWord,
} from '../types';
import { GradeBadge } from './GradeBadge';
import { IconArrowUpRight, IconPlus, IconRefresh, IconZap } from './Icons';
import { TopicEvaluationTab } from './TopicEvaluationTab';

type FeedTab = 'hotTopics' | 'daily' | 'selectedItems' | 'douyinHot' | 'weiboHot' | 'wechatChannelsHot' | 'evaluations';

interface SelectedEventMeta {
  key: string;
  title: string;
  summary: string;
  digest?: string;
  reason?: string;
  sourceName: string;
  heat?: string;
  aihotUrl?: string;
  originalUrl?: string;
  storyPublicId?: string;
}

interface Props {
  onCreateFromAngle: (draft: {
    slug: string;
    title: string;
    shortTitle: string;
    topic: string;
    contentTrack: string;
  }) => void;
  onCreateArticleFromAngle?: (draft: {
    slug: string;
    title: string;
    digest: string;
    track: string;
  }) => void;
  onAddIdea?: (payload: {
    slug: string;
    title: string;
    priority: string;
    mainType: string;
    topic: string;
    numbers: string;
    logic: string;
  }) => Promise<void>;
  onOpenInspirationHub?: () => void;
  onToast: (msg: string) => void;
}

const formatTime = (iso?: string): string => {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString('zh-CN', {
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
};

export const EventHub: React.FC<Props> = ({
  onCreateFromAngle,
  onCreateArticleFromAngle,
  onOpenInspirationHub,
  onToast,
}) => {
  const [hub, setHub] = useState<EventHubResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const [activeTab, setActiveTab] = useState<FeedTab>('hotTopics');
  const [searchQuery, setSearchQuery] = useState('');

  const [selectedMeta, setSelectedMeta] = useState<SelectedEventMeta | null>(null);
  const [storyDetail, setStoryDetail] = useState<AihotStoryDetail | null>(null);
  const [analysis, setAnalysis] = useState<EventAnalysis | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [storyWarning, setStoryWarning] = useState('');
  const [savingAngleId, setSavingAngleId] = useState<string | null>(null);
  const [savedAngles, setSavedAngles] = useState<Record<string, boolean>>({});
  const [sendingEventEval, setSendingEventEval] = useState(false);
  const [lastEvalId, setLastEvalId] = useState<string | null>(null);

  const requestSeqRef = useRef(0);

  const selectEvent = useCallback(async (meta: SelectedEventMeta) => {
    const seq = ++requestSeqRef.current;
    setSelectedMeta(meta);
    setStoryDetail(null);
    setAnalysis(null);
    setStoryWarning('');
    setAnalyzing(true);

    try {
      if (meta.storyPublicId) {
        const res = await api.getEventStory(meta.storyPublicId);
        if (requestSeqRef.current !== seq) return;
        setStoryDetail(res.story || null);
        setAnalysis(res.analysis || null);
        if (res.warning) setStoryWarning(res.warning);
      } else {
        const res = await api.analyzeEvent({
          title: meta.title,
          summary: meta.summary,
          digest: meta.digest,
          reason: meta.reason,
          sourceName: meta.sourceName,
          url: meta.originalUrl || meta.aihotUrl || '',
          heat: meta.heat || '',
        });
        if (requestSeqRef.current !== seq) return;
        setAnalysis(res.analysis || null);
      }
    } catch (err: any) {
      if (requestSeqRef.current !== seq) return;
      setStoryWarning(err?.message || '观点提炼失败');
    } finally {
      if (requestSeqRef.current === seq) {
        setAnalyzing(false);
      }
    }
  }, []);

  const selectHotTopic = useCallback(
    (topic: AihotHotTopic) => {
      const heatParts: string[] = [`#${topic.rank}`];
      if (topic.sourceCount) heatParts.push(`${topic.sourceCount}信源`);
      if (topic.signalCount) heatParts.push(`${topic.signalCount}信号`);
      const sourcesPreview = (topic.sourceNames || []).slice(0, 5).join('、');
      selectEvent({
        key: `hot-${topic.id}`,
        title: topic.title,
        summary: sourcesPreview ? `聚合信源：${sourcesPreview}` : topic.title,
        sourceName: topic.source?.name || 'AIHOT 热点聚合',
        heat: heatParts.join(' · '),
        aihotUrl: topic.links?.story || topic.links?.aihot,
        originalUrl: topic.links?.original,
        storyPublicId: topic.storyPublicId,
      });
    },
    [selectEvent]
  );

  const selectAihotItem = useCallback(
    (item: AihotItem, sourceFallback: string) => {
      selectEvent({
        key: `item-${item.id}`,
        title: item.title,
        summary: item.summary || item.originalTitle || item.title,
        reason: item.reason || '',
        sourceName: item.source?.name || sourceFallback,
        heat: item.score ? `${item.score}分${item.category ? ` · ${item.category}` : ''}` : item.category || '',
        aihotUrl: item.links?.aihot,
        originalUrl: item.links?.original,
      });
    },
    [selectEvent]
  );

  const selectDailyLead = useCallback(
    (hubData: EventHubResponse) => {
      const lead = hubData.daily?.lead;
      if (!lead?.title) return;
      selectEvent({
        key: `daily-lead-${hubData.daily.date || 'latest'}`,
        title: lead.title,
        summary: lead.leadParagraph || lead.title,
        digest: lead.leadParagraph || '',
        sourceName: `AIHOT 日报头题 (${hubData.daily.date || '今日'})`,
        heat: '今日头题',
        aihotUrl: hubData.daily.links?.aihot,
      });
    },
    [selectEvent]
  );

  const selectDouyinWord = useCallback(
    (word: DouyinHotWord) => {
      selectEvent({
        key: `douyin-${word.rank}-${word.title}`,
        title: word.title,
        summary: `抖音热搜实时第 ${word.rank} 名（${word.heat}），适合借势切入大众好奇心或科技/生活科普角度。`,
        sourceName: '抖音实时热榜',
        heat: word.heat,
        originalUrl: word.url,
      });
    },
    [selectEvent]
  );

  const selectWeiboWord = useCallback(
    (word: WeiboHotWord) => {
      selectEvent({
        key: `weibo-${word.rank}-${word.title}`,
        title: word.title,
        summary: `微博实时热搜第 ${word.rank} 名（${word.heat}${word.category ? ` · ${word.category}` : ''}），适合从大众情绪与反常识角度切入解读。`,
        sourceName: '微博实时热搜',
        heat: word.heat,
        originalUrl: word.url,
      });
    },
    [selectEvent]
  );

  const selectWechatChannelsItem = useCallback(
    (item: WechatChannelsHotItem) => {
      selectEvent({
        key: `wxch-${item.rank}-${item.title}`,
        title: item.title,
        summary:
          item.summary ||
          `微信生态实时热榜第 ${item.rank} 名（${item.heat}），适合视频号 30-50 岁高转发人群与公众号深度拆解。`,
        sourceName: item.sourceName ? `微信生态热榜 · ${item.sourceName}` : '微信生态热榜（腾讯同源）',
        heat: item.heat,
        originalUrl: item.url,
      });
    },
    [selectEvent]
  );

  const loadHub = useCallback(
    async (forceRefresh = false) => {
      if (forceRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      setError('');
      try {
        const res = await api.getEventHub(forceRefresh);
        setHub(res);
        if (!selectedMeta || forceRefresh) {
          if (res.hotTopics && res.hotTopics.length > 0) {
            selectHotTopic(res.hotTopics[0]);
          } else if (res.daily?.lead?.title) {
            selectDailyLead(res);
          } else if (res.selectedItems && res.selectedItems.length > 0) {
            selectAihotItem(res.selectedItems[0], 'AIHOT 精选快讯');
          } else if (res.douyinHot && res.douyinHot.length > 0) {
            selectDouyinWord(res.douyinHot[0]);
          } else if (res.weiboHot && res.weiboHot.length > 0) {
            selectWeiboWord(res.weiboHot[0]);
          } else if (res.wechatChannelsHot && res.wechatChannelsHot.length > 0) {
            selectWechatChannelsItem(res.wechatChannelsHot[0]);
          }
        }
        if (forceRefresh) {
          onToast('✅ 已刷新 AIHOT、抖音、微博与视频号生态实时热点');
        }
      } catch (err: any) {
        const msg = err?.message || '加载事件发现台失败';
        setError(msg);
        if (forceRefresh) onToast(`❌ ${msg}`);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [
      onToast,
      selectAihotItem,
      selectDailyLead,
      selectDouyinWord,
      selectHotTopic,
      selectWechatChannelsItem,
      selectWeiboWord,
      selectedMeta,
    ]
  );

  useEffect(() => {
    loadHub(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const q = searchQuery.trim().toLowerCase();

  const filteredHotTopics = useMemo(() => {
    const list = hub?.hotTopics || [];
    if (!q) return list;
    return list.filter(
      (t) =>
        t.title.toLowerCase().includes(q) ||
        (t.source?.name || '').toLowerCase().includes(q) ||
        (t.sourceNames || []).some((s) => s.toLowerCase().includes(q))
    );
  }, [hub?.hotTopics, q]);

  const filteredDailySections = useMemo(() => {
    const sections = hub?.daily?.sections || [];
    if (!q) return sections;
    return sections
      .map((sec) => ({
        ...sec,
        items: (sec.items || []).filter(
          (it) =>
            it.title.toLowerCase().includes(q) ||
            (it.summary || '').toLowerCase().includes(q) ||
            (it.source?.name || '').toLowerCase().includes(q)
        ),
      }))
      .filter((sec) => sec.items.length > 0);
  }, [hub?.daily?.sections, q]);

  const dailyItemCount = useMemo(() => {
    const sections = hub?.daily?.sections || [];
    const secCount = sections.reduce((acc, s) => acc + (s.items?.length || 0), 0);
    return secCount + (hub?.daily?.lead?.title ? 1 : 0);
  }, [hub?.daily]);

  const filteredSelectedItems = useMemo(() => {
    const list = hub?.selectedItems || [];
    if (!q) return list;
    return list.filter(
      (it) =>
        it.title.toLowerCase().includes(q) ||
        (it.summary || '').toLowerCase().includes(q) ||
        (it.reason || '').toLowerCase().includes(q) ||
        (it.source?.name || '').toLowerCase().includes(q)
    );
  }, [hub?.selectedItems, q]);

  const filteredDouyinHot = useMemo(() => {
    const list = hub?.douyinHot || [];
    if (!q) return list;
    return list.filter((w) => w.title.toLowerCase().includes(q));
  }, [hub?.douyinHot, q]);

  const filteredWeiboHot = useMemo(() => {
    const list = hub?.weiboHot || [];
    if (!q) return list;
    return list.filter(
      (w) =>
        w.title.toLowerCase().includes(q) ||
        (w.category || '').toLowerCase().includes(q)
    );
  }, [hub?.weiboHot, q]);

  const filteredWechatChannelsHot = useMemo(() => {
    const list = hub?.wechatChannelsHot || [];
    if (!q) return list;
    return list.filter(
      (w) =>
        w.title.toLowerCase().includes(q) ||
        (w.summary || '').toLowerCase().includes(q) ||
        (w.sourceName || '').toLowerCase().includes(q)
    );
  }, [hub?.wechatChannelsHot, q]);

  const handleSendEventToEvaluation = async () => {
    if (!selectedMeta) return;
    setSendingEventEval(true);
    try {
      const refUrl = storyDetail?.links?.aihot || selectedMeta.originalUrl || selectedMeta.aihotUrl || '';
      const angles = (analysis?.angles || []).map((a) => `${a.angleName}：${a.hookTitle}`);
      const res = await api.createEvaluation({
        title: storyDetail?.title || selectedMeta.title,
        source_type: 'event_hub',
        source_id: selectedMeta.key,
        summary: displaySummary,
        source_platform: selectedMeta.sourceName,
        source_url: refUrl,
        heat_text: selectedMeta.heat || '',
        recommended_angles: angles,
      });
      setLastEvalId(res.evaluation.evaluation_id);
      onToast(res.created ? '📊 已加入选题评估并完成六维初评' : 'ℹ️ 该热点已在选题评估池中');
      setActiveTab('evaluations');
    } catch (err: any) {
      onToast(`❌ 加入选题评估失败：${err?.message || '未知错误'}`);
    } finally {
      setSendingEventEval(false);
    }
  };

  const handleSendAngleToEvaluation = async (angle: ViewpointAngle) => {
    const angleKey = `${selectedMeta?.key || 'evt'}-${angle.id}`;
    setSavingAngleId(angle.id);
    try {
      const refUrl = storyDetail?.links?.aihot || selectedMeta?.originalUrl || selectedMeta?.aihotUrl || '';
      const targetPlatform =
        angle.platform === 'douyin'
          ? 'douyin'
          : angle.platform === 'wechat'
            ? 'wechat_channels'
            : 'multi_platform';
      const res = await api.createEvaluation({
        title: angle.hookTitle,
        source_type: 'event_hub',
        source_id: angleKey,
        summary: `${angle.angleName}｜${angle.coreViewpoint}（开场：${angle.openingHook}）`,
        source_platform: selectedMeta?.sourceName || '热点与观点',
        source_url: refUrl,
        heat_text: selectedMeta?.heat || '',
        target_platform: targetPlatform,
        content_track: angle.track === 'ai_tools' ? 'ai_tools_practice' : 'ai_news_decode',
        recommended_angles: [angle.coreViewpoint, `3秒开场：${angle.openingHook}`],
      });
      setLastEvalId(res.evaluation.evaluation_id);
      setSavedAngles((prev) => ({ ...prev, [angleKey]: true }));
      onToast(res.created ? `📊 已加入选题评估：${angle.hookTitle}` : 'ℹ️ 该切角已在选题评估池中');
    } catch (err: any) {
      onToast(`❌ 加入选题评估失败：${err?.message || '未知错误'}`);
    } finally {
      setSavingAngleId(null);
    }
  };

  const handleCreateEpisodeFromAngle = (angle: ViewpointAngle) => {
    onCreateFromAngle({
      slug: angle.suggestedSlug,
      title: angle.hookTitle,
      shortTitle: angle.shortTitle,
      topic: `${angle.coreViewpoint}（开场：${angle.openingHook}）`,
      contentTrack: angle.track || 'ai_frontier',
    });
  };

  const displaySummary = storyDetail?.digest || selectedMeta?.digest || selectedMeta?.summary || '';
  const displayAihotUrl = storyDetail?.links?.aihot || selectedMeta?.aihotUrl;
  const displayOriginalUrl = selectedMeta?.originalUrl;

  return (
    <div>
      {/* Scheme A 统一顶栏 */}
      <div className="dash-topbar">
        <div className="dash-topbar-left">
          <div className="dash-topbar-title-group">
            <h1 className="dash-topbar-title">热点与观点</h1>
            {hub?.fetchedAt && (
              <span className="dash-date-chip">更新于 {formatTime(hub.fetchedAt)}</span>
            )}
          </div>
          <div className="dash-seg" role="tablist">
            <button
              type="button"
              className={`dash-seg-btn ${activeTab === 'hotTopics' ? 'active' : ''}`}
              onClick={() => setActiveTab('hotTopics')}
            >
              热点事件 ({hub?.hotTopics?.length || 0})
            </button>
            <button
              type="button"
              className={`dash-seg-btn ${activeTab === 'daily' ? 'active' : ''}`}
              onClick={() => setActiveTab('daily')}
            >
              今日日报 ({dailyItemCount})
            </button>
            <button
              type="button"
              className={`dash-seg-btn ${activeTab === 'selectedItems' ? 'active' : ''}`}
              onClick={() => setActiveTab('selectedItems')}
            >
              精选快讯 ({hub?.selectedItems?.length || 0})
            </button>
            <button
              type="button"
              className={`dash-seg-btn ${activeTab === 'douyinHot' ? 'active' : ''}`}
              onClick={() => setActiveTab('douyinHot')}
            >
              抖音热榜 ({hub?.douyinHot?.length || 0})
            </button>
            <button
              type="button"
              className={`dash-seg-btn ${activeTab === 'weiboHot' ? 'active' : ''}`}
              onClick={() => setActiveTab('weiboHot')}
            >
              微博热搜 ({hub?.weiboHot?.length || 0})
            </button>
            <button
              type="button"
              className={`dash-seg-btn ${activeTab === 'wechatChannelsHot' ? 'active' : ''}`}
              onClick={() => setActiveTab('wechatChannelsHot')}
            >
              视频号热点 ({hub?.wechatChannelsHot?.length || 0})
            </button>
            <button
              type="button"
              className={`dash-seg-btn ${activeTab === 'evaluations' ? 'active' : ''}`}
              onClick={() => setActiveTab('evaluations')}
            >
              📊 选题评估
            </button>
          </div>
        </div>
        <div className="header-actions">
          <button
            type="button"
            className="btn btn-sm btn-primary"
            onClick={() => loadHub(true)}
            disabled={refreshing}
          >
            <IconRefresh size={13} />
            {refreshing ? '刷新中...' : '刷新热点'}
          </button>
        </div>
      </div>

      {hub?.warnings && hub.warnings.length > 0 && (
        <div className="alert-list mb-14">
          {hub.warnings.map((w, idx) => (
            <div key={idx} className="alert-item alert-warn">
              ⚠️ {w}
            </div>
          ))}
        </div>
      )}

      {error && (
        <div className="alert-item alert-err mb-14">
          ❌ {error}
        </div>
      )}

      {activeTab === 'evaluations' ? (
        <TopicEvaluationTab
          onToast={onToast}
          onOpenInspirationHub={onOpenInspirationHub}
          initialSelectId={lastEvalId}
        />
      ) : loading && !hub ? (
        <div className="card text-center p-48 text-muted">
          正在并发拉取 AIHOT 热点聚合、抖音热榜、微博热搜与视频号生态实时热点...
        </div>
      ) : (
        <div className="event-hub-grid">
          {/* 左侧：事件流与筛选 */}
          <div className="event-feed-col">
            <div className="search-row">
              <input
                type="search"
                className="input input-compact w-full"
                style={{ height: 32 }}
                placeholder="关键词过滤当前列表（如 OpenAI、加密、英伟达、热搜词...）"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
              {searchQuery && (
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => setSearchQuery('')}
                >
                  清空
                </button>
              )}
            </div>

            {/* Tab 1: AIHOT 热点事件 */}
            {activeTab === 'hotTopics' && (
              <div className="event-feed-list">
                {filteredHotTopics.length === 0 ? (
                  <div className="card text-center p-24 text-muted">暂无匹配的 AIHOT 热点事件</div>
                ) : (
                  filteredHotTopics.map((topic) => {
                    const isActive = selectedMeta?.key === `hot-${topic.id}`;
                    return (
                      <div
                        role="button"
                        tabIndex={0}
                        key={topic.id}
                        className={`event-item ${isActive ? 'active' : ''}`}
                        onClick={() => selectHotTopic(topic)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            selectHotTopic(topic);
                          }
                        }}
                      >
                        <div className="flex items-center justify-between gap-8">
                          <div className="flex items-center gap-6 flex-wrap">
                            <span className={topic.rank <= 3 ? 'event-rank' : 'event-rank-muted'}>
                              #{topic.rank}
                            </span>
                            {topic.source?.name && (
                              <span className="badge badge-neutral">{topic.source.name}</span>
                            )}
                          </div>
                          <div className="flex items-center gap-6 nowrap">
                            <GradeBadge scoreCard={topic.scoreCard} compact />
                            {typeof topic.sourceCount === 'number' && (
                              <span className="badge badge-accent">{topic.sourceCount} 信源</span>
                            )}
                            {typeof topic.signalCount === 'number' && (
                              <span className="badge badge-neutral">{topic.signalCount} 信号</span>
                            )}
                          </div>
                        </div>
                        <h3 className="event-item-title">{topic.title}</h3>
                        {topic.sourceNames && topic.sourceNames.length > 0 && (
                          <div className="text-xs text-muted truncate">
                            讨论源：{topic.sourceNames.slice(0, 4).join(' · ')}
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            )}

            {/* Tab 2: AIHOT 今日日报 */}
            {activeTab === 'daily' && (
              <div className="event-feed-list">
                {hub?.daily?.lead?.title && (!q || hub.daily.lead.title.toLowerCase().includes(q) || (hub.daily.lead.leadParagraph || '').toLowerCase().includes(q)) && (
                  <div
                    role="button"
                    tabIndex={0}
                    className={`event-lead-card ${selectedMeta?.key === `daily-lead-${hub.daily.date || 'latest'}` ? 'active' : ''}`}
                    onClick={() => selectDailyLead(hub)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') selectDailyLead(hub);
                    }}
                  >
                    <div className="flex items-center justify-between gap-8">
                      <span className="badge badge-accent">今日日报头题</span>
                      {hub.daily.date && <span className="text-xs text-muted">{hub.daily.date}</span>}
                    </div>
                    <h3 className="event-item-title">{hub.daily.lead.title}</h3>
                    {hub.daily.lead.leadParagraph && (
                      <div className="text-sm text-soft lh-normal">{hub.daily.lead.leadParagraph}</div>
                    )}
                  </div>
                )}

                {filteredDailySections.length === 0 && !hub?.daily?.lead?.title ? (
                  <div className="card text-center p-24 text-muted">暂无今日日报数据</div>
                ) : (
                  filteredDailySections.map((sec) => (
                    <div key={sec.label} className="flex-col gap-6">
                      <div className="event-section-label">{sec.label}</div>
                      {sec.items.map((item) => {
                        const isActive = selectedMeta?.key === `item-${item.id}`;
                        return (
                          <button
                            type="button"
                            key={item.id}
                            className={`event-item ${isActive ? 'active' : ''}`}
                            onClick={() => selectAihotItem(item, `AIHOT 日报 · ${sec.label}`)}
                          >
                            <div className="flex items-center justify-between gap-8">
                              <span className="badge badge-neutral">
                                {item.source?.name || sec.label}
                              </span>
                            </div>
                            <h3 className="event-item-title">{item.title}</h3>
                            {item.summary && (
                              <div className="text-sm text-muted lh-normal">{item.summary}</div>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  ))
                )}
              </div>
            )}

            {/* Tab 3: AIHOT 精选快讯 */}
            {activeTab === 'selectedItems' && (
              <div className="event-feed-list">
                {filteredSelectedItems.length === 0 ? (
                  <div className="card text-center p-24 text-muted">暂无匹配的精选快讯</div>
                ) : (
                  filteredSelectedItems.map((item) => {
                    const isActive = selectedMeta?.key === `item-${item.id}`;
                    return (
                      <div
                        role="button"
                        tabIndex={0}
                        key={item.id}
                        className={`event-item ${isActive ? 'active' : ''}`}
                        onClick={() => selectAihotItem(item, 'AIHOT 精选快讯')}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            selectAihotItem(item, 'AIHOT 精选快讯');
                          }
                        }}
                      >
                        <div className="flex items-center justify-between gap-8">
                          <div className="flex items-center gap-6 flex-wrap">
                            {item.scoreCard ? (
                              <GradeBadge scoreCard={item.scoreCard} compact />
                            ) : typeof item.score === 'number' ? (
                              <span className="badge badge-accent">{item.score} 分</span>
                            ) : null}
                            {item.category && (
                              <span className="badge badge-neutral">{item.category}</span>
                            )}
                            {item.source?.name && (
                              <span className="badge badge-neutral">{item.source.name}</span>
                            )}
                          </div>
                          {item.publishedAt && (
                            <span className="text-xs text-muted nowrap">{formatTime(item.publishedAt)}</span>
                          )}
                        </div>
                        <h3 className="event-item-title">{item.title}</h3>
                        {item.summary && (
                          <div className="text-sm text-soft lh-normal">{item.summary}</div>
                        )}
                        {item.reason && (
                          <div className="text-xs text-accent lh-normal">
                            推荐理由：{item.reason}
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            )}

            {/* Tab 4: 抖音实时热榜 */}
            {activeTab === 'douyinHot' && (
              <div className="event-feed-list">
                {filteredDouyinHot.length === 0 ? (
                  <div className="card text-center p-24 text-muted">暂无抖音实时热榜词条</div>
                ) : (
                  filteredDouyinHot.map((word) => {
                    const isActive = selectedMeta?.key === `douyin-${word.rank}-${word.title}`;
                    return (
                      <div
                        role="button"
                        tabIndex={0}
                        key={`${word.rank}-${word.title}`}
                        className={`event-item ${isActive ? 'active' : ''}`}
                        onClick={() => selectDouyinWord(word)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            selectDouyinWord(word);
                          }
                        }}
                      >
                        <div className="flex items-center justify-between gap-8">
                          <div className="flex items-center gap-6">
                            <span className={word.rank <= 3 ? 'event-rank' : 'event-rank-muted'}>
                              #{word.rank}
                            </span>
                            {word.label ? (
                              <span className="badge badge-douyin">{String(word.label)}</span>
                            ) : (
                              <span className="badge badge-douyin">抖音热搜</span>
                            )}
                          </div>
                          <div className="flex items-center gap-6 nowrap">
                            <GradeBadge scoreCard={word.scoreCard} compact />
                            <span className="text-xs text-muted nowrap">{word.heat}</span>
                          </div>
                        </div>
                        <h3 className="event-item-title">{word.title}</h3>
                      </div>
                    );
                  })
                )}
              </div>
            )}

            {/* Tab 5: 微博实时热搜 */}
            {activeTab === 'weiboHot' && (
              <div className="event-feed-list">
                {filteredWeiboHot.length === 0 ? (
                  <div className="card text-center p-24 text-muted">暂无微博实时热搜词条</div>
                ) : (
                  filteredWeiboHot.map((word) => {
                    const isActive = selectedMeta?.key === `weibo-${word.rank}-${word.title}`;
                    return (
                      <div
                        role="button"
                        tabIndex={0}
                        key={`${word.rank}-${word.title}`}
                        className={`event-item ${isActive ? 'active' : ''}`}
                        onClick={() => selectWeiboWord(word)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            selectWeiboWord(word);
                          }
                        }}
                      >
                        <div className="flex items-center justify-between gap-8">
                          <div className="flex items-center gap-6 flex-wrap">
                            <span className={word.rank <= 3 ? 'event-rank' : 'event-rank-muted'}>
                              #{word.rank}
                            </span>
                            <span className="badge badge-accent">
                              {word.label ? `微博·${word.label}` : '微博热搜'}
                            </span>
                            {word.category && (
                              <span className="badge badge-neutral">{word.category}</span>
                            )}
                          </div>
                          <div className="flex items-center gap-6 nowrap">
                            <GradeBadge scoreCard={word.scoreCard} compact />
                            <span className="text-xs text-muted nowrap">{word.heat}</span>
                          </div>
                        </div>
                        <h3 className="event-item-title">{word.title}</h3>
                      </div>
                    );
                  })
                )}
              </div>
            )}

            {/* Tab 6: 微信视频号/微信生态实时热点 */}
            {activeTab === 'wechatChannelsHot' && (
              <div className="event-feed-list">
                <div className="text-xs text-muted" style={{ padding: '2px 4px' }}>
                  数据源：微信生态/腾讯实时热榜（免登录直连，适配视频号高转发选题）
                </div>
                {filteredWechatChannelsHot.length === 0 ? (
                  <div className="card text-center p-24 text-muted">暂无视频号生态热点词条</div>
                ) : (
                  filteredWechatChannelsHot.map((item) => {
                    const isActive = selectedMeta?.key === `wxch-${item.rank}-${item.title}`;
                    return (
                      <div
                        role="button"
                        tabIndex={0}
                        key={`${item.rank}-${item.title}`}
                        className={`event-item ${isActive ? 'active' : ''}`}
                        onClick={() => selectWechatChannelsItem(item)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            selectWechatChannelsItem(item);
                          }
                        }}
                      >
                        <div className="flex items-center justify-between gap-8">
                          <div className="flex items-center gap-6 flex-wrap">
                            <span className={item.rank <= 3 ? 'event-rank' : 'event-rank-muted'}>
                              #{item.rank}
                            </span>
                            <span className="badge badge-wechat">
                              {item.label || '微信生态'}
                            </span>
                            {item.sourceName && (
                              <span className="badge badge-neutral">{item.sourceName}</span>
                            )}
                          </div>
                          <div className="flex items-center gap-6 nowrap">
                            <GradeBadge scoreCard={item.scoreCard} compact />
                            <span className="text-xs text-muted nowrap">{item.heat}</span>
                          </div>
                        </div>
                        <h3 className="event-item-title">{item.title}</h3>
                        {item.summary && (
                          <div className="text-sm text-muted lh-normal">{item.summary}</div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            )}
          </div>

          {/* 右侧：粘性观点提炼台 */}
          <div className="viewpoint-sticky">
            {!selectedMeta ? (
              <div className="card text-center p-40 text-muted">
                请从左侧点击任意热点事件、日报或热搜词，系统将自动提炼事件脉络与 3 套爆款观点切角。
              </div>
            ) : (
              <div className="viewpoint-panel">
                <div className="flex-col gap-8">
                  <div className="flex items-center justify-between gap-8 flex-wrap">
                    <span className="text-xs fw-medium text-accent">观点提炼台</span>
                    <div className="flex items-center gap-6 flex-wrap">
                      <button
                        type="button"
                        className="btn btn-sm btn-primary"
                        disabled={sendingEventEval}
                        onClick={handleSendEventToEvaluation}
                      >
                        {sendingEventEval ? '评估中...' : '📊 加入选题评估'}
                      </button>
                      {displayAihotUrl && (
                        <a
                          href={displayAihotUrl}
                          target="_blank"
                          rel="noreferrer"
                          className="link-btn"
                        >
                          AIHOT 详情 <IconArrowUpRight size={12} />
                        </a>
                      )}
                      {displayOriginalUrl && (
                        <a
                          href={displayOriginalUrl}
                          target="_blank"
                          rel="noreferrer"
                          className="link-btn"
                        >
                          原文链接 <IconArrowUpRight size={12} />
                        </a>
                      )}
                    </div>
                  </div>

                  <h2 className="m-0 text-lg fw-medium">{storyDetail?.title || selectedMeta.title}</h2>

                  <div className="flex items-center gap-6 flex-wrap">
                    <span className="badge badge-neutral">{selectedMeta.sourceName}</span>
                    {selectedMeta.heat && <span className="badge badge-accent">{selectedMeta.heat}</span>}
                    {storyDetail?.sourceCount ? (
                      <span className="badge badge-neutral">
                        {storyDetail.sourceCount} 家信源 · {storyDetail.reportCount || 0} 篇报道
                      </span>
                    ) : null}
                  </div>
                </div>

                {storyWarning && (
                  <div className="alert-item alert-warn">⚠️ {storyWarning}</div>
                )}

                {analyzing ? (
                  <div className="card-subtle text-center p-24 text-muted">
                    正在拉取完整事件脉络并提炼观点...
                  </div>
                ) : (
                  <>
                    {/* Section 1: 事件脉络摘要 */}
                    <div className="viewpoint-section">
                      <h3 className="viewpoint-section-title">
                        <span>事件脉络摘要</span>
                      </h3>
                      {displaySummary && (
                        <div className="text-base text-soft lh-normal">{displaySummary}</div>
                      )}
                      {selectedMeta.reason && (
                        <div className="alert-item alert-ok">
                          精选理由：{selectedMeta.reason}
                        </div>
                      )}
                      {analysis?.keyFacts && analysis.keyFacts.length > 0 && (
                        <div className="flex items-center gap-6 flex-wrap">
                          {analysis.keyFacts.map((fact) => (
                            <span key={fact} className="badge badge-accent">
                              {fact}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    {/* Section 2: 3 个爆款切入观点 */}
                    <div className="viewpoint-section">
                      <h3 className="viewpoint-section-title">
                        <span>3 个爆款切入观点（找观点）</span>
                        <span className="text-xs text-faint">按双平台规则自动生成</span>
                      </h3>
                      <div className="flex-col gap-10">
                        {(analysis?.angles || []).map((angle) => {
                          const angleKey = `${selectedMeta.key}-${angle.id}`;
                          const isSaved = Boolean(savedAngles[angleKey]);
                          const platformClass =
                            angle.platform === 'douyin'
                              ? 'angle-douyin'
                              : angle.platform === 'wechat'
                                ? 'angle-wechat'
                                : 'angle-both';
                          const badgeClass =
                            angle.platform === 'douyin'
                              ? 'badge-douyin'
                              : angle.platform === 'wechat'
                                ? 'badge-wechat'
                                : 'badge-accent';
                          return (
                            <div key={angle.id} className={`angle-card ${platformClass}`}>
                              <div className="flex items-center justify-between gap-8 flex-wrap">
                                <div className="flex items-center gap-6">
                                  <span className={`badge ${badgeClass}`}>{angle.platformLabel}</span>
                                  <span className="text-sm fw-strong">{angle.angleName}</span>
                                </div>
                                <span className="font-mono text-xs text-faint">{angle.suggestedSlug}</span>
                              </div>

                              <div className="angle-field">
                                <span className="angle-field-label">主标题（≤20字）· 视频号短标题：{angle.shortTitle}</span>
                                <div className="text-md fw-medium">{angle.hookTitle}</div>
                              </div>

                              <div className="angle-field">
                                <span className="angle-field-label">核心锐评观点</span>
                                <div className="text-base text-soft lh-normal">{angle.coreViewpoint}</div>
                              </div>

                              <div className="angle-field">
                                <span className="angle-field-label">3 秒开场钩子口播</span>
                                <div className="text-sm text-muted lh-normal">{angle.openingHook}</div>
                              </div>

                              <div className="angle-field">
                                <span className="angle-field-label">置顶首评互动问题</span>
                                <div className="text-sm text-muted lh-normal">{angle.pinQuestion}</div>
                              </div>

                              <div className="flex items-center justify-end gap-8 mt-4">
                                <button
                                  type="button"
                                  className="btn btn-sm"
                                  disabled={savingAngleId === angle.id || isSaved}
                                  onClick={() => handleSendAngleToEvaluation(angle)}
                                >
                                  <IconPlus size={13} />
                                  {isSaved
                                    ? '已入选题评估'
                                    : savingAngleId === angle.id
                                      ? '评估中...'
                                      : '加入选题评估'}
                                </button>
                                {onCreateArticleFromAngle && (
                                  <button
                                    type="button"
                                    className="btn btn-sm"
                                    onClick={() =>
                                      onCreateArticleFromAngle({
                                        slug: angle.suggestedSlug,
                                        title: angle.hookTitle,
                                        digest: angle.coreViewpoint,
                                        track: angle.track === 'ai_tools' ? 'ai_tools_config' : 'bigtech_capital',
                                      })
                                    }
                                  >
                                    📝 建公众号深度
                                  </button>
                                )}
                                <button
                                  type="button"
                                  className="btn btn-sm btn-primary"
                                  onClick={() => handleCreateEpisodeFromAngle(angle)}
                                >
                                  <IconZap size={13} />
                                  建短视频立项
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>

                    {/* Section 3: 多方信源与大佬表态 */}
                    {((analysis?.firstPartyStatements && analysis.firstPartyStatements.length > 0) ||
                      (analysis?.mediaAndKolTakes && analysis.mediaAndKolTakes.length > 0)) && (
                      <div className="viewpoint-section">
                        <h3 className="viewpoint-section-title">
                          <span>多方信源与大佬表态</span>
                        </h3>

                        {analysis?.firstPartyStatements && analysis.firstPartyStatements.length > 0 && (
                          <div className="flex-col gap-6">
                            <span className="text-xs fw-medium text-accent">
                              一手官方声明 ({analysis.firstPartyStatements.length})
                            </span>
                            {analysis.firstPartyStatements.slice(0, 6).map((st, idx) => (
                              <div key={`fp-${idx}`} className="statement-item">
                                <div className="flex items-center justify-between gap-8">
                                  <span className="badge badge-accent">{st.sourceName}</span>
                                  {st.url && (
                                    <a
                                      href={st.url}
                                      target="_blank"
                                      rel="noreferrer"
                                      className="text-xs text-muted"
                                    >
                                      原帖 ↗
                                    </a>
                                  )}
                                </div>
                                <div className="text-sm fw-medium">{st.title}</div>
                                {st.summary && (
                                  <div className="text-xs text-muted lh-normal">{st.summary}</div>
                                )}
                              </div>
                            ))}
                          </div>
                        )}

                        {analysis?.mediaAndKolTakes && analysis.mediaAndKolTakes.length > 0 && (
                          <div className="flex-col gap-6">
                            <span className="text-xs fw-medium text-muted">
                              媒体与 KOL 观点 ({analysis.mediaAndKolTakes.length})
                            </span>
                            {analysis.mediaAndKolTakes.slice(0, 8).map((st, idx) => (
                              <div key={`mk-${idx}`} className="statement-item">
                                <div className="flex items-center justify-between gap-8">
                                  <span className="badge badge-neutral">{st.sourceName}</span>
                                  {st.url && (
                                    <a
                                      href={st.url}
                                      target="_blank"
                                      rel="noreferrer"
                                      className="text-xs text-muted"
                                    >
                                      原帖 ↗
                                    </a>
                                  )}
                                </div>
                                <div className="text-sm fw-medium">{st.title}</div>
                                {st.summary && (
                                  <div className="text-xs text-muted lh-normal">{st.summary}</div>
                                )}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
