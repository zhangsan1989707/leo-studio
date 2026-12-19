import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import { useStore } from '../store';
import type {
  EvaluationDimKey,
  EvaluationDimStatus,
  EvaluationStatus,
  EvaluationWeightsConfig,
  TopicEvaluationDetailResponse,
  TopicEvaluationItem,
  TopicEvaluationsSummary,
} from '../types';
import { IconArrowUpRight, IconPlus, IconRefresh } from './Icons';

interface Props {
  onToast: (msg: string) => void;
  onOpenInspirationHub?: () => void;
  initialSelectId?: string | null;
}

const DIM_ORDER: EvaluationDimKey[] = [
  'heat',
  'follower_growth',
  'monetization',
  'differentiation',
  'timeliness',
  'feasibility',
];

const STATUS_LABELS: Record<EvaluationStatus, string> = {
  pending: '待评估',
  pending_review: '待确认',
  approved: '已批准',
  promoted: '已转灵感中心',
  discarded: '已放弃',
  archived: '历史归档',
};

const CONFIDENCE_LABELS: Record<string, { label: string; cls: string }> = {
  high: { label: '高置信度', cls: 'badge-wechat' },
  medium: { label: '中置信度', cls: 'badge-accent' },
  low: { label: '低置信度', cls: 'badge-neutral' },
};

const ORIGIN_LABELS: Record<string, string> = {
  rule: '本地规则',
  ai: '外部Agent',
  human: '人工调整',
};

const FILTER_TABS: Array<{ key: string; label: string }> = [
  { key: 'active', label: '活跃评估' },
  { key: 'pending', label: '待评估' },
  { key: 'high_potential', label: '高价值机会' },
  { key: 'pending_review', label: '待确认' },
  { key: 'approved', label: '已批准' },
  { key: 'promoted', label: '已转灵感中心' },
  { key: 'discarded', label: '已放弃' },
  { key: 'archived', label: '历史归档' },
];

type DraftDim = {
  status: EvaluationDimStatus;
  score: string;
  evidence: string;
};

const formatDateTime = (iso?: string | null): string => {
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
    return iso || '';
  }
};

export const TopicEvaluationTab: React.FC<Props> = ({
  onToast,
  onOpenInspirationHub,
  initialSelectId,
}) => {
  const evaluationsVersion = useStore((s) => s.evaluationsVersion);

  const [items, setItems] = useState<TopicEvaluationItem[]>([]);
  const [summary, setSummary] = useState<TopicEvaluationsSummary>({
    pending: 0,
    pending_review: 0,
    high_potential: 0,
    approved: 0,
    promoted: 0,
    discarded: 0,
    archived: 0,
    this_week: 0,
  });
  const [weightsConfig, setWeightsConfig] = useState<EvaluationWeightsConfig | null>(null);
  const [loading, setLoading] = useState(true);

  const [statusFilter, setStatusFilter] = useState<string>('active');
  const [platformFilter, setPlatformFilter] = useState<string>('');
  const [sortBy, setSortBy] = useState<'score' | 'updated' | 'coverage'>('score');
  const [searchQuery, setSearchQuery] = useState('');

  const [selectedId, setSelectedId] = useState<string | null>(initialSelectId || null);
  const [detail, setDetail] = useState<TopicEvaluationDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  // Lightweight editable draft state for selected evaluation
  const [draftDims, setDraftDims] = useState<Record<EvaluationDimKey, DraftDim>>({} as Record<EvaluationDimKey, DraftDim>);
  const [draftAccount, setDraftAccount] = useState('route_a_personal_geek');
  const [draftTrack, setDraftTrack] = useState('ai_tools_practice');
  const [draftPlatform, setDraftPlatform] = useState('wechat_channels');
  const [draftAnglesText, setDraftAnglesText] = useState('');
  const [draftNote, setDraftNote] = useState('');
  const [busyAction, setBusyAction] = useState<string | null>(null);

  // Manual create modal
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newSummary, setNewSummary] = useState('');
  const [newUrl, setNewUrl] = useState('');
  const [newAccount, setNewAccount] = useState('route_a_personal_geek');
  const [newTrack, setNewTrack] = useState('ai_tools_practice');
  const [newPlatform, setNewPlatform] = useState('wechat_channels');

  // External Agent Prompt Pack / JSON Import modal (Zero Paid API)
  const [showAgentModal, setShowAgentModal] = useState(false);
  const [promptMarkdown, setPromptMarkdown] = useState('');
  const [promptCount, setPromptCount] = useState(0);
  const [importJsonText, setImportJsonText] = useState('');

  const loadList = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getEvaluations({
        status: statusFilter,
        target_platform: platformFilter || undefined,
        q: searchQuery.trim() || undefined,
        sort_by: sortBy,
        limit: 150,
      });
      setItems(res.items || []);
      if (res.summary) setSummary(res.summary);
      if (res.weights_config) setWeightsConfig(res.weights_config);
      setSelectedId((prev) => {
        if (initialSelectId && res.items.some((i) => i.evaluation_id === initialSelectId)) {
          return initialSelectId;
        }
        if (prev && res.items.some((i) => i.evaluation_id === prev)) return prev;
        return res.items[0]?.evaluation_id || null;
      });
    } catch (err: any) {
      onToast(`❌ 加载选题评估失败：${err?.message || '未知错误'}`);
    } finally {
      setLoading(false);
    }
  }, [initialSelectId, onToast, platformFilter, searchQuery, sortBy, statusFilter]);

  const loadDetail = useCallback(
    async (evalId: string) => {
      setDetailLoading(true);
      try {
        const res = await api.getEvaluationDetail(evalId);
        setDetail(res);
        const ev = res.evaluation;
        setDraftAccount(ev.account_positioning || 'route_a_personal_geek');
        setDraftTrack(ev.content_track || 'ai_tools_practice');
        setDraftPlatform(ev.target_platform || 'wechat_channels');
        setDraftAnglesText((ev.recommended_angles || []).join('\n'));
        setDraftNote(ev.reviewer_note || '');
        const nextDims = {} as Record<EvaluationDimKey, DraftDim>;
        for (const k of DIM_ORDER) {
          const d = ev.score_breakdown?.[k];
          nextDims[k] = {
            status: d?.status === 'known' ? 'known' : 'unknown',
            score: d?.status === 'known' && d.score !== null && d.score !== undefined ? String(d.score) : '',
            evidence: d?.evidence || '',
          };
        }
        setDraftDims(nextDims);
      } catch (err: any) {
        onToast(`❌ 加载评估详情失败：${err?.message || '未知错误'}`);
      } finally {
        setDetailLoading(false);
      }
    },
    [onToast]
  );

  useEffect(() => {
    loadList();
  }, [loadList, evaluationsVersion]);

  useEffect(() => {
    if (selectedId) {
      loadDetail(selectedId);
    } else {
      setDetail(null);
    }
  }, [selectedId, loadDetail]);

  const accountOptions = useMemo(() => {
    return (
      weightsConfig?.account_options || {
        account_positioning: [
          { value: 'route_a_personal_geek', label: '路线A · 个人极客/AI实战' },
          { value: 'ai_wind_vane_video', label: 'AI风向标 · 短视频科普' },
          { value: 'wechat_mp_deep', label: '公众号 · 我用AI做事' },
          { value: 'toutiao_leohang', label: '头条号 · Leohang' },
        ],
        content_track: [
          { value: 'ai_tools_practice', label: 'AI工具与实操提效' },
          { value: 'ai_news_decode', label: 'AI热点与行业解读' },
          { value: 'coding_agent', label: 'Coding Agent与自动化' },
          { value: 'monetization_case', label: '变现案例与商业拆解' },
          { value: 'general', label: '泛科技与通用观察' },
        ],
        target_platform: [
          { value: 'wechat_channels', label: '视频号' },
          { value: 'douyin', label: '抖音' },
          { value: 'wechat_mp', label: '公众号' },
          { value: 'toutiao', label: '头条号' },
          { value: 'multi_platform', label: '多平台分发' },
        ],
      }
    );
  }, [weightsConfig]);

  const optionLabel = useCallback(
    (group: 'account_positioning' | 'content_track' | 'target_platform', val?: string | null) => {
      if (!val) return '-';
      const hit = accountOptions[group].find((o) => o.value === val);
      return hit ? hit.label : val;
    },
    [accountOptions]
  );

  const handleSaveAdjustment = async () => {
    if (!detail) return;
    setBusyAction('adjust');
    try {
      const dimsPayload: Record<string, { status: 'known' | 'unknown'; score: number | null; evidence: string }> = {};
      for (const k of DIM_ORDER) {
        const d = draftDims[k];
        if (!d) continue;
        if (d.status === 'known') {
          const parsed = Number(d.score);
          if (Number.isNaN(parsed)) {
            onToast(`❌ 维度 ${k} 处于已知状态，请填写有效数字分值或切换为待补充`);
            setBusyAction(null);
            return;
          }
          dimsPayload[k] = { status: 'known', score: parsed, evidence: d.evidence };
        } else {
          dimsPayload[k] = { status: 'unknown', score: null, evidence: d.evidence };
        }
      }
      const angles = draftAnglesText
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean);
      await api.adjustEvaluation(detail.evaluation.evaluation_id, {
        dimensions: dimsPayload,
        account_positioning: draftAccount,
        content_track: draftTrack,
        target_platform: draftPlatform,
        recommended_angles: angles,
        reviewer_note: draftNote,
      });
      onToast('✅ 已保存人工调整（AI 原始评分已完整保留）');
      await Promise.all([loadList(), loadDetail(detail.evaluation.evaluation_id)]);
    } catch (err: any) {
      onToast(`❌ 保存调整失败：${err?.message || '未知错误'}`);
    } finally {
      setBusyAction(null);
    }
  };

  const handleReevaluate = async () => {
    if (!detail) return;
    setBusyAction('reeval');
    try {
      await api.reevaluateTopic(detail.evaluation.evaluation_id, {
        account_positioning: draftAccount,
        content_track: draftTrack,
        target_platform: draftPlatform,
      });
      onToast('🔄 已按最新账号/平台配置重新执行本地规则评估');
      await Promise.all([loadList(), loadDetail(detail.evaluation.evaluation_id)]);
    } catch (err: any) {
      onToast(`❌ 重新评估失败：${err?.message || '未知错误'}`);
    } finally {
      setBusyAction(null);
    }
  };

  const handleUpdateStatus = async (nextStatus: EvaluationStatus) => {
    if (!detail) return;
    setBusyAction(`status:${nextStatus}`);
    try {
      await api.updateEvaluationStatus(detail.evaluation.evaluation_id, nextStatus, draftNote || undefined);
      onToast(`✅ 评估状态已更新为「${STATUS_LABELS[nextStatus]}」`);
      await Promise.all([loadList(), loadDetail(detail.evaluation.evaluation_id)]);
    } catch (err: any) {
      onToast(`❌ 更新状态失败：${err?.message || '未知错误'}`);
    } finally {
      setBusyAction(null);
    }
  };

  const handlePromoteToInspiration = async () => {
    if (!detail) return;
    setBusyAction('promote');
    try {
      const res = await api.promoteEvaluationToTopic(detail.evaluation.evaluation_id);
      onToast(res.created ? '🚀 已沉淀为灵感中心候选选题' : 'ℹ️ 该选题已关联灵感中心候选选题');
      await Promise.all([loadList(), loadDetail(detail.evaluation.evaluation_id)]);
    } catch (err: any) {
      onToast(`❌ 沉淀至灵感中心失败：${err?.message || '未知错误'}`);
    } finally {
      setBusyAction(null);
    }
  };

  const handleCreateManual = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) {
      onToast('❌ 请输入选题标题');
      return;
    }
    setBusyAction('create');
    try {
      const res = await api.createEvaluation({
        title: newTitle.trim(),
        source_type: 'manual',
        summary: newSummary.trim(),
        source_url: newUrl.trim(),
        source_platform: '手动创建',
        account_positioning: newAccount,
        content_track: newTrack,
        target_platform: newPlatform,
      });
      setShowCreateModal(false);
      setNewTitle('');
      setNewSummary('');
      setNewUrl('');
      setStatusFilter('active');
      setSelectedId(res.evaluation.evaluation_id);
      onToast('✅ 已创建评估任务并完成本地规则六维初评');
      await loadList();
    } catch (err: any) {
      onToast(`❌ 创建评估任务失败：${err?.message || '未知错误'}`);
    } finally {
      setBusyAction(null);
    }
  };

  const handleOpenAgentModal = async () => {
    setShowAgentModal(true);
    setPromptMarkdown('正在生成外部 Agent Prompt Pack...');
    try {
      const pack = await api.getEvaluationPromptPack({
        ids: selectedId ? [selectedId] : undefined,
        status: 'pending',
        limit: 12,
      });
      setPromptMarkdown(pack.prompt_markdown);
      setPromptCount(pack.count);
    } catch (err: any) {
      setPromptMarkdown(`生成失败：${err?.message || '未知错误'}`);
    }
  };

  const handleImportAgentJson = async () => {
    if (!importJsonText.trim()) {
      onToast('❌ 请粘贴外部 Agent 返回的 JSON');
      return;
    }
    setBusyAction('import');
    try {
      const parsed = JSON.parse(importJsonText);
      const res = await api.importEvaluationAnalyses(parsed);
      onToast(`✅ 成功导入 ${res.imported_count} 条外部 Agent 评估（来源：${res.provider}/${res.model_name}）`);
      setImportJsonText('');
      setShowAgentModal(false);
      await loadList();
      if (selectedId) await loadDetail(selectedId);
    } catch (err: any) {
      onToast(`❌ 导入失败：${err?.message || 'JSON 格式或 Schema 校验未通过'}`);
    } finally {
      setBusyAction(null);
    }
  };

  const ev = detail?.evaluation || null;
  const isLegacy = ev?.score_version === 'legacy_v1_4dim';

  return (
    <div className="flex-col gap-12">
      {/* 顶部 4 个轻量化 KPI 概览 + 快捷操作 */}
      <div className="flex items-center justify-between gap-10 flex-wrap">
        <div className="flex items-center gap-8 flex-wrap">
          <button
            type="button"
            className="card-subtle"
            style={{ padding: '8px 14px', cursor: 'pointer', textAlign: 'left' }}
            onClick={() => setStatusFilter('pending')}
          >
            <div className="text-xs text-muted">待评估</div>
            <div className="text-lg fw-strong">{summary.pending}</div>
          </button>
          <button
            type="button"
            className="card-subtle"
            style={{ padding: '8px 14px', cursor: 'pointer', textAlign: 'left' }}
            onClick={() => setStatusFilter('high_potential')}
          >
            <div className="text-xs text-muted">高价值机会 (≥78)</div>
            <div className="text-lg fw-strong text-accent">{summary.high_potential}</div>
          </button>
          <button
            type="button"
            className="card-subtle"
            style={{ padding: '8px 14px', cursor: 'pointer', textAlign: 'left' }}
            onClick={() => setStatusFilter('approved')}
          >
            <div className="text-xs text-muted">已批准待沉淀</div>
            <div className="text-lg fw-strong">{summary.approved}</div>
          </button>
          <div className="card-subtle" style={{ padding: '8px 14px' }}>
            <div className="text-xs text-muted">本周评估 / 历史归档</div>
            <div className="text-lg fw-strong">
              {summary.this_week} <span className="text-xs text-muted fw-normal">/ {summary.archived}</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-8 flex-wrap">
          <button type="button" className="btn btn-sm" onClick={handleOpenAgentModal}>
            🤖 外部 Agent 评估包 / 导入
          </button>
          <button type="button" className="btn btn-sm btn-primary" onClick={() => setShowCreateModal(true)}>
            <IconPlus size={13} /> 手动建评估
          </button>
          <button type="button" className="btn btn-sm btn-ghost" onClick={loadList}>
            <IconRefresh size={13} />
          </button>
        </div>
      </div>

      {/* 筛选栏 */}
      <div className="flex items-center justify-between gap-8 flex-wrap">
        <div className="flex items-center gap-6 flex-wrap">
          {FILTER_TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              className={`btn btn-sm ${statusFilter === t.key ? 'btn-primary' : 'btn-ghost'}`}
              onClick={() => setStatusFilter(t.key)}
            >
              {t.label}
              {t.key === 'archived' && summary.archived > 0 ? ` (${summary.archived})` : ''}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-6 flex-wrap">
          <select
            className="input input-compact"
            value={platformFilter}
            onChange={(e) => setPlatformFilter(e.target.value)}
            aria-label="按目标平台筛选"
          >
            <option value="">全部目标平台</option>
            {accountOptions.target_platform.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <select
            className="input input-compact"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as 'score' | 'updated' | 'coverage')}
            aria-label="排序方式"
          >
            <option value="score">按评分排序</option>
            <option value="coverage">按覆盖率排序</option>
            <option value="updated">按最近更新</option>
          </select>
        </div>
      </div>

      {/* 主体：左列表 + 右轻量评估详情 */}
      <div className="event-hub-grid">
        <div className="event-feed-col">
          <div className="search-row">
            <input
              type="search"
              className="input input-compact w-full"
              style={{ height: 32 }}
              placeholder="搜索评估选题标题、摘要或来源平台..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>

          {loading ? (
            <div className="card text-center p-24 text-muted">正在加载选题评估列表...</div>
          ) : items.length === 0 ? (
            <div className="card text-center p-32 text-muted">
              当前筛选下暂无评估记录。可在左侧热点 Tab 点击「加入选题评估」，或点击右上角「手动建评估」。
            </div>
          ) : (
            <div className="event-feed-list">
              {items.map((item) => {
                const isActive = selectedId === item.evaluation_id;
                const isLegacyRow = item.score_version === 'legacy_v1_4dim';
                const conf = CONFIDENCE_LABELS[item.confidence_level] || CONFIDENCE_LABELS.low;
                const covPct = Math.round((item.coverage_ratio || 0) * 100);
                return (
                  <div
                    key={item.evaluation_id}
                    role="button"
                    tabIndex={0}
                    className={`event-item ${isActive ? 'active' : ''}`}
                    onClick={() => setSelectedId(item.evaluation_id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setSelectedId(item.evaluation_id);
                      }
                    }}
                  >
                    <div className="flex items-center justify-between gap-8 flex-wrap">
                      <div className="flex items-center gap-6 flex-wrap">
                        <span className="badge badge-neutral">
                          {STATUS_LABELS[item.evaluation_status] || item.evaluation_status}
                        </span>
                        <span className="badge badge-neutral">
                          {optionLabel('target_platform', item.target_platform)}
                        </span>
                        {item.source_platform && (
                          <span className="text-xs text-muted">{item.source_platform}</span>
                        )}
                      </div>
                      <div className="flex items-center gap-6 nowrap">
                        {isLegacyRow ? (
                          <span className="badge badge-neutral">
                            历史四维 {item.legacy_score_card?.total ?? '-'} 分
                          </span>
                        ) : (
                          <>
                            <span className="badge badge-accent">
                              {item.final_score !== null ? `${item.final_score} 分` : '待补充'}
                            </span>
                            <span className={`badge ${conf.cls}`}>
                              覆盖 {covPct}% ({item.known_dim_count}/6)
                            </span>
                          </>
                        )}
                      </div>
                    </div>

                    <h3 className="event-item-title">{item.title}</h3>

                    <div className="flex items-center justify-between gap-8 text-xs text-muted">
                      <span>{optionLabel('account_positioning', item.account_positioning)}</span>
                      <span>
                        {item.topic_id ? '✅ 已入灵感中心' : formatDateTime(item.updated_at)}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* 右侧：轻量化评估详情面板 */}
        <div className="viewpoint-sticky">
          {!ev ? (
            <div className="card text-center p-40 text-muted">
              请选择左侧一条评估记录查看六维评分、覆盖率、切入角度，并决定是否沉淀至灵感中心。
            </div>
          ) : detailLoading ? (
            <div className="card text-center p-32 text-muted">加载评估详情中...</div>
          ) : (
            <div className="viewpoint-panel">
              {/* 标题与元信息 */}
              <div className="flex-col gap-8">
                <div className="flex items-center justify-between gap-8 flex-wrap">
                  <div className="flex items-center gap-6 flex-wrap">
                    <span className="badge badge-accent">
                      {STATUS_LABELS[ev.evaluation_status] || ev.evaluation_status}
                    </span>
                    <span className="text-xs text-muted">
                      来源：{ev.source_platform || ev.source_type}
                    </span>
                    {ev.agent_provider && (
                      <span className="badge badge-neutral">
                        模型：{ev.agent_provider}/{ev.agent_model || '-'}
                      </span>
                    )}
                  </div>
                  {ev.source_url && (
                    <a href={ev.source_url} target="_blank" rel="noreferrer" className="link-btn">
                      原始信源 <IconArrowUpRight size={12} />
                    </a>
                  )}
                </div>

                <h2 className="m-0 text-lg fw-medium">{ev.title}</h2>
                {ev.summary && <div className="text-sm text-soft lh-normal">{ev.summary}</div>}
              </div>

              {/* 账号维度配置（账号定位 / 内容赛道 / 目标平台） */}
              {!isLegacy && (
                <div className="viewpoint-section">
                  <h3 className="viewpoint-section-title">
                    <span>账号与分发维度</span>
                    <span className="text-xs text-faint">评分基于账号价值，而非纯热点热度</span>
                  </h3>
                  <div className="flex items-center gap-8 flex-wrap">
                    <select
                      className="input input-compact flex-1"
                      value={draftAccount}
                      onChange={(e) => setDraftAccount(e.target.value)}
                    >
                      {accountOptions.account_positioning.map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                    <select
                      className="input input-compact flex-1"
                      value={draftTrack}
                      onChange={(e) => setDraftTrack(e.target.value)}
                    >
                      {accountOptions.content_track.map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                    <select
                      className="input input-compact"
                      value={draftPlatform}
                      onChange={(e) => setDraftPlatform(e.target.value)}
                    >
                      {accountOptions.target_platform.map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              )}

              {/* 评分总览：区分旧版四维归档 vs 新版六维 known/unknown */}
              {isLegacy ? (
                <div className="viewpoint-section">
                  <div className="alert-item alert-warn">
                    历史归档记录（来自旧版 IDEAS.md）：原样保留旧版四维评分，不伪造六维评分。如需按新版重评，可点击下方「按新版六维重新评估」。
                  </div>
                  {ev.legacy_score_card && (
                    <div className="card-subtle p-12 flex-col gap-6">
                      <div className="flex items-center justify-between">
                        <span className="fw-strong">
                          旧版总分：{ev.legacy_score_card.total} 分（{ev.legacy_score_card.grade} · {ev.legacy_score_card.label}）
                        </span>
                      </div>
                      <div className="flex items-center gap-8 flex-wrap text-xs text-muted">
                        <span>热度 {ev.legacy_score_card.dimensions?.heat}/25</span>
                        <span>适配 {ev.legacy_score_card.dimensions?.fit}/25</span>
                        <span>钩子 {ev.legacy_score_card.dimensions?.hook}/25</span>
                        <span>执行 {ev.legacy_score_card.dimensions?.execution}/25</span>
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="viewpoint-section">
                  <div className="flex items-center justify-between gap-8 flex-wrap">
                    <div>
                      <div className="text-xs text-muted">综合评估得分（有效权重归一化）</div>
                      <div className="flex items-baseline gap-8">
                        <span style={{ fontSize: 28, fontWeight: 700 }}>
                          {ev.final_score !== null ? ev.final_score : '待补充'}
                        </span>
                        <span className="text-sm text-muted">/ 100</span>
                        {ev.ai_score !== null && ev.final_score !== ev.ai_score && (
                          <span className="text-xs text-muted">（AI/规则初评 {ev.ai_score}）</span>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-6 flex-wrap">
                      <span className="badge badge-neutral">
                        覆盖率 {Math.round((ev.coverage_ratio || 0) * 100)}% · {ev.known_dim_count}/6 维已知
                      </span>
                      <span className={`badge ${(CONFIDENCE_LABELS[ev.confidence_level] || CONFIDENCE_LABELS.low).cls}`}>
                        {(CONFIDENCE_LABELS[ev.confidence_level] || CONFIDENCE_LABELS.low).label}
                      </span>
                    </div>
                  </div>

                  {/* 六维明细（支持 known / unknown 切换，未知维度不计入有效权重） */}
                  <div className="flex-col gap-8 mt-6">
                    {DIM_ORDER.map((dimKey) => {
                      const dimMeta = ev.score_breakdown?.[dimKey];
                      const maxW = dimMeta?.max_weight ?? weightsConfig?.dimensions?.[dimKey]?.weight ?? 10;
                      const label = dimMeta?.label ?? weightsConfig?.dimensions?.[dimKey]?.label ?? dimKey;
                      const draft = draftDims[dimKey] || { status: 'unknown', score: '', evidence: '' };
                      const isKnown = draft.status === 'known';
                      const originLabel = ORIGIN_LABELS[dimMeta?.origin || 'rule'] || dimMeta?.origin || '规则';
                      return (
                        <div key={dimKey} className="card-subtle" style={{ padding: '8px 10px' }}>
                          <div className="flex items-center justify-between gap-8 flex-wrap">
                            <div className="flex items-center gap-6">
                              <span className="text-sm fw-medium">{label}</span>
                              <span className="text-xs text-faint">权重 {maxW}</span>
                              <span className="badge badge-neutral" style={{ fontSize: 11 }}>
                                {originLabel}
                              </span>
                            </div>
                            <div className="flex items-center gap-6">
                              <button
                                type="button"
                                className={`btn btn-sm ${isKnown ? 'btn-primary' : 'btn-ghost'}`}
                                style={{ padding: '2px 8px', fontSize: 11 }}
                                onClick={() =>
                                  setDraftDims((prev) => ({
                                    ...prev,
                                    [dimKey]: {
                                      ...draft,
                                      status: isKnown ? 'unknown' : 'known',
                                      score: isKnown ? '' : draft.score || String(Math.round(maxW * 0.7)),
                                    },
                                  }))
                                }
                              >
                                {isKnown ? '已知' : '待补充'}
                              </button>
                              {isKnown ? (
                                <div className="flex items-center gap-4">
                                  <input
                                    type="number"
                                    min={0}
                                    max={maxW}
                                    step={0.5}
                                    className="input input-compact"
                                    style={{ width: 64, height: 26, textAlign: 'right' }}
                                    value={draft.score}
                                    onChange={(e) =>
                                      setDraftDims((prev) => ({
                                        ...prev,
                                        [dimKey]: { ...draft, score: e.target.value },
                                      }))
                                    }
                                  />
                                  <span className="text-xs text-muted">/ {maxW}</span>
                                </div>
                              ) : (
                                <span className="text-xs text-muted">不计入权重</span>
                              )}
                            </div>
                          </div>
                          <input
                            type="text"
                            className="input input-compact w-full mt-6"
                            style={{ height: 28, fontSize: 12 }}
                            placeholder={isKnown ? '评分依据...' : '说明缺少什么证据（待补充）...'}
                            value={draft.evidence}
                            onChange={(e) =>
                              setDraftDims((prev) => ({
                                ...prev,
                                [dimKey]: { ...draft, evidence: e.target.value },
                              }))
                            }
                          />
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* 切入角度与人工备注 */}
              <div className="viewpoint-section">
                <h3 className="viewpoint-section-title">
                  <span>内容切入角度与评估备注</span>
                </h3>
                <textarea
                  className="input w-full"
                  rows={2}
                  placeholder="每行一个切入角度（沉淀至灵感中心时自动带入）"
                  value={draftAnglesText}
                  onChange={(e) => setDraftAnglesText(e.target.value)}
                />
                <input
                  type="text"
                  className="input input-compact w-full mt-6"
                  placeholder="评估备注 / 调整理由（可选）"
                  value={draftNote}
                  onChange={(e) => setDraftNote(e.target.value)}
                />
              </div>

              {/* 决策操作栏 */}
              <div className="flex items-center justify-between gap-8 flex-wrap">
                <div className="flex items-center gap-6 flex-wrap">
                  <button
                    type="button"
                    className="btn btn-sm"
                    disabled={busyAction !== null}
                    onClick={handleReevaluate}
                  >
                    {busyAction === 'reeval' ? '评估中...' : isLegacy ? '按新版六维重新评估' : '重新本地评估'}
                  </button>
                  {!isLegacy && (
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      disabled={busyAction !== null}
                      onClick={handleSaveAdjustment}
                    >
                      {busyAction === 'adjust' ? '保存中...' : '保存人工调整'}
                    </button>
                  )}
                </div>

                <div className="flex items-center gap-6 flex-wrap">
                  {ev.evaluation_status !== 'approved' && ev.evaluation_status !== 'promoted' && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={busyAction !== null}
                      onClick={() => handleUpdateStatus('approved')}
                    >
                      ✅ 批准
                    </button>
                  )}
                  {ev.evaluation_status !== 'discarded' && ev.evaluation_status !== 'promoted' && (
                    <button
                      type="button"
                      className="btn btn-sm btn-ghost"
                      disabled={busyAction !== null}
                      onClick={() => handleUpdateStatus('discarded')}
                    >
                      放弃
                    </button>
                  )}
                  {ev.topic_id ? (
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      onClick={() => onOpenInspirationHub?.()}
                    >
                      💡 去灵感中心查看 ({ev.linked_topic_status || '已沉淀'})
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      disabled={busyAction !== null}
                      onClick={handlePromoteToInspiration}
                    >
                      {busyAction === 'promote' ? '沉淀中...' : '🚀 转入灵感中心'}
                    </button>
                  )}
                </div>
              </div>

              {/* 评分与决策追溯历史 */}
              {detail?.revisions && detail.revisions.length > 0 && (
                <div className="viewpoint-section">
                  <h3 className="viewpoint-section-title">
                    <span>评分追溯记录 ({detail.revisions.length})</span>
                  </h3>
                  <div className="flex-col gap-6">
                    {detail.revisions.slice(0, 6).map((rev) => (
                      <div key={rev.revision_id} className="text-xs text-muted flex items-center justify-between gap-8">
                        <span className="truncate">
                          [{rev.revision_type}] {rev.actor}
                          {rev.provider ? ` (${rev.provider}/${rev.model_name || '-'})` : ''}
                          {rev.score_value !== null && rev.score_value !== undefined ? ` · ${rev.score_value}分` : ''}
                          {rev.note ? ` · ${rev.note}` : ''}
                        </span>
                        <span className="nowrap">{formatDateTime(rev.created_at)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* 手动创建评估任务弹窗 */}
      {showCreateModal && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0,0,0,0.55)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 1000,
          }}
          onClick={() => setShowCreateModal(false)}
        >
          <form
            className="card p-20 flex-col gap-10"
            style={{ width: 520, maxWidth: '92vw' }}
            onClick={(e) => e.stopPropagation()}
            onSubmit={handleCreateManual}
          >
            <h3 className="m-0">手动创建选题评估</h3>
            <input
              type="text"
              className="input w-full"
              placeholder="选题标题（必填）"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              required
            />
            <textarea
              className="input w-full"
              rows={3}
              placeholder="背景摘要 / 观点线索（可选）"
              value={newSummary}
              onChange={(e) => setNewSummary(e.target.value)}
            />
            <input
              type="url"
              className="input w-full"
              placeholder="参考链接（可选）"
              value={newUrl}
              onChange={(e) => setNewUrl(e.target.value)}
            />
            <div className="flex items-center gap-8 flex-wrap">
              <select className="input input-compact flex-1" value={newAccount} onChange={(e) => setNewAccount(e.target.value)}>
                {accountOptions.account_positioning.map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
              <select className="input input-compact flex-1" value={newTrack} onChange={(e) => setNewTrack(e.target.value)}>
                {accountOptions.content_track.map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
              <select className="input input-compact" value={newPlatform} onChange={(e) => setNewPlatform(e.target.value)}>
                {accountOptions.target_platform.map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
            </div>
            <div className="flex items-center justify-end gap-8 mt-6">
              <button type="button" className="btn btn-sm btn-ghost" onClick={() => setShowCreateModal(false)}>
                取消
              </button>
              <button type="submit" className="btn btn-sm btn-primary" disabled={busyAction === 'create'}>
                {busyAction === 'create' ? '创建中...' : '创建并初评'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* 外部 Agent 零付费 API Prompt Pack 导出 & JSON 导入弹窗 */}
      {showAgentModal && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0,0,0,0.55)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 1000,
          }}
          onClick={() => setShowAgentModal(false)}
        >
          <div
            className="card p-20 flex-col gap-10"
            style={{ width: 680, maxWidth: '94vw', maxHeight: '88vh', overflowY: 'auto' }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between gap-8">
              <h3 className="m-0">外部 Agent 深度评估（零付费 API）</h3>
              <button type="button" className="btn btn-sm btn-ghost" onClick={() => setShowAgentModal(false)}>
                关闭
              </button>
            </div>
            <div className="text-xs text-muted">
              复制下方 Prompt Pack（共 {promptCount} 条选题）交给 Gemini / Claude / Antigravity 分析，再把返回的 JSON 粘贴到下方导入，系统将自动校验来源、版本并保留人工调整。
            </div>
            <textarea className="input font-mono w-full" rows={8} readOnly value={promptMarkdown} />
            <div className="flex items-center justify-end">
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  navigator.clipboard?.writeText(promptMarkdown);
                  onToast('📋 已复制 Prompt Pack 到剪贴板');
                }}
              >
                复制 Prompt Pack
              </button>
            </div>

            <div className="text-sm fw-medium mt-4">导入外部 Agent JSON 结果</div>
            <textarea
              className="input font-mono w-full"
              rows={7}
              placeholder='粘贴包含 schema_version, agent_provider, agent_model, items 的 JSON...'
              value={importJsonText}
              onChange={(e) => setImportJsonText(e.target.value)}
            />
            <div className="flex items-center justify-end gap-8">
              <button
                type="button"
                className="btn btn-sm btn-primary"
                disabled={busyAction === 'import'}
                onClick={handleImportAgentJson}
              >
                {busyAction === 'import' ? '校验导入中...' : '校验并导入 JSON'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
