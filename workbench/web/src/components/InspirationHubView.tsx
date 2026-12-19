import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import { showToast } from '../store';
import type {
  InspirationAnalysis,
  InspirationAsset,
  InspirationAssetDetail,
  InspirationAssetsResponse,
  InspirationImportResult,
  InspirationInsight,
  InspirationOverview,
  InspirationPromptPack,
  InspirationScanResult,
  InspirationTopic,
  InspirationTopicDetail,
  InspirationTopicsResponse,
} from '../types';

// ── 状态枚举中文标签（对齐 services/inspiration/constants.py）─────────────────

const INGEST_LABEL: Record<string, string> = {
  discovered: '已发现',
  extracted: '已提取',
  analyzing: '分析中',
  analyzed: '已分析',
  failed: '失败',
  skipped_empty: '空内容',
};

const REVIEW_LABEL: Record<string, string> = {
  unready: '未就绪',
  pending_review: '待审核',
  adopted: '已采纳',
  deferred: '暂缓',
  rejected: '已拒绝',
  archived: '已归档',
};

const FILE_TYPE_LABEL: Record<string, string> = {
  markdown: 'Markdown',
  text: '文本',
  image: '图片',
  pdf: 'PDF',
  docx: 'Word',
  html: 'HTML',
  json: 'JSON',
  video: '视频',
  url_bookmark: '书签',
  other: '其他',
};

const CATEGORY_LABEL: Record<string, string> = {
  unclassified: '未分类',
  market_signal: '市场信号',
  content_topic: '内容选题',
  workflow_method: '工作流方法',
  growth_strategy: '增长策略',
  prompt_asset: '提示词资产',
  production_pack: '生产包',
  agent_collab: '智能体协作',
  visual_reference: '视觉参考',
  methodology: '方法论',
  other: '其他',
};

const VERDICT_LABEL: Record<string, string> = {
  WORTH_PRODUCING: '值得生产',
  REFERENCE_ONLY: '仅参考',
  LOW_VALUE: '低价值',
};

const ACTION_LABEL: Record<string, string> = {
  produce_now: '立即生产',
  adapt_later: '稍后改编',
  archive_reference: '归档参考',
};

const INSIGHT_KIND_LABEL: Record<string, string> = {
  growth_opportunity: '增长选题',
  viral_angle: '爆款角度',
  prompt: '提示词',
  methodology: '方法论',
  workflow: '工作流',
};

const INSIGHT_KIND_ICON: Record<string, string> = {
  growth_opportunity: '🎯',
  viral_angle: '⚡',
  prompt: '🧩',
  methodology: '📚',
  workflow: '🔧',
};

const TOPIC_REVIEW_LABEL: Record<string, string> = {
  pending_review: '待审核',
  adopted: '已采纳',
  rejected: '已驳回',
};

const TOPIC_PLATFORM_LABEL: Record<string, string> = {
  wechat_channels: '微信视频号',
  douyin: '抖音',
  wechat_mp: '公众号',
  novel: '小说',
  workflow: '工作流',
  general: '通用',
  all: '多平台',
};

function badgeClass(status: string): string {
  if (['analyzed', 'adopted', 'WORTH_PRODUCING', 'produce_now', 'succeeded', 'present', 'passed'].includes(status)) return 'badge badge-ok';
  if (['failed', 'rejected', 'LOW_VALUE', 'archive_reference', 'missing'].includes(status)) return 'badge badge-err';
  if (['analyzing', 'pending_review', 'REFERENCE_ONLY', 'adapt_later', 'deferred', 'warning', 'partial'].includes(status)) return 'badge badge-warn';
  return 'badge badge-neutral';
}

function fmtSize(bytes: number | null | undefined): string {
  if (bytes == null || Number.isNaN(bytes)) return '--';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

function fmtTime(iso: string | null | undefined): string {
  if (!iso) return '--';
  try {
    return new Date(iso).toLocaleString('zh-CN', { hour12: false });
  } catch {
    return iso;
  }
}

function downloadText(content: string, filename: string) {
  const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/**
 * 为灵感素材生成安全、唯一且不以连字符开头/结尾的 ASCII slug。
 * - 优先提取规范化后的英文/数字片段并折叠连续连字符；
 * - 纯中文或英文片段过短时，附加稳定的资产短 ID 后缀，确保唯一且合法。
 */
function buildSafeVideoTaskSlug(asset: InspirationAsset): string {
  const idSuffix = (asset.asset_id || '')
    .replace(/^ins_/, '')
    .replace(/[^a-zA-Z0-9]/g, '')
    .toLowerCase()
    .slice(0, 8) || 'asset';
  const asciiStem = (asset.file_name || '')
    .replace(/\.[^.]+$/, '')
    .replace(/[^a-zA-Z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .toLowerCase()
    .slice(0, 44)
    .replace(/-+$/g, '');
  const alnumCount = asciiStem.replace(/[^a-z0-9]/g, '').length;
  if (alnumCount < 3) {
    return `insp-${idSuffix}`;
  }
  return `${asciiStem}-${idSuffix.slice(0, 6)}`;
}

type HubTab = 'inbox' | 'assets' | 'analysis' | 'topics';

export const InspirationHubView: React.FC = () => {
  const [tab, setTab] = useState<HubTab>('inbox');
  const [overview, setOverview] = useState<InspirationOverview | null>(null);
  const [loadingOverview, setLoadingOverview] = useState(true);

  // 收件箱扫描
  const [scanning, setScanning] = useState(false);
  const [dryRun, setDryRun] = useState(false);
  const [scanResult, setScanResult] = useState<InspirationScanResult | null>(null);
  const [scanRuns, setScanRuns] = useState<Array<Record<string, unknown>>>([]);

  // 素材列表
  const [assetsResp, setAssetsResp] = useState<InspirationAssetsResponse | null>(null);
  const [loadingAssets, setLoadingAssets] = useState(false);
  const [q, setQ] = useState('');
  const [fIngest, setFIngest] = useState('');
  const [fReview, setFReview] = useState('');
  const [fType, setFType] = useState('');
  const [offset, setOffset] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<InspirationAssetDetail | null>(null);
  const [analysis, setAnalysis] = useState<InspirationAnalysis | null>(null);
  const [analyzing, setAnalyzing] = useState(false);

  // 分析任务
  const [pack, setPack] = useState<InspirationPromptPack | null>(null);
  const [exporting, setExporting] = useState(false);
  const [importText, setImportText] = useState('');
  const [importResult, setImportResult] = useState<InspirationImportResult | null>(null);
  const [importing, setImporting] = useState(false);
  const [newlyCreatedTopicIds, setNewlyCreatedTopicIds] = useState<string[]>([]);

  // 候选选题（S1.4.5）
  const [topicsResp, setTopicsResp] = useState<InspirationTopicsResponse | null>(null);
  const [loadingTopics, setLoadingTopics] = useState(false);
  const [fTopicStatus, setFTopicStatus] = useState('');
  const [selectedTopicId, setSelectedTopicId] = useState<string | null>(null);
  const [topicDetail, setTopicDetail] = useState<InspirationTopicDetail | null>(null);
  const [generating, setGenerating] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editForm, setEditForm] = useState<{ title: string; summary: string; angle: string; target_platform: string }>({
    title: '',
    summary: '',
    angle: '',
    target_platform: '',
  });
  const [topicBusy, setTopicBusy] = useState(false);
  const [topicReviewer, setTopicReviewer] = useState('leo');

  const PAGE_SIZE = 50;

  const loadOverview = useCallback(async () => {
    setLoadingOverview(true);
    try {
      const res = await api.getInspirationOverview();
      setOverview(res);
    } catch (e: any) {
      showToast(`❌ ${e.message || '加载灵感总览失败'}`);
    } finally {
      setLoadingOverview(false);
    }
  }, []);

  const loadAssets = useCallback(
    async (resetOffset = false) => {
      setLoadingAssets(true);
      try {
        const nextOffset = resetOffset ? 0 : offset;
        if (resetOffset) setOffset(0);
        const res = await api.getInspirationAssets({
          q: q || undefined,
          ingest_status: fIngest || undefined,
          review_status: fReview || undefined,
          file_type: fType || undefined,
          limit: PAGE_SIZE,
          offset: nextOffset,
        });
        setAssetsResp(res);
        if (resetOffset && res.items.length > 0) {
          setSelectedId((prev) => prev || res.items[0].asset_id);
        }
      } catch (e: any) {
        showToast(`❌ ${e.message || '加载素材列表失败'}`);
      } finally {
        setLoadingAssets(false);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [q, fIngest, fReview, fType, offset]
  );

  const loadScanRuns = useCallback(async () => {
    try {
      const res = await api.getInspirationScanRuns(20);
      setScanRuns(res.items || []);
    } catch (e: any) {
      showToast(`❌ ${e.message || '加载扫描记录失败'}`);
    }
  }, []);

  const loadDetail = useCallback(async (assetId: string) => {
    try {
      const [d, a] = await Promise.all([
        api.getInspirationAssetDetail(assetId),
        api.getInspirationAssetAnalysis(assetId).catch(() => null),
      ]);
      setDetail(d);
      setAnalysis(a);
    } catch (e: any) {
      showToast(`❌ ${e.message || '加载素材详情失败'}`);
    }
  }, []);

  useEffect(() => {
    loadOverview();
    loadScanRuns();
  }, [loadOverview, loadScanRuns]);

  useEffect(() => {
    if (tab === 'assets') loadAssets(true);
  }, [tab]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (selectedId) loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  const handleScan = async () => {
    setScanning(true);
    setScanResult(null);
    try {
      const res = await api.scanInspirationInbox({ dryRun });
      setScanResult(res);
      showToast(res.ok ? '✅ 收件箱扫描完成' : '⚠️ 扫描完成但有失败项');
      await Promise.all([loadOverview(), loadScanRuns()]);
      if (!dryRun && tab !== 'assets') setTab('assets');
    } catch (err: any) {
      showToast(`❌ ${err.message || '扫描失败'}`);
    } finally {
      setScanning(false);
    }
  };

  const handleAnalyze = async (asset: InspirationAsset) => {
    setAnalyzing(true);
    try {
      await api.analyzeInspirationAsset(asset.asset_id, { provider: 'mock', forceRerun: false });
      showToast('✅ 离线规则分析完成（Mock，不产生模型成本）');
      await Promise.all([loadOverview(), loadDetail(asset.asset_id), loadAssets()]);
    } catch (err: any) {
      showToast(`❌ ${err.message || '分析失败'}`);
    } finally {
      setAnalyzing(false);
    }
  };

  const handleExportPack = async () => {
    setExporting(true);
    setPack(null);
    try {
      const res = await api.getInspirationPromptPack({ limit: 20 });
      setPack(res);
      if (res.count > 0) {
        showToast(`📦 已导出任务包（${res.count} 份素材）`);
      } else {
        showToast('ℹ️ 当前没有待分析素材（需先提取文本内容）');
      }
    } catch (err: any) {
      showToast(`❌ ${err.message || '导出失败'}`);
    } finally {
      setExporting(false);
    }
  };

  const handleImport = async () => {
    if (!importText.trim()) {
      showToast('⚠️ 请先粘贴外部智能体返回的 JSON 结果');
      return;
    }
    let payload: unknown;
    try {
      payload = JSON.parse(importText);
    } catch {
      showToast('❌ 粘贴内容不是合法 JSON');
      return;
    }
    setImporting(true);
    setImportResult(null);
    setNewlyCreatedTopicIds([]);
    try {
      const beforeTopics = await api.getInspirationTopics({ limit: 200, offset: 0 }).catch(() => null);
      const beforeIds = new Set((beforeTopics?.items || []).map((t) => t.topic_id));

      const res = await api.importInspirationAnalyses(payload);
      setImportResult(res);
      const rep = res.import;
      const newTopicsCount = res.topics?.created ?? 0;

      if (newTopicsCount > 0) {
        const afterTopics = await api.getInspirationTopics({ limit: 200, offset: 0 }).catch(() => null);
        if (afterTopics) {
          setTopicsResp(afterTopics);
          const createdIds = afterTopics.items
            .filter((t) => !beforeIds.has(t.topic_id))
            .map((t) => t.topic_id);
          setNewlyCreatedTopicIds(createdIds);
        }
      }

      showToast(
        `✅ 导入完成：新增分析 ${rep.imported_count} 条 · 新增候选选题 ${newTopicsCount} 条${rep.skipped_duplicate_count > 0 ? ` · 跳过重复 ${rep.skipped_duplicate_count}` : ''}${rep.failed_count > 0 ? ` · 失败 ${rep.failed_count}` : ''}`
      );
      await Promise.all([loadOverview(), loadAssets()]);
    } catch (err: any) {
      showToast(`❌ ${err.message || '导入失败'}`);
    } finally {
      setImporting(false);
    }
  };

  const handleJumpToNewTopics = async () => {
    setFTopicStatus('');
    setTab('topics');
    setLoadingTopics(true);
    try {
      const res = await api.getInspirationTopics({ limit: 100, offset: 0 });
      setTopicsResp(res);
      const targetId = newlyCreatedTopicIds[0] || res.items[0]?.topic_id || null;
      if (targetId) {
        setSelectedTopicId(targetId);
      }
    } catch (e: any) {
      showToast(`❌ ${e.message || '加载候选选题失败'}`);
    } finally {
      setLoadingTopics(false);
    }
  };

  const handleCreateVideoTask = async (asset: InspirationAsset) => {
    try {
      const res = await api.createVideoTask({
        slug: buildSafeVideoTaskSlug(asset),
        title: asset.title || asset.file_name,
        engine_type: 'cinematic_v3',
        target_platform: 'wechat_channels',
        source_type: 'inspiration_asset',
        source_ref_id: asset.asset_id,
      });
      showToast(`✅ 已创建视频生产任务 ${res.task.slug}（来源：灵感资产）`);
    } catch (err: any) {
      showToast(`❌ ${err.message || '创建视频生产任务失败'}`);
    }
  };

  // ── 候选选题（S1.4.5）──────────────────────────────────────────────────────

  const loadTopics = useCallback(async () => {
    setLoadingTopics(true);
    try {
      const res = await api.getInspirationTopics({
        review_status: fTopicStatus || undefined,
        limit: 100,
        offset: 0,
      });
      setTopicsResp(res);
      if (!selectedTopicId && res.items.length > 0) {
        setSelectedTopicId(res.items[0].topic_id);
      }
    } catch (e: any) {
      showToast(`❌ ${e.message || '加载候选选题失败'}`);
    } finally {
      setLoadingTopics(false);
    }
  }, [fTopicStatus]); // eslint-disable-line react-hooks/exhaustive-deps

  const loadTopicDetail = useCallback(async (topicId: string) => {
    try {
      const res = await api.getInspirationTopic(topicId);
      setTopicDetail(res);
    } catch (e: any) {
      showToast(`❌ ${e.message || '加载选题详情失败'}`);
    }
  }, []);

  useEffect(() => {
    if (tab === 'topics') loadTopics();
  }, [tab, loadTopics]);

  useEffect(() => {
    if (selectedTopicId) loadTopicDetail(selectedTopicId);
  }, [selectedTopicId, loadTopicDetail]);

  const handleGenerateTopics = async () => {
    setGenerating(true);
    try {
      const res = await api.generateInspirationTopics();
      if (res.needs_migration) {
        showToast('⚠️ 灵感库缺少 0004 候选选题表迁移，请先执行数据库迁移后重试');
      } else {
        showToast(`✅ 已扫描洞察：新增 ${res.created} · 跳过已存在 ${res.skipped_existing} · 待处理 ${res.total_eligible}`);
      }
      await loadTopics();
    } catch (err: any) {
      showToast(`❌ ${err.message || '生成候选选题失败'}`);
    } finally {
      setGenerating(false);
    }
  };

  const handleStartEdit = (t: InspirationTopic) => {
    setEditing(true);
    setEditForm({
      title: t.title || '',
      summary: t.summary || '',
      angle: t.angle || '',
      target_platform: t.target_platform || '',
    });
  };

  const handleSaveEdit = async () => {
    if (!topicDetail) return;
    if (!editForm.title.trim()) {
      showToast('⚠️ 标题不能为空');
      return;
    }
    setTopicBusy(true);
    try {
      await api.updateInspirationTopic(topicDetail.topic.topic_id, {
        title: editForm.title.trim(),
        summary: editForm.summary.trim() || null,
        angle: editForm.angle.trim() || null,
        target_platform: editForm.target_platform.trim() || null,
      });
      showToast('✅ 选题已保存（人工修改将不被后续 AI 导入覆盖）');
      setEditing(false);
      await Promise.all([loadTopics(), loadTopicDetail(topicDetail.topic.topic_id)]);
    } catch (err: any) {
      showToast(`❌ ${err.message || '保存选题失败'}`);
    } finally {
      setTopicBusy(false);
    }
  };

  const handleReviewTopic = async (topicId: string, status: 'adopted' | 'rejected') => {
    setTopicBusy(true);
    try {
      await api.reviewInspirationTopic(topicId, status, topicReviewer || undefined);
      showToast(status === 'adopted' ? '✅ 已通过审核，可转视频生产' : '⛔ 已驳回');
      await Promise.all([loadTopics(), loadTopicDetail(topicId)]);
    } catch (err: any) {
      showToast(`❌ ${err.message || '审核失败'}`);
    } finally {
      setTopicBusy(false);
    }
  };

  const handlePromoteTopic = async (topic: InspirationTopic) => {
    setTopicBusy(true);
    try {
      const res = await api.promoteTopicToVideoTask(topic.topic_id, 'cinematic_v3');
      showToast(`🎬 已创建视频生产任务 ${res.task.slug}（继承素材 + 选题追溯）`);
      await Promise.all([loadTopicDetail(topic.topic_id)]);
    } catch (err: any) {
      showToast(`❌ ${err.message || '选题转视频任务失败'}`);
    } finally {
      setTopicBusy(false);
    }
  };

  // ── 总览统计卡片 ────────────────────────────────────────────────────────────

  const ovCards = useMemo(() => {
    if (!overview) return [];
    return [
      { label: '素材总数', value: overview.total_assets, tone: 'neutral' },
      { label: '文件在位', value: overview.present_assets, tone: 'ok' },
      { label: '文件缺失', value: overview.missing_assets, tone: overview.missing_assets > 0 ? 'err' : 'neutral' },
      { label: '版本别名', value: overview.total_aliases, tone: 'neutral' },
    ];
  }, [overview]);

  const totalPages = assetsResp ? Math.max(1, Math.ceil(assetsResp.total / PAGE_SIZE)) : 1;
  const curPage = Math.floor(offset / PAGE_SIZE) + 1;

  const latestRunParsed = useMemo(() => {
    const r = analysis?.latest_run;
    if (!r?.parsed_json) return null;
    try {
      return JSON.parse(r.parsed_json) as Record<string, any>;
    } catch {
      return null;
    }
  }, [analysis]);

  const groupedInsights = useMemo(() => {
    const groups: Record<string, InspirationInsight[]> = {};
    for (const ins of analysis?.insights || []) {
      const k = ins.insight_kind;
      (groups[k] ||= []).push(ins);
    }
    return groups;
  }, [analysis]);

  return (
    <div className="p-24">
      <div className="flex items-center justify-between mb-16">
        <div>
          <h2 className="m-0">💡 灵感中心</h2>
          <div className="text-muted text-sm mt-4">
            内容生产入口：收件箱扫描 → 素材管理 → 外部智能体分析 → 选题沉淀 → 进入视频生产
          </div>
        </div>
        <div className="flex gap-8">
          <button className="btn btn-sm" onClick={() => { loadOverview(); loadScanRuns(); loadAssets(true); }} disabled={loadingOverview}>
            🔄 刷新
          </button>
          <button className="btn btn-primary btn-sm" onClick={handleScan} disabled={scanning}>
            {scanning ? '扫描中...' : '📥 扫描收件箱'}
          </button>
        </div>
      </div>

      {!loadingOverview && overview && overview.initialized === false && (
        <div className="card border-red p-16 mb-16 text-sm">
          ⚠️ 灵感库尚未初始化。请先在终端执行初始化命令后重试（扫描收件箱会自动创建资产，但首次需先建库）。
        </div>
      )}

      {ovCards.length > 0 && (
        <div className="gap-12 mb-16" style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' }}>
          {ovCards.map((c) => (
            <div className="card p-16" key={c.label}>
              <div className="text-muted text-sm">{c.label}</div>
              <div className="text-2xl font-bold mt-4" style={{ color: c.tone === 'ok' ? 'var(--ok, #16a34a)' : c.tone === 'err' ? 'var(--red, #dc2626)' : undefined }}>
                {c.value}
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="flex gap-8 mb-16" style={{ borderBottom: '1px solid var(--border, #333)' }}>
        {([
          ['inbox', '📥 收件箱'],
          ['assets', '🗂️ 素材库'],
          ['analysis', '🧠 分析任务'],
          ['topics', '🎯 候选选题'],
        ] as [HubTab, string][]).map(([k, label]) => (
          <button
            key={k}
            className="btn btn-sm"
            style={{
              fontWeight: tab === k ? 600 : undefined,
              color: tab === k ? 'var(--accent, #3b82f6)' : undefined,
              borderBottom: tab === k ? '2px solid var(--accent, #3b82f6)' : '2px solid transparent',
              borderRadius: 0,
              background: 'transparent',
            }}
            onClick={() => setTab(k)}
          >
            {label}
          </button>
        ))}
      </div>

      {/* ── Tab 1: 收件箱扫描 ─────────────────────────────────────────────── */}
      {tab === 'inbox' && (
        <div>
          <div className="card p-16 mb-16">
            <div className="flex items-center justify-between mb-12">
              <div className="text-sm font-bold">收件箱扫描</div>
              <label className="flex items-center gap-6 text-sm" style={{ cursor: 'pointer' }}>
                <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} />
                仅演练（dry-run，不写库）
              </label>
            </div>
            <div className="text-xs text-muted mb-12">
              扫描收件箱目录，识别新增素材、重复素材、历史版本与扫描失败项。文件去重基于 SHA-256。
            </div>
            <div className="flex gap-8">
              <button className="btn btn-primary btn-sm" onClick={handleScan} disabled={scanning}>
                {scanning ? '扫描中...' : dryRun ? '🔍 演练扫描' : '🔍 正式扫描'}
              </button>
            </div>
          </div>

          {scanResult && (
            <div className="card p-16 mb-16">
              <div className="text-sm font-bold mb-12">扫描结果（{scanResult.scan.scan_run_id}）</div>
              <div className="gap-8 mb-12" style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' }}>
                {[
                  ['扫描文件', scanResult.scan.scanned_files],
                  ['新增素材', scanResult.scan.new_assets],
                  ['重复素材', scanResult.scan.duplicate_files],
                  ['历史版本', scanResult.scan.new_versions],
                  ['空内容跳过', scanResult.scan.skipped_empty],
                  ['其他跳过', scanResult.scan.skipped_files],
                  ['标记缺失', scanResult.scan.missing_marked],
                  ['失败项', scanResult.scan.error_count],
                ].map(([k, v]) => (
                  <div className="card p-12" key={String(k)}>
                    <div className="text-xs text-muted">{k}</div>
                    <div className="text-xl font-bold mt-4">{String(v)}</div>
                  </div>
                ))}
              </div>
              {scanResult.scan.errors.length > 0 && (
                <div className="card border-red p-12 mb-8 text-xs text-red">
                  {scanResult.scan.errors.map((e, i) => (
                    <div key={i}>• {e}</div>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="card p-16">
            <div className="text-sm font-bold mb-12">扫描历史（最近 20 次）</div>
            {scanRuns.length === 0 ? (
              <div className="text-muted p-8">暂无扫描记录</div>
            ) : (
              <div className="flex flex-col gap-8">
                {scanRuns.map((r: any) => (
                  <div key={r.scan_run_id} className="card p-12">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-bold" style={{ fontSize: 13 }}>{fmtTime(r.started_at)}</span>
                      <span className={badgeClass(String(r.status))}>{String(r.status)}</span>
                    </div>
                    <div className="text-xs text-muted mt-4">
                      触发: {String(r.trigger_source)} · 新增 {r.new_assets} · 重复 {r.duplicate_files} · 新版本 {r.new_versions} · 失败 {r.error_count}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── Tab 2: 素材库 ─────────────────────────────────────────────────── */}
      {tab === 'assets' && (
        <div>
          <div className="card p-16 mb-16">
            <div className="gap-8" style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 1fr 1fr 1fr' }}>
              <input className="input" placeholder="搜索标题 / 路径 / 摘要..." value={q} onChange={(e) => setQ(e.target.value)} />
              <select className="input" value={fIngest} onChange={(e) => setFIngest(e.target.value)}>
                <option value="">全部摄取状态</option>
                {Object.entries(INGEST_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
              <select className="input" value={fReview} onChange={(e) => setFReview(e.target.value)}>
                <option value="">全部审核状态</option>
                {Object.entries(REVIEW_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
              <select className="input" value={fType} onChange={(e) => setFType(e.target.value)}>
                <option value="">全部类型</option>
                {Object.entries(FILE_TYPE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
              <button className="btn btn-sm" onClick={() => { setOffset(0); loadAssets(true); }}>筛选</button>
            </div>
          </div>

          <div className="gap-16" style={{ display: 'grid', gridTemplateColumns: '1.1fr 1fr', alignItems: 'start' }}>
            <div className="card p-16">
              <div className="flex items-center justify-between mb-12">
                <h3 className="m-0">素材列表（{assetsResp?.total ?? '--'}）</h3>
                <div className="flex gap-6 text-xs">
                  <button className="btn btn-sm" disabled={offset <= 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>← 上一页</button>
                  <span className="self-center text-muted">{curPage}/{totalPages}</span>
                  <button className="btn btn-sm" disabled={offset + PAGE_SIZE >= (assetsResp?.total ?? 0)} onClick={() => setOffset(offset + PAGE_SIZE)}>下一页 →</button>
                </div>
              </div>
              {loadingAssets ? (
                <div className="text-muted p-16">加载中...</div>
              ) : !assetsResp?.items.length ? (
                <div className="text-muted p-16">暂无素材，请先扫描收件箱</div>
              ) : (
                <div className="flex flex-col gap-8">
                  {assetsResp.items.map((item) => {
                    const missing = item.is_file_present === 0;
                    return (
                      <div
                        key={item.asset_id}
                        onClick={() => setSelectedId(item.asset_id)}
                        className="card p-12"
                        style={{ cursor: 'pointer', borderColor: selectedId === item.asset_id ? 'var(--accent, #3b82f6)' : undefined }}
                      >
                        <div className="flex items-center justify-between">
                          <strong className="truncate" style={{ maxWidth: '70%' }}>{item.title || item.file_name}</strong>
                          <span className={badgeClass(item.ingest_status)}>{INGEST_LABEL[item.ingest_status] || item.ingest_status}</span>
                        </div>
                        <div className="text-xs text-muted mt-4 truncate">{item.rel_path}</div>
                        <div className="flex gap-6 mt-8" style={{ flexWrap: 'wrap' }}>
                          <span className="badge badge-neutral">{FILE_TYPE_LABEL[item.file_type] || item.file_type}</span>
                          <span className="badge badge-neutral">{CATEGORY_LABEL[item.primary_category] || item.primary_category}</span>
                          {item.version_num > 1 && <span className="badge badge-warn">v{item.version_num}</span>}
                          <span className={missing ? 'badge badge-err' : 'badge badge-ok'}>{missing ? '文件缺失' : '文件在位'}</span>
                          {item.quality_score != null && <span className="badge badge-neutral">评分 {Number(item.quality_score).toFixed(2)}</span>}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="card p-16">
              {!detail ? (
                <div className="text-muted p-16">请选择左侧素材查看详情</div>
              ) : (
                <div>
                  <div className="flex items-center justify-between">
                    <h3 className="m-0 truncate" style={{ maxWidth: '60%' }}>{detail.asset.title || detail.asset.file_name}</h3>
                    <button className="btn btn-sm" onClick={() => handleAnalyze(detail.asset)} disabled={analyzing || detail.asset.is_empty_content === 1}>
                      {analyzing ? '分析中...' : '⚙️ 离线分析'}
                    </button>
                  </div>
                  <div className="text-xs text-muted mt-6 break-all">
                    资产 ID: {detail.asset.asset_id}
                    <br />类型: {FILE_TYPE_LABEL[detail.asset.file_type] || detail.asset.file_type} · 分类: {CATEGORY_LABEL[detail.asset.primary_category] || detail.asset.primary_category}
                    <br />大小: {fmtSize(detail.asset.file_size_bytes)} · 版本: v{detail.asset.version_num}
                    <br />SHA-256: <span style={{ fontFamily: 'monospace' }}>{detail.asset.file_sha256?.slice(0, 16)}…</span>
                    <br />采集: {fmtTime(detail.asset.collected_at)} · 分析: {fmtTime(detail.asset.analyzed_at)}
                  </div>

                  {detail.asset.is_file_present === 0 ? (
                    <div className="card border-red p-12 mt-12 text-xs text-red">
                      ⚠️ 该素材的源文件已缺失，无法预览。以下仅展示数据库中的元数据与历史分析，不伪造预览内容。
                    </div>
                  ) : (
                    <div className="mt-12">
                      {detail.asset.file_type === 'image' ? (
                        <img
                          src={api.inspirationAssetRawUrl(detail.asset.asset_id)}
                          alt={detail.asset.title}
                          style={{ width: '100%', maxHeight: 320, objectFit: 'contain', borderRadius: 10, background: 'var(--bg-2, #111)' }}
                          onError={(e) => { (e.target as HTMLImageElement).style.display = 'none'; }}
                        />
                      ) : detail.asset.file_type === 'pdf' || detail.asset.file_type === 'docx' ? (
                        <a className="btn btn-sm w-full" href={api.inspirationAssetRawUrl(detail.asset.asset_id)} target="_blank" rel="noreferrer">
                          📄 在新窗口查看 {FILE_TYPE_LABEL[detail.asset.file_type] || '原始'} 文件
                        </a>
                      ) : (
                        <div className="card p-12 text-xs">
                          {detail.contents.length > 0 && detail.contents[0].extracted_text ? (
                            <div style={{ whiteSpace: 'pre-wrap', maxHeight: 260, overflow: 'auto', lineHeight: 1.6 }}>
                              {detail.contents[0].extracted_text.slice(0, 3000)}
                              {detail.contents[0].extracted_text.length > 3000 ? '\n…（已截断，完整内容见下方分析或原始文件）' : ''}
                            </div>
                          ) : (
                            <span className="text-muted">（该文件无已提取的文本内容）</span>
                          )}
                          <a className="btn btn-sm mt-8" href={api.inspirationAssetRawUrl(detail.asset.asset_id)} target="_blank" rel="noreferrer">
                            ↗ 在新窗口查看原始文件
                          </a>
                        </div>
                      )}
                    </div>
                  )}

                  {detail.aliases.length > 1 && (
                    <div className="mt-12">
                      <div className="text-xs font-bold mb-6">版本关系（{detail.aliases.length} 个别名 / {detail.superseded_by.length} 个后续版本）</div>
                      <div className="flex flex-col gap-4 text-xs">
                        {detail.aliases.map((a) => (
                          <div key={a.alias_id} className="flex items-center justify-between">
                            <span className="truncate" style={{ maxWidth: '70%' }}>{a.rel_path}</span>
                            <span className={a.is_present ? 'badge badge-ok' : 'badge badge-err'}>{a.is_present ? '在位' : '缺失'}{a.is_primary ? ' · 主' : ''}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {detail.asset.last_error && (
                    <div className="card border-red p-12 mt-12 text-xs text-red">最近错误：{detail.asset.last_error}</div>
                  )}

                  {/* 分析结论（选题沉淀） */}
                  <div className="mt-16">
                    <div className="flex items-center justify-between mb-8">
                      <div className="text-sm font-bold">分析结论与选题</div>
                      <button className="btn btn-sm btn-primary" onClick={() => handleCreateVideoTask(detail.asset)}>
                        🎬 用此灵感创建视频任务
                      </button>
                    </div>
                    {!analysis || !analysis.latest_run ? (
                      <div className="text-xs text-muted">尚未分析。可点击右上「离线分析」快速生成规则结果，或通过「分析任务」交给外部智能体。</div>
                    ) : (
                      <div>
                        <div className="flex gap-6 mb-8" style={{ flexWrap: 'wrap' }}>
                          <span className={badgeClass(String(analysis.latest_run.value_verdict || ''))}>
                            {analysis.latest_run.value_verdict
                              ? (VERDICT_LABEL[analysis.latest_run.value_verdict] || analysis.latest_run.value_verdict)
                              : '--'}
                          </span>
                          {analysis.latest_run.value_score != null && <span className="badge badge-neutral">评分 {Number(analysis.latest_run.value_score).toFixed(2)}</span>}
                          {analysis.latest_run.action_recommendation && (
                            <span className={badgeClass(analysis.latest_run.action_recommendation)}>
                              {ACTION_LABEL[analysis.latest_run.action_recommendation] || analysis.latest_run.action_recommendation}
                            </span>
                          )}
                          <span className="badge badge-neutral">{analysis.latest_run.provider}/{analysis.latest_run.model_name}{analysis.latest_run.is_mock ? ' (MOCK)' : ''}</span>
                        </div>
                        {latestRunParsed?.summary && <div className="text-sm mb-8">{latestRunParsed.summary}</div>}
                        {Object.keys(groupedInsights).length === 0 ? (
                          <div className="text-xs text-muted">暂无洞察结论</div>
                        ) : (
                          <div className="flex flex-col gap-8">
                            {Object.entries(groupedInsights).map(([kind, list]) => (
                              <div key={kind}>
                                <div className="text-xs font-bold mb-4">{INSIGHT_KIND_ICON[kind] || '•'} {INSIGHT_KIND_LABEL[kind] || kind}（{list.length}）</div>
                                {list.map((ins) => (
                                  <div key={ins.insight_id} className="card p-8 mb-4 text-xs">
                                    <div className="flex items-center justify-between">
                                      <strong>{ins.title}</strong>
                                      {ins.target_platform && <span className="text-muted">{ins.target_platform}</span>}
                                    </div>
                                    {ins.body && <div className="text-muted mt-4" style={{ whiteSpace: 'pre-wrap', lineHeight: 1.6 }}>{ins.body}</div>}
                                  </div>
                                ))}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ── Tab 3: 分析任务 ───────────────────────────────────────────────── */}
      {tab === 'analysis' && (
        <div className="gap-16" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', alignItems: 'start' }}>
          <div>
            <div className="card p-16 mb-16">
              <div className="text-sm font-bold mb-8">导出外部智能体任务包</div>
              <div className="text-xs text-muted mb-12">
                把「已提取但未分析」的素材打包成 Markdown 任务包，交给 Gemini / Claude / Antigravity 等外部智能体分析。不调用付费模型 API。
              </div>
              <button className="btn btn-primary btn-sm" onClick={handleExportPack} disabled={exporting}>
                {exporting ? '导出中...' : '📦 导出任务包'}
              </button>
              {pack && (
                <div className="mt-12">
                  <div className="flex gap-6 mb-8" style={{ flexWrap: 'wrap' }}>
                    <span className="badge badge-neutral">batch_id: {pack.batch_id}</span>
                    <span className="badge badge-ok">素材数: {pack.count}</span>
                  </div>
                  {pack.count === 0 ? (
                    <div className="text-xs text-muted">暂无待分析素材（素材需先被扫描并成功提取文本，且尚未分析）。</div>
                  ) : (
                    <div className="flex gap-8">
                      <button className="btn btn-sm" onClick={() => downloadText(pack.markdown, `${pack.batch_id}.md`)}>⬇ 下载 Markdown</button>
                      <button className="btn btn-sm" onClick={() => { navigator.clipboard?.writeText(pack.markdown); showToast('✅ 已复制到剪贴板'); }}>📋 复制内容</button>
                    </div>
                  )}
                  {pack.count > 0 && (
                    <div className="text-xs text-muted mt-8">
                      素材列表：{pack.rel_paths.slice(0, 5).join('、')}{pack.rel_paths.length > 5 ? ` 等 ${pack.rel_paths.length} 份` : ''}
                    </div>
                  )}
                </div>
              )}
            </div>

            <div className="card p-16">
              <div className="text-sm font-bold mb-8">导入外部智能体分析结果</div>
              <div className="text-xs text-muted mb-12">
                将外部智能体返回的 JSON 粘贴到下方，导入后自动做 Schema 校验、幂等去重，并保留人工修改保护（不覆盖人工确认数据）。
              </div>
              <textarea
                className="input w-full"
                rows={8}
                style={{ fontFamily: 'monospace', fontSize: 12 }}
                placeholder='支持三种格式：① 结果数组 [{"asset_id":"...","analysis":{...}}]；② {"results":[...]}；③ 单条 {"asset_id":"...","analysis":{...}}'
                value={importText}
                onChange={(e) => setImportText(e.target.value)}
              />
              <button className="btn btn-primary btn-sm mt-8" onClick={handleImport} disabled={importing}>
                {importing ? '导入中...' : '⬆ 导入分析结果'}
              </button>
              {importResult && (() => {
                const newTopicsCount = importResult.topics?.created ?? 0;
                const skippedTopicsCount = importResult.topics?.skipped_existing ?? 0;
                const noTopicReason =
                  importResult.topics?.needs_migration
                    ? '⚠️ 当前灵感库尚未执行 0004_topics.sql 迁移（缺少 inspiration_topics 表），无法自动沉淀候选选题，请先升级数据库。'
                    : importResult.import.imported_count === 0
                    ? '本次导入未新增分析记录（均为重复或校验失败），因此未生成新的候选选题。'
                    : skippedTopicsCount > 0
                    ? `本次导入的「增长选题」洞察均已存在对应候选选题（跳过已存在 ${skippedTopicsCount} 条），未重复生成。`
                    : '本次导入的分析结果中未包含新的「增长选题（growth_opportunity）」洞察，因此新增候选选题为 0。';
                return (
                  <div className="mt-12">
                    <div className="flex gap-6 mb-8" style={{ flexWrap: 'wrap' }}>
                      <span className="badge badge-neutral">batch_id: {importResult.import.batch_id}</span>
                      <span className="badge badge-ok">新增分析 {importResult.import.imported_count}</span>
                      <span className={newTopicsCount > 0 ? 'badge badge-ok' : 'badge badge-neutral'}>
                        新增候选选题 {newTopicsCount}
                      </span>
                      <span className="badge badge-warn">跳过重复 {importResult.import.skipped_duplicate_count}</span>
                      {importResult.import.failed_count > 0 && (
                        <span className="badge badge-err">失败 {importResult.import.failed_count}</span>
                      )}
                    </div>

                    {newTopicsCount > 0 ? (
                      <div className="insp-import-jump-box">
                        <div className="text-xs">
                          已自动从本次分析沉淀 <strong>{newTopicsCount}</strong> 条新候选选题，可直接前往审核或转为生产任务。
                        </div>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm nowrap"
                          onClick={handleJumpToNewTopics}
                        >
                          🎯 查看新增候选选题（{newTopicsCount} 条）→
                        </button>
                      </div>
                    ) : (
                      <div className="text-xs text-muted mt-6" style={{ lineHeight: 1.6 }}>
                        ℹ️ {noTopicReason}
                      </div>
                    )}

                    {importResult.import.failed.length > 0 && (
                      <div className="card border-red p-8 mt-8 text-xs text-red">
                        {importResult.import.failed.map((f: any, i) => (
                          <div key={i}>• {f.asset_id || f.index}: {f.error}</div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })()}
            </div>
          </div>

          <div className="card p-16">
            <div className="text-sm font-bold mb-8">选题沉淀（已分析素材结论）</div>
            <div className="text-xs text-muted mb-12">
              导入包含「增长选题（growth_opportunity）」的外部智能体分析结果后，系统会自动沉淀至「候选选题」供人工审核并转入生产。
            </div>
            {!overview ? (
              <div className="text-muted text-xs">加载中...</div>
            ) : (overview.by_ingest_status?.['analyzed'] || 0) === 0 ? (
              <div className="text-muted text-xs">暂无已分析素材。先导出任务包 → 外部智能体分析 → 导入结果。</div>
            ) : (
              <div className="flex flex-col gap-8">
                <div className="text-xs text-muted">
                  已有 <strong>{overview.by_ingest_status?.['analyzed']}</strong> 份素材完成分析。可在「候选选题」统一审核沉淀的选题，或在「素材库」查看单份素材详情。
                </div>
                <div>
                  <button type="button" className="btn btn-sm" onClick={() => setTab('topics')}>
                    🎯 前往候选选题 →
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── Tab 4: 候选选题（灵感 → 选题 → 视频生产闭环）────────────────────── */}
      {tab === 'topics' && (
        <div>
          {topicsResp?.needs_migration && (
            <div className="card border-red p-16 mb-16 text-sm text-red">
              ⚠️ 灵感库尚未执行 <code>0004_topics.sql</code> 数据库迁移（缺少 <code>inspiration_topics</code> 表），候选选题功能暂不可用，请先升级灵感库。
            </div>
          )}
          <div className="card p-16 mb-16">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-sm font-bold">候选选题管理</div>
                <div className="text-xs text-muted mt-4">
                  从「增长选题」洞察自动沉淀候选选题，经人工审核（编辑 / 通过 / 驳回）后转入视频生产。同一条洞察不会重复生成选题，人工修改不会被 AI 导入覆盖。
                </div>
              </div>
              <div className="flex gap-8">
                <button className="btn btn-primary btn-sm" onClick={handleGenerateTopics} disabled={generating}>
                  {generating ? '生成中...' : '✨ 生成候选选题'}
                </button>
              </div>
            </div>
          </div>

          <div className="gap-16" style={{ display: 'grid', gridTemplateColumns: '1.1fr 1fr', alignItems: 'start' }}>
            <div className="card p-16">
              <div className="flex items-center justify-between mb-12">
                <h3 className="m-0">选题列表（{topicsResp?.total ?? '--'}）</h3>
                <select className="input" style={{ width: 'auto' }} value={fTopicStatus} onChange={(e) => { setFTopicStatus(e.target.value); setSelectedTopicId(null); }}>
                  <option value="">全部状态</option>
                  <option value="pending_review">待审核</option>
                  <option value="adopted">已采纳</option>
                  <option value="rejected">已驳回</option>
                </select>
              </div>
              {newlyCreatedTopicIds.length > 0 && (
                <div className="insp-new-topics-banner mb-12">
                  <span className="text-xs">
                    ✨ 本次导入新增 <strong>{newlyCreatedTopicIds.length}</strong> 条候选选题（已高亮标记）
                  </span>
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={() => setNewlyCreatedTopicIds([])}
                  >
                    清除高亮
                  </button>
                </div>
              )}
              {loadingTopics ? (
                <div className="text-muted p-16">加载中...</div>
              ) : !topicsResp?.items.length ? (
                <div className="text-muted p-16">
                  暂无候选选题。请先在「分析任务」导入含「增长选题」的分析结果，或点击右上角「生成候选选题」。
                </div>
              ) : (
                <div className="flex flex-col gap-8">
                  {topicsResp.items.map((t) => {
                    const isNew = newlyCreatedTopicIds.includes(t.topic_id);
                    return (
                    <div
                      key={t.topic_id}
                      onClick={() => setSelectedTopicId(t.topic_id)}
                      className={`card p-12 ${isNew ? 'insp-topic-new' : ''}`}
                      style={{ cursor: 'pointer', borderColor: selectedTopicId === t.topic_id ? 'var(--accent, #3b82f6)' : undefined }}
                    >
                      <div className="flex items-center justify-between gap-6">
                        <div className="flex items-center gap-6 min-w-0" style={{ maxWidth: '72%' }}>
                          {isNew && <span className="badge badge-ok">NEW</span>}
                          <strong className="truncate">{t.title}</strong>
                        </div>
                        <span className={badgeClass(t.review_status)}>{TOPIC_REVIEW_LABEL[t.review_status] || t.review_status}</span>
                      </div>
                      <div className="flex gap-6 mt-8" style={{ flexWrap: 'wrap' }}>
                        {t.target_platform && <span className="badge badge-neutral">{TOPIC_PLATFORM_LABEL[t.target_platform] || t.target_platform}</span>}
                        {t.expected_value && <span className="badge badge-neutral">预期价值：{t.expected_value}</span>}
                        {t.agent_model && <span className="badge badge-neutral">{t.agent_provider}/{t.agent_model}</span>}
                      </div>
                      {t.asset_file_name && <div className="text-xs text-muted mt-4 truncate">来源素材：{t.asset_file_name}</div>}
                    </div>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="card p-16">
              {!topicDetail ? (
                <div className="text-muted p-16">请选择左侧选题查看详情</div>
              ) : (
                <div>
                  <div className="flex items-center justify-between">
                    <h3 className="m-0 truncate" style={{ maxWidth: '55%' }}>{topicDetail.topic.title}</h3>
                    <span className={badgeClass(topicDetail.topic.review_status)}>
                      {TOPIC_REVIEW_LABEL[topicDetail.topic.review_status] || topicDetail.topic.review_status}
                    </span>
                  </div>

                  {/* 来源追溯链 */}
                  <div className="card p-12 mt-12 text-xs" style={{ background: 'var(--bg-2, #111)' }}>
                    <div className="text-muted">追溯链：素材 → 洞察 → 选题 → 视频任务</div>
                    <div className="mt-6" style={{ lineHeight: 1.8 }}>
                      🗂️ 素材 <code>{topicDetail.asset?.asset_id ?? '--'}</code>
                      {topicDetail.asset ? `（${topicDetail.asset.file_name}）` : ''}
                      <br />💡 洞察 <code>{topicDetail.topic.insight_id}</code>
                      {topicDetail.insight ? `（${topicDetail.insight.insight_kind}）` : ''}
                      <br />🎯 选题 <code>{topicDetail.topic.topic_id}</code>
                      {topicDetail.topic.agent_model ? ` · ${topicDetail.topic.agent_provider || 'agent'}/${topicDetail.topic.agent_model}` : ''}
                    </div>
                  </div>

                  {/* 编辑模式 */}
                  {editing ? (
                    <div className="mt-12">
                      <div className="text-xs font-bold mb-8">编辑选题（人工定稿，不会被 AI 导入覆盖）</div>
                      <label className="text-xs text-muted">标题</label>
                      <input className="input w-full mt-4" value={editForm.title} onChange={(e) => setEditForm((f) => ({ ...f, title: e.target.value }))} />
                      <label className="text-xs text-muted mt-8">摘要</label>
                      <textarea className="input w-full mt-4" rows={3} value={editForm.summary} onChange={(e) => setEditForm((f) => ({ ...f, summary: e.target.value }))} />
                      <label className="text-xs text-muted mt-8">传播角度</label>
                      <input className="input w-full mt-4" value={editForm.angle} onChange={(e) => setEditForm((f) => ({ ...f, angle: e.target.value }))} />
                      <label className="text-xs text-muted mt-8">目标平台</label>
                      <select className="input w-full mt-4" value={editForm.target_platform} onChange={(e) => setEditForm((f) => ({ ...f, target_platform: e.target.value }))}>
                        <option value="">未指定</option>
                        {Object.entries(TOPIC_PLATFORM_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                      </select>
                      <div className="flex gap-8 mt-12">
                        <button className="btn btn-primary btn-sm" onClick={handleSaveEdit} disabled={topicBusy}>💾 保存</button>
                        <button className="btn btn-sm btn-ghost" onClick={() => setEditing(false)}>取消</button>
                      </div>
                    </div>
                  ) : (
                    <div className="mt-12">
                      <div className="text-xs text-muted" style={{ lineHeight: 1.8 }}>
                        <div><strong>摘要：</strong>{topicDetail.topic.summary || '--'}</div>
                        <div><strong>传播角度：</strong>{topicDetail.topic.angle || '--'}</div>
                        <div><strong>目标平台：</strong>{topicDetail.topic.target_platform ? (TOPIC_PLATFORM_LABEL[topicDetail.topic.target_platform] || topicDetail.topic.target_platform) : '--'}</div>
                        <div><strong>预期价值：</strong>{topicDetail.topic.expected_value || '--'}</div>
                        <div><strong>推荐理由：</strong>{topicDetail.topic.rationale || '--'}</div>
                        {topicDetail.topic.reviewed_by && (
                          <div><strong>审核：</strong>{topicDetail.topic.reviewed_by} · {fmtTime(topicDetail.topic.reviewed_at)}</div>
                        )}
                      </div>
                    </div>
                  )}

                  {/* 操作区 */}
                  <div className="flex gap-8 mt-16" style={{ flexWrap: 'wrap' }}>
                    {!editing && (
                      <button className="btn btn-sm" onClick={() => handleStartEdit(topicDetail.topic)} disabled={topicBusy}>✏️ 编辑</button>
                    )}
                    {topicDetail.topic.review_status !== 'adopted' && (
                      <button className="btn btn-sm btn-primary" onClick={() => handleReviewTopic(topicDetail.topic.topic_id, 'adopted')} disabled={topicBusy}>✅ 通过</button>
                    )}
                    {topicDetail.topic.review_status !== 'rejected' && (
                      <button className="btn btn-sm" style={{ color: 'var(--red, #dc2626)' }} onClick={() => handleReviewTopic(topicDetail.topic.topic_id, 'rejected')} disabled={topicBusy}>⛔ 驳回</button>
                    )}
                    <button
                      className="btn btn-sm btn-primary"
                      onClick={() => handlePromoteTopic(topicDetail.topic)}
                      disabled={topicBusy || topicDetail.topic.review_status !== 'adopted'}
                    >
                      🎬 创建视频任务
                    </button>
                  </div>
                  {topicDetail.topic.review_status !== 'adopted' && (
                    <div className="text-xs text-muted mt-8">仅「已采纳」状态的选题可创建视频生产任务。</div>
                  )}

                  {/* 关联视频任务 */}
                  {topicDetail.video_tasks.length > 0 && (
                    <div className="mt-16">
                      <div className="text-sm font-bold mb-8">关联视频生产任务（{topicDetail.video_tasks.length}）</div>
                      <div className="flex flex-col gap-8">
                        {topicDetail.video_tasks.map((vt) => (
                          <div key={vt.task_id} className="card p-8 text-xs">
                            <div className="flex items-center justify-between">
                              <strong>{vt.title}</strong>
                              <span className={badgeClass(vt.production_status)}>生产: {vt.production_status}</span>
                            </div>
                            <div className="text-muted mt-4">
                              {vt.slug} · {vt.engine_type} · QC {vt.technical_qc_status} · 质量 {vt.content_quality_status} · 发布 {vt.publishing_status}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
