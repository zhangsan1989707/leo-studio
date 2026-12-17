import React, { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { showToast } from '../store';
import type {
  GrowthBaselineRow,
  GrowthCalibrationResponse,
  GrowthDecisionSummary,
  GrowthExperimentItem,
  GrowthOpportunityItem,
  GrowthOverviewResponse,
  GrowthSignalItem,
  GrowthSnapshotDetailResponse,
  GrowthTrackStateItem,
} from '../types';

type GrowthTab = 'decisions' | 'baselines' | 'signals' | 'tracks' | 'calibration';

const PLATFORM_OPTIONS: Array<{ id: string; label: string }> = [
  { id: 'all', label: '全部四平台' },
  { id: 'douyin', label: '抖音' },
  { id: 'wechat_channels', label: '视频号' },
  { id: 'wechat_mp', label: '公众号' },
  { id: 'toutiao', label: '头条号' },
];

function actionBadgeClass(action?: string): string {
  if (action === 'scale_up' || action === 'publish') return 'badge-ok';
  if (action === 'hold_zero') return 'badge-warn';
  return 'badge-neutral';
}

function actionLabel(action?: string): string {
  switch (action) {
    case 'hold_zero':
      return '零发布观望 (hold_zero)';
    case 'publish':
      return '正常发布 (publish)';
    case 'scale_up':
      return '放量加更 (scale_up)';
    case 'experiment_only':
      return '实验样本 (experiment_only)';
    case 'scale_down':
      return '降频保底 (scale_down)';
    default:
      return action || '--';
  }
}

function statusBadgeClass(status?: string): string {
  if (status === 'approved' || status === 'executed' || status === 'running') return 'badge-ok';
  if (status === 'rejected' || status === 'expired') return 'badge-err';
  return 'badge-neutral';
}

function fmtNum(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '--';
  if (Number.isInteger(v)) return v.toLocaleString();
  return Number(v.toFixed(digits)).toLocaleString();
}

function fmtPct(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '--';
  return `${(v * 100).toFixed(2)}%`;
}

export const GrowthOSView: React.FC = () => {
  const [platform, setPlatform] = useState<string>('all');
  const [tab, setTab] = useState<GrowthTab>('decisions');
  const [loading, setLoading] = useState<boolean>(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [overview, setOverview] = useState<GrowthOverviewResponse | null>(null);
  const [decisions, setDecisions] = useState<GrowthDecisionSummary[]>([]);
  const [baselines, setBaselines] = useState<GrowthBaselineRow[]>([]);
  const [signals, setSignals] = useState<GrowthSignalItem[]>([]);
  const [opportunities, setOpportunities] = useState<GrowthOpportunityItem[]>([]);
  const [tracks, setTracks] = useState<GrowthTrackStateItem[]>([]);
  const [experiments, setExperiments] = useState<GrowthExperimentItem[]>([]);
  const [calibration, setCalibration] = useState<GrowthCalibrationResponse | null>(null);

  const [activeSnapshot, setActiveSnapshot] = useState<GrowthSnapshotDetailResponse | null>(null);
  const [snapshotLoading, setSnapshotLoading] = useState<boolean>(false);

  // Stage 4: Promote Signal -> Opportunity inline form
  const [promotingSignal, setPromotingSignal] = useState<GrowthSignalItem | null>(null);
  const [promoTitle, setPromoTitle] = useState<string>('');
  const [promoPlatform, setPromoPlatform] = useState<string>('all');
  const [promoDemand, setPromoDemand] = useState<number>(78);
  const [promoCompetition, setPromoCompetition] = useState<number>(35);
  const [promoAngle, setPromoAngle] = useState<string>('');

  // Stage 4: Create Controlled Experiment inline form
  const [expFormOpen, setExpFormOpen] = useState<boolean>(false);
  const [expName, setExpName] = useState<string>('');
  const [expPlatform, setExpPlatform] = useState<string>('douyin');
  const [expVariable, setExpVariable] = useState<string>('opening_hook');
  const [expMetric, setExpMetric] = useState<string>('views');
  const [expControl, setExpControl] = useState<string>('');
  const [expTreatment, setExpTreatment] = useState<string>('');
  const [expMinSample, setExpMinSample] = useState<number>(5);

  const loadAll = useCallback(async (plat: string) => {
    setLoading(true);
    setError(null);
    try {
      const [ov, dec, bl, sig, te] = await Promise.all([
        api.getGrowthOverview(plat),
        api.getGrowthDecisions(plat, 20, true),
        api.getGrowthBaselines(plat, 100),
        api.getGrowthSignals(plat, 50),
        api.getGrowthTracksExperiments(plat),
      ]);
      setOverview(ov);
      setDecisions(dec.decisions || []);
      setBaselines(bl.baselines || []);
      setSignals(sig.signals || []);
      setOpportunities(sig.opportunities || []);
      setTracks(te.tracks || []);
      setExperiments(te.experiments || []);
    } catch (err: any) {
      setError(err?.message || '加载增长决策 OS 数据失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll(platform);
  }, [platform, loadAll]);

  useEffect(() => {
    if (tab === 'calibration' && !calibration) {
      api.getGrowthCalibration().then(setCalibration).catch((err) => {
        setError(err?.message || '加载校准审计失败');
      });
    }
  }, [tab, calibration]);

  const openSnapshot = async (sha256: string) => {
    setSnapshotLoading(true);
    try {
      const detail = await api.getGrowthSnapshot(sha256);
      setActiveSnapshot(detail);
    } catch (err: any) {
      setError(err?.message || '读取快照失败');
    } finally {
      setSnapshotLoading(false);
    }
  };

  const handleSync = async () => {
    setBusyAction('sync');
    setError(null);
    try {
      const res = await api.syncGrowthState();
      showToast(
        `✅ 同步完成（${res.as_of_date}）：新增快照 ${res.migration.snapshots_inserted ?? 0}，刷新基线桶 ${res.baselines.buckets_computed ?? 0}`
      );
      await loadAll(platform);
    } catch (err: any) {
      setError(err?.message || '同步失败');
    } finally {
      setBusyAction(null);
    }
  };

  const handleGenerateDecisions = async () => {
    setBusyAction('generate');
    setError(null);
    try {
      const targetPlatforms = platform === 'all' ? undefined : [platform];
      const res = await api.generateGrowthDecisions({ platforms: targetPlatforms });
      showToast(`⚡ 已生成 ${res.generated_count} 条动态发布决策（${res.decision_date}）并固化不可变快照`);
      await loadAll(platform);
    } catch (err: any) {
      setError(err?.message || '生成决策失败');
    } finally {
      setBusyAction(null);
    }
  };

  const handleDecisionStatus = async (
    decisionId: string,
    status: 'approved' | 'rejected' | 'executed'
  ) => {
    setBusyAction(`dec:${decisionId}`);
    try {
      await api.updateGrowthDecisionStatus(decisionId, status);
      showToast(`✅ 决策状态已更新为 ${status}`);
      await loadAll(platform);
    } catch (err: any) {
      setError(err?.message || '更新决策状态失败');
    } finally {
      setBusyAction(null);
    }
  };

  const startPromoteSignal = (sig: GrowthSignalItem) => {
    setPromotingSignal(sig);
    setPromoTitle(sig.title);
    setPromoPlatform(platform === 'all' ? 'all' : platform);
    setPromoDemand(78);
    setPromoCompetition(35);
    setPromoAngle('');
  };

  const submitPromoteSignal = async () => {
    if (!promotingSignal || !promoTitle.trim()) return;
    setBusyAction('promote');
    try {
      const res = await api.promoteGrowthOpportunity({
        signal_ids: [promotingSignal.signal_id],
        title: promoTitle.trim(),
        target_platform: promoPlatform === 'all' ? null : promoPlatform,
        angle_summary: promoAngle.trim() || undefined,
        demand_score: promoDemand,
        competition_score: promoCompetition,
      });
      showToast(`✅ 已晋升内容机会：${res.opportunity.title}（综合分 ${res.opportunity.overall_score ?? '--'}）`);
      setPromotingSignal(null);
      await loadAll(platform);
    } catch (err: any) {
      setError(err?.message || '晋升内容机会失败');
    } finally {
      setBusyAction(null);
    }
  };

  const handleOpportunityStatus = async (
    opportunityId: string,
    status: 'approved' | 'rejected'
  ) => {
    setBusyAction(`opp:${opportunityId}`);
    try {
      await api.updateGrowthOpportunityStatus(opportunityId, status);
      showToast(`✅ 机会状态已更新为 ${status}`);
      await loadAll(platform);
    } catch (err: any) {
      setError(err?.message || '更新机会状态失败');
    } finally {
      setBusyAction(null);
    }
  };

  const submitCreateExperiment = async () => {
    if (!expName.trim() || !expVariable.trim()) return;
    setBusyAction('experiment');
    try {
      const res = await api.createGrowthExperiment({
        name: expName.trim(),
        platform: expPlatform,
        variable_name: expVariable.trim(),
        primary_metric: expMetric,
        control_desc: expControl.trim() || undefined,
        treatment_desc: expTreatment.trim() || undefined,
        min_sample_per_arm: expMinSample,
      });
      showToast(`🧪 已创建受控实验：${res.experiment.name}`);
      setExpFormOpen(false);
      setExpName('');
      setExpControl('');
      setExpTreatment('');
      await loadAll(platform);
    } catch (err: any) {
      setError(err?.message || '创建受控实验失败');
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <div>
      {/* 顶栏 */}
      <div className="dash-topbar">
        <div className="dash-topbar-left">
          <div className="dash-topbar-title-group">
            <h1 className="dash-topbar-title">增长决策 OS 2.0</h1>
            <span className="dash-date-chip">
              受控闭环 · Schema v{overview?.schema_version || '--'}
              {overview?.latest_backup ? ` · 最新备份 ${overview.latest_backup.backup_id}` : ''}
            </span>
          </div>
          <div className="pill-group">
            {PLATFORM_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                className={`filter-pill ${platform === opt.id ? 'active' : ''}`}
                onClick={() => setPlatform(opt.id)}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
        <div className="header-actions flex gap-6">
          <button
            className="btn btn-sm"
            onClick={handleSync}
            disabled={loading || busyAction !== null}
            title="幂等同步最新数据快照、刷新 5 维基线并扫描最新 x-scan 热点"
          >
            {busyAction === 'sync' ? '同步中...' : '🔄 同步快照与基线'}
          </button>
          <button
            className="btn btn-sm btn-primary"
            onClick={handleGenerateDecisions}
            disabled={loading || busyAction !== null}
            title="基于最新基线与机会池生成当日动态发布决策并写入不可变快照"
          >
            {busyAction === 'generate' ? '生成中...' : '⚡ 生成今日决策'}
          </button>
          <button className="btn btn-sm" onClick={() => loadAll(platform)} disabled={loading}>
            {loading ? '刷新中...' : '刷新'}
          </button>
        </div>
      </div>

      {error && (
        <div className="card border-red p-16 mb-16">
          <div className="text-red fw-medium">操作异常：{error}</div>
        </div>
      )}

      {!loading && overview && !overview.db_ready && (
        <div className="card p-24 text-center text-muted">
          尚未检测到 <code>data/growth.sqlite3</code>，请先完成阶段 1 数据库初始化。
        </div>
      )}

      {overview?.db_ready && (
        <>
          {/* 顶部核心资产统计 */}
          <div className="wb-kpi-strip">
            <div className="wb-kpi-tile">
              <div className="wb-kpi-label">本地资产 / 线上作品</div>
              <div className="wb-kpi-val">
                {overview.counts.contents ?? 0} / {overview.counts.content_publications ?? 0}
              </div>
              <div className="wb-kpi-sub">
                严格匹配零猜测 · {overview.counts.publication_metrics_snapshots ?? 0} 条指标快照
              </div>
            </div>
            <div className="wb-kpi-tile">
              <div className="wb-kpi-label">5 维平台基线桶</div>
              <div className="wb-kpi-val">{overview.counts.platform_baselines ?? 0}</div>
              <div className="wb-kpi-sub">按平台/形态/时长/观察窗/窗口严格隔离</div>
            </div>
            <div className="wb-kpi-tile">
              <div className="wb-kpi-label">市场信号 / 内容机会</div>
              <div className="wb-kpi-val">
                {overview.counts.market_signals ?? 0} / {overview.counts.content_opportunities ?? 0}
              </div>
              <div className="wb-kpi-sub">质量门控 + SHA-256 幂等去重</div>
            </div>
            <div className="wb-kpi-tile">
              <div className="wb-kpi-label">动态决策 / 不可变快照</div>
              <div className="wb-kpi-val">
                {overview.counts.daily_publish_decisions ?? 0} / {overview.counts.decision_input_snapshots ?? 0}
              </div>
              <div className="wb-kpi-sub">
                {overview.counts.decision_inputs ?? 0} 条输入引用（内容寻址自动去重）
              </div>
            </div>
          </div>

          {/* 四平台最新动态节奏卡片 */}
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
              gap: 12,
              marginBottom: 16,
            }}
          >
            {overview.platforms.map((p) => {
              const dec = p.latest_decision;
              return (
                <div key={p.platform} className="card p-16">
                  <div className="flex justify-between items-center mb-8">
                    <div className="fw-strong">{p.label}</div>
                    <span className={`badge ${actionBadgeClass(dec?.decision_action)}`}>
                      {dec ? `推荐 ${dec.recommended_count} 条` : '暂无决策'}
                    </span>
                  </div>
                  <div className="text-xs text-muted mb-8">
                    {dec ? `${actionLabel(dec.decision_action)} · ${dec.status}` : '尚未生成当日发布决策'}
                  </div>
                  <div className="text-xs text-muted">
                    线上作品 {p.total_publications}（严格匹配 {p.matched_publications} · {p.match_rate}%）
                  </div>
                  <div className="text-xs text-muted">
                    基线桶 {p.baseline_buckets}（最大样本 n={p.max_baseline_sample_size}） · 活跃赛道 {p.active_tracks} · 实验 {p.running_experiments}
                  </div>
                </div>
              );
            })}
          </div>

          {/* 子视图切换 */}
          <div className="dash-seg mb-16" role="tablist">
            <button
              className={`dash-seg-btn ${tab === 'decisions' ? 'active' : ''}`}
              onClick={() => setTab('decisions')}
            >
              动态决策与快照审计 ({decisions.length})
            </button>
            <button
              className={`dash-seg-btn ${tab === 'baselines' ? 'active' : ''}`}
              onClick={() => setTab('baselines')}
            >
              5 维平台基线 ({baselines.length})
            </button>
            <button
              className={`dash-seg-btn ${tab === 'signals' ? 'active' : ''}`}
              onClick={() => setTab('signals')}
            >
              市场信号与机会 ({signals.length}/{opportunities.length})
            </button>
            <button
              className={`dash-seg-btn ${tab === 'tracks' ? 'active' : ''}`}
              onClick={() => setTab('tracks')}
            >
              赛道与实验 ({tracks.length}/{experiments.length})
            </button>
            <button
              className={`dash-seg-btn ${tab === 'calibration' ? 'active' : ''}`}
              onClick={() => setTab('calibration')}
            >
              干净校准审计
            </button>
          </div>

          {/* Tab 1: 动态决策与快照审计 */}
          {tab === 'decisions' && (
            <div className="flex-col gap-12">
              <div className="card p-0 overflow-x-auto">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>日期 / 平台</th>
                      <th>推荐数</th>
                      <th>决策动作 / 状态</th>
                      <th>理由摘要</th>
                      <th>人工签核</th>
                      <th>不可变输入快照（点击检视）</th>
                    </tr>
                  </thead>
                  <tbody>
                    {decisions.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="text-center text-muted p-24">
                          当前筛选下暂无动态发布决策记录
                        </td>
                      </tr>
                    ) : (
                      decisions.map((d) => (
                        <tr key={d.decision_id}>
                          <td>
                            <div className="fw-medium">{d.platform_label || d.platform}</div>
                            <div className="ep-slug">{d.decision_date}</div>
                          </td>
                          <td className="fw-strong">{d.recommended_count}</td>
                          <td>
                            <div className="flex flex-col gap-4">
                              <span className={`badge ${actionBadgeClass(d.decision_action)}`}>
                                {actionLabel(d.decision_action)}
                              </span>
                              <span className={`badge ${statusBadgeClass(d.status)}`}>
                                {d.status}
                              </span>
                            </div>
                          </td>
                          <td className="text-xs" style={{ maxWidth: 300 }}>
                            {d.rationale_summary}
                          </td>
                          <td>
                            <div className="flex gap-4">
                              {d.status !== 'approved' && d.status !== 'executed' && (
                                <button
                                  className="btn btn-sm"
                                  disabled={busyAction === `dec:${d.decision_id}`}
                                  onClick={() => handleDecisionStatus(d.decision_id, 'approved')}
                                >
                                  批准
                                </button>
                              )}
                              {d.status === 'approved' && (
                                <button
                                  className="btn btn-sm btn-primary"
                                  disabled={busyAction === `dec:${d.decision_id}`}
                                  onClick={() => handleDecisionStatus(d.decision_id, 'executed')}
                                >
                                  标记已执行
                                </button>
                              )}
                              {d.status === 'proposed' && (
                                <button
                                  className="btn btn-sm btn-ghost"
                                  disabled={busyAction === `dec:${d.decision_id}`}
                                  onClick={() => handleDecisionStatus(d.decision_id, 'rejected')}
                                >
                                  驳回
                                </button>
                              )}
                            </div>
                          </td>
                          <td>
                            <div className="flex flex-wrap gap-6">
                              {(d.inputs || []).map((inp) => (
                                <button
                                  key={`${d.decision_id}-${inp.input_type}`}
                                  className="btn btn-sm"
                                  onClick={() => openSnapshot(inp.snapshot_sha256)}
                                  title={`SHA-256: ${inp.snapshot_sha256}`}
                                >
                                  {inp.verified ? '✅' : '⚠️'} {inp.input_type} ({inp.sha256_prefix.slice(0, 8)})
                                </button>
                              ))}
                            </div>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              {snapshotLoading && (
                <div className="card p-16 text-muted text-sm">正在校验并加载不可变快照...</div>
              )}

              {activeSnapshot && !snapshotLoading && (
                <div className="card p-16">
                  <div className="flex justify-between items-center mb-8">
                    <div>
                      <span className="fw-strong">不可变输入快照详情 · {activeSnapshot.payload_type}</span>{' '}
                      <span className={`badge ${activeSnapshot.verification.ok ? 'badge-ok' : 'badge-err'}`}>
                        {activeSnapshot.verification.ok ? 'SHA-256 严格校验通过' : '哈希校验异常'}
                      </span>
                    </div>
                    <button className="btn btn-sm" onClick={() => setActiveSnapshot(null)}>
                      关闭
                    </button>
                  </div>
                  <div className="text-xs text-muted mb-8">
                    SHA-256: <code>{activeSnapshot.snapshot_sha256}</code> · {activeSnapshot.byte_size} bytes · 创建于 {activeSnapshot.created_at}
                  </div>
                  <pre
                    style={{
                      maxHeight: 320,
                      overflow: 'auto',
                      fontSize: 12,
                      padding: 12,
                      borderRadius: 8,
                      background: 'rgba(0,0,0,0.22)',
                      margin: 0,
                    }}
                  >
                    {JSON.stringify(activeSnapshot.payload, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          )}

          {/* Tab 2: 5 维平台基线 */}
          {tab === 'baselines' && (
            <div className="card p-0 overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>平台</th>
                    <th>资产类型 / 时长桶</th>
                    <th>观察窗 / 统计窗</th>
                    <th>截止日</th>
                    <th>样本数</th>
                    <th>P50 主指标</th>
                    <th>P75</th>
                    <th>P90</th>
                    <th>P50 涨粉</th>
                    <th>均值完播率</th>
                  </tr>
                </thead>
                <tbody>
                  {baselines.length === 0 ? (
                    <tr>
                      <td colSpan={10} className="text-center text-muted p-24">
                        暂无基线数据
                      </td>
                    </tr>
                  ) : (
                    baselines.map((b) => (
                      <tr key={b.baseline_id}>
                        <td className="fw-medium">{b.platform_label}</td>
                        <td>
                          {b.asset_type} / <span className="text-muted">{b.length_bucket}</span>
                        </td>
                        <td>
                          <code>{b.obs_window}</code> / {b.time_window_days}d
                        </td>
                        <td className="text-xs text-muted">{b.as_of_date}</td>
                        <td>
                          <span className={`badge ${b.is_cold_start ? 'badge-neutral' : 'badge-ok'}`}>
                            n={b.sample_size}{b.is_cold_start ? ' (冷启动)' : ''}
                          </span>
                        </td>
                        <td className="fw-strong">{fmtNum(b.p50_primary_metric)}</td>
                        <td>{fmtNum(b.p75_primary_metric)}</td>
                        <td>{fmtNum(b.p90_primary_metric)}</td>
                        <td>{fmtNum(b.p50_new_followers)}</td>
                        <td>{fmtPct(b.mean_completion_rate)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          )}

          {/* Tab 3: 市场信号与内容机会 */}
          {tab === 'signals' && (
            <div className="flex-col gap-12">
              {promotingSignal && (
                <div className="card p-16">
                  <div className="flex justify-between items-center mb-12">
                    <div className="fw-strong">晋升市场信号为内容机会</div>
                    <button className="btn btn-sm" onClick={() => setPromotingSignal(null)}>
                      取消
                    </button>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 10 }}>
                    <div>
                      <div className="text-xs text-muted mb-4">机会标题</div>
                      <input
                        className="input w-full"
                        value={promoTitle}
                        onChange={(e) => setPromoTitle(e.target.value)}
                      />
                    </div>
                    <div>
                      <div className="text-xs text-muted mb-4">目标平台</div>
                      <select
                        className="input w-full"
                        value={promoPlatform}
                        onChange={(e) => setPromoPlatform(e.target.value)}
                      >
                        {PLATFORM_OPTIONS.map((o) => (
                          <option key={o.id} value={o.id}>
                            {o.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <div className="text-xs text-muted mb-4">需求分 (0-100)</div>
                      <input
                        type="number"
                        className="input w-full"
                        min={0}
                        max={100}
                        value={promoDemand}
                        onChange={(e) => setPromoDemand(Number(e.target.value))}
                      />
                    </div>
                    <div>
                      <div className="text-xs text-muted mb-4">竞争度 (0-100，越低越好)</div>
                      <input
                        type="number"
                        className="input w-full"
                        min={0}
                        max={100}
                        value={promoCompetition}
                        onChange={(e) => setPromoCompetition(Number(e.target.value))}
                      />
                    </div>
                  </div>
                  <div className="mt-8">
                    <div className="text-xs text-muted mb-4">切入角度备注（可选）</div>
                    <input
                      className="input w-full"
                      placeholder="例如：聚焦程序员工作流提效，强调实测数据对比"
                      value={promoAngle}
                      onChange={(e) => setPromoAngle(e.target.value)}
                    />
                  </div>
                  <div className="flex justify-end mt-12">
                    <button
                      className="btn btn-primary btn-sm"
                      disabled={busyAction === 'promote' || !promoTitle.trim()}
                      onClick={submitPromoteSignal}
                    >
                      {busyAction === 'promote' ? '晋升中...' : '确认晋升至机会池'}
                    </button>
                  </div>
                </div>
              )}

              {/* 内容机会池 */}
              <div className="card p-16">
                <div className="fw-strong mb-8">内容机会池（{opportunities.length}）</div>
                {opportunities.length === 0 ? (
                  <div className="text-sm text-muted">
                    当前暂无候选机会。点击下方市场信号右侧的「晋升为机会」即可进入动态发布决策队列。
                  </div>
                ) : (
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>机会标题</th>
                        <th>目标平台</th>
                        <th>综合分 / 需求 / 竞争</th>
                        <th>状态</th>
                        <th>操作</th>
                      </tr>
                    </thead>
                    <tbody>
                      {opportunities.map((o) => (
                        <tr key={o.opportunity_id}>
                          <td>
                            <div className="fw-medium">{o.title}</div>
                            {o.angle_summary && <div className="text-xs text-muted">{o.angle_summary}</div>}
                          </td>
                          <td>{o.target_platform || '全平台'}</td>
                          <td>
                            <span className="fw-strong">{o.overall_score ?? '--'}</span>{' '}
                            <span className="text-xs text-muted">
                              (需 {o.demand_score ?? '--'} / 竞 {o.competition_score ?? '--'})
                            </span>
                          </td>
                          <td>
                            <span className={`badge ${statusBadgeClass(o.status)}`}>{o.status}</span>
                          </td>
                          <td>
                            <div className="flex gap-4">
                              {o.status !== 'approved' && (
                                <button
                                  className="btn btn-sm"
                                  disabled={busyAction === `opp:${o.opportunity_id}`}
                                  onClick={() => handleOpportunityStatus(o.opportunity_id, 'approved')}
                                >
                                  批准
                                </button>
                              )}
                              {o.status !== 'rejected' && (
                                <button
                                  className="btn btn-sm btn-ghost"
                                  disabled={busyAction === `opp:${o.opportunity_id}`}
                                  onClick={() => handleOpportunityStatus(o.opportunity_id, 'rejected')}
                                >
                                  驳回
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>

              {/* 市场信号表 */}
              <div className="card p-0 overflow-x-auto">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>来源</th>
                      <th>标题 / 信号</th>
                      <th>质量分</th>
                      <th>强度分</th>
                      <th>观察时间</th>
                      <th>操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {signals.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="text-center text-muted p-24">
                          暂无市场信号
                        </td>
                      </tr>
                    ) : (
                      signals.map((s) => (
                        <tr key={s.signal_id}>
                          <td>
                            <span className="badge badge-neutral">{s.source_type}</span>
                            <div className="ep-slug">{s.source_name}</div>
                          </td>
                          <td>
                            <div className="fw-medium">{s.title}</div>
                            {s.source_url && (
                              <a
                                href={s.source_url}
                                target="_blank"
                                rel="noreferrer"
                                className="text-xs text-muted"
                              >
                                {s.source_url}
                              </a>
                            )}
                          </td>
                          <td>
                            <span className={`badge ${s.quality_score >= 0.8 ? 'badge-ok' : 'badge-neutral'}`}>
                              {s.quality_score.toFixed(2)}
                            </span>
                          </td>
                          <td>{s.signal_strength.toFixed(2)}</td>
                          <td className="text-xs text-muted">{s.observed_at}</td>
                          <td>
                            <button className="btn btn-sm" onClick={() => startPromoteSignal(s)}>
                              晋升为机会
                            </button>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Tab 4: 赛道与受控实验 */}
          {tab === 'tracks' && (
            <div className="flex-col gap-12">
              <div className="card p-16">
                <div className="fw-strong mb-8">分平台赛道生命周期（{tracks.length}）</div>
                {tracks.length === 0 ? (
                  <div className="text-sm text-muted">
                    尚未注册任何赛道状态（系统不预设长期赛道，将在后续真实市场信号晋升与实验验证中动态发现）。
                  </div>
                ) : (
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>赛道</th>
                        <th>平台</th>
                        <th>状态</th>
                        <th>独立样本数</th>
                        <th>胜率</th>
                        <th>最近评估</th>
                      </tr>
                    </thead>
                    <tbody>
                      {tracks.map((t) => (
                        <tr key={`${t.track_id}-${t.platform}`}>
                          <td className="fw-medium">{t.track_name}</td>
                          <td>{t.platform_label}</td>
                          <td><span className="badge badge-neutral">{t.state}</span></td>
                          <td>{t.sample_publications}</td>
                          <td>{t.win_rate != null ? fmtPct(t.win_rate) : '--'}</td>
                          <td className="text-xs text-muted">{t.last_evaluated_at}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>

              <div className="card p-16">
                <div className="flex justify-between items-center mb-8">
                  <div className="fw-strong">受控内容实验（{experiments.length}）</div>
                  <button
                    className={`btn btn-sm ${expFormOpen ? '' : 'btn-primary'}`}
                    onClick={() => setExpFormOpen((v) => !v)}
                  >
                    {expFormOpen ? '收起表单' : '+ 新建受控实验'}
                  </button>
                </div>

                {expFormOpen && (
                  <div className="card p-12 mb-12" style={{ background: 'rgba(255,255,255,0.03)' }}>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 10 }}>
                      <div>
                        <div className="text-xs text-muted mb-4">实验名称</div>
                        <input
                          className="input w-full"
                          placeholder="如：抖音前3秒数据反差钩子测试"
                          value={expName}
                          onChange={(e) => setExpName(e.target.value)}
                        />
                      </div>
                      <div>
                        <div className="text-xs text-muted mb-4">隔离平台</div>
                        <select
                          className="input w-full"
                          value={expPlatform}
                          onChange={(e) => setExpPlatform(e.target.value)}
                        >
                          {PLATFORM_OPTIONS.filter((o) => o.id !== 'all').map((o) => (
                            <option key={o.id} value={o.id}>
                              {o.label}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <div className="text-xs text-muted mb-4">测试变量</div>
                        <input
                          className="input w-full"
                          value={expVariable}
                          onChange={(e) => setExpVariable(e.target.value)}
                        />
                      </div>
                      <div>
                        <div className="text-xs text-muted mb-4">主指标</div>
                        <select
                          className="input w-full"
                          value={expMetric}
                          onChange={(e) => setExpMetric(e.target.value)}
                        >
                          <option value="views">views (播放量)</option>
                          <option value="reads">reads (阅读量)</option>
                          <option value="new_followers">new_followers (净涨粉)</option>
                          <option value="completion_rate">completion_rate (完播率)</option>
                        </select>
                      </div>
                      <div>
                        <div className="text-xs text-muted mb-4">每组最小样本 (≥3)</div>
                        <input
                          type="number"
                          className="input w-full"
                          min={3}
                          value={expMinSample}
                          onChange={(e) => setExpMinSample(Number(e.target.value))}
                        />
                      </div>
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginTop: 8 }}>
                      <input
                        className="input w-full"
                        placeholder="对照组说明（Control）"
                        value={expControl}
                        onChange={(e) => setExpControl(e.target.value)}
                      />
                      <input
                        className="input w-full"
                        placeholder="实验组说明（Treatment）"
                        value={expTreatment}
                        onChange={(e) => setExpTreatment(e.target.value)}
                      />
                    </div>
                    <div className="flex justify-end mt-12">
                      <button
                        className="btn btn-primary btn-sm"
                        disabled={busyAction === 'experiment' || !expName.trim() || !expVariable.trim()}
                        onClick={submitCreateExperiment}
                      >
                        {busyAction === 'experiment' ? '创建中...' : '确认创建实验'}
                      </button>
                    </div>
                  </div>
                )}

                {experiments.length === 0 ? (
                  <div className="text-sm text-muted">
                    当前无进行中的受控实验。实验引擎严格以独立发布记录计样本，达标前不会输出结论。
                  </div>
                ) : (
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>实验名称</th>
                        <th>平台</th>
                        <th>变量 / 主指标</th>
                        <th>状态</th>
                        <th>独立样本（组别）</th>
                        <th>最小样本门控</th>
                      </tr>
                    </thead>
                    <tbody>
                      {experiments.map((e) => (
                        <tr key={e.experiment_id}>
                          <td className="fw-medium">{e.name}</td>
                          <td>{e.platform_label}</td>
                          <td>{e.variable_name} / {e.primary_metric}</td>
                          <td><span className={`badge ${statusBadgeClass(e.status)}`}>{e.status}</span></td>
                          <td>{JSON.stringify(e.arm_samples)}</td>
                          <td>{e.min_sample_per_arm} / arm</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>
          )}

          {/* Tab 5: 干净校准审计 */}
          {tab === 'calibration' && (
            <div className="card p-16">
              <div className="fw-strong mb-8">
                Viral Scorer 干净校准审计（仅严格精确匹配样本，零 4-gram 模糊误配）
              </div>
              {!calibration?.report?.results ? (
                <div className="text-sm text-muted">正在计算干净 Spearman 相关性...</div>
              ) : (
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>平台</th>
                      <th>干净样本数</th>
                      <th>干净 Spearman ρ</th>
                      <th>干净结论</th>
                      <th>旧污染 ρ（对照）</th>
                      <th>Δρ 变化</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.values(calibration.report.results).map((c) => (
                      <tr key={c.platform}>
                        <td className="fw-medium">{c.platform}</td>
                        <td>{c.sample_size}</td>
                        <td className="fw-strong">{c.spearman_rho != null ? c.spearman_rho.toFixed(4) : '--'}</td>
                        <td>
                          <span className={`badge ${c.status === 'effective' ? 'badge-ok' : 'badge-err'}`}>
                            {c.status}
                          </span>
                        </td>
                        <td className="text-muted">
                          {c.legacy_polluted_rho != null
                            ? `${c.legacy_polluted_rho.toFixed(4)} (n=${c.legacy_polluted_n ?? '--'})`
                            : '--'}
                        </td>
                        <td>{c.delta_rho != null ? c.delta_rho.toFixed(4) : '--'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
};
