import React, { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { showToast } from '../store';
import type {
  InspirationTopicDetail,
  VideoContentQualityStatus,
  VideoProductionTaskItem,
  VideoPublishingStatus,
  VideoTaskDetailResponse,
  VideoTasksListResponse,
} from '../types';

const PROD_LABEL: Record<string, string> = {
  queued: '排队中',
  running: '生产中',
  completed: '已完成',
  failed: '失败',
  cancelled: '已取消',
};

const QC_LABEL: Record<string, string> = {
  pending: '待检',
  passed: '通过',
  warning: '有告警',
  failed: '未通过',
};

const QUALITY_LABEL: Record<string, string> = {
  unreviewed: '待评估',
  needs_optimization: '待优化',
  acceptable: '可发布',
  flagship: '精品',
};

const PUB_LABEL: Record<string, string> = {
  unpublished: '未发布',
  scheduled: '已排期',
  published: '已发布',
  archived: '已归档',
};

function badgeClass(status: string): string {
  if (['completed', 'passed', 'acceptable', 'flagship', 'published'].includes(status)) return 'badge badge-ok';
  if (['failed', 'cancelled'].includes(status)) return 'badge badge-err';
  if (['warning', 'needs_optimization', 'running', 'scheduled'].includes(status)) return 'badge badge-warn';
  return 'badge badge-neutral';
}

export const VideoTasksView: React.FC = () => {
  const [list, setList] = useState<VideoTasksListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<VideoTaskDetailResponse | null>(null);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [qualityStatus, setQualityStatus] = useState<VideoContentQualityStatus>('unreviewed');
  const [qualityNotes, setQualityNotes] = useState('');
  const [pubStatus, setPubStatus] = useState<VideoPublishingStatus>('unpublished');
  const [busy, setBusy] = useState(false);

  // 反向追溯：选题 + 原始灵感（S1.4.5）
  const [topicDetail, setTopicDetail] = useState<InspirationTopicDetail | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [newSlug, setNewSlug] = useState('');
  const [newTitle, setNewTitle] = useState('');
  const [newEngine, setNewEngine] = useState('cinematic_v3');
  const [newPlatform, setNewPlatform] = useState('wechat_channels');
  const [newSourceType, setNewSourceType] = useState('article');
  const [newSourceRef, setNewSourceRef] = useState('');

  const loadList = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getVideoTasks();
      setList(res);
      if (!selectedId && res.items.length > 0) {
        setSelectedId(res.items[0].task_id);
      }
    } catch (e: any) {
      showToast(`❌ ${e.message || '加载失败'}`);
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  const loadDetail = useCallback(async (taskId: string) => {
    try {
      const res = await api.getVideoTaskDetail(taskId);
      setDetail(res);
      setQualityStatus(res.task.content_quality_status);
      setQualityNotes(res.task.content_quality_notes || '');
      setPubStatus(res.task.publishing_status);
      setSelectedRunId(res.runs[0]?.run_id || null);
      // 反向追溯选题与原始灵感
      if (res.task.topic_id) {
        api.getInspirationTopic(res.task.topic_id)
          .then(setTopicDetail)
          .catch(() => setTopicDetail(null));
      } else {
        setTopicDetail(null);
      }
    } catch (e: any) {
      showToast(`❌ ${e.message || '加载任务详情失败'}`);
    }
  }, []);

  useEffect(() => {
    loadList();
  }, [loadList]);

  useEffect(() => {
    if (selectedId) loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await api.createVideoTask({
        slug: newSlug.trim(),
        title: newTitle.trim(),
        engine_type: newEngine,
        target_platform: newPlatform,
        source_type: newSourceType,
        source_ref_id: newSourceRef.trim() || undefined,
      });
      showToast(`✅ 已创建任务 ${res.task.slug}`);
      setShowCreate(false);
      setNewSlug('');
      setNewTitle('');
      setNewSourceRef('');
      await loadList();
      setSelectedId(res.task.task_id);
    } catch (err: any) {
      showToast(`❌ ${err.message || '创建失败'}`);
    } finally {
      setBusy(false);
    }
  };

  const handleRun = async (task: VideoProductionTaskItem) => {
    setBusy(true);
    try {
      await api.runVideoTask(task.task_id, false);
      showToast(`▶️ 已触发重新生产：${task.slug}（后台执行中）`);
      window.setTimeout(() => {
        loadList();
        loadDetail(task.task_id);
      }, 2000);
    } catch (err: any) {
      showToast(`❌ ${err.message || '启动失败'}`);
    } finally {
      setBusy(false);
    }
  };

  const handleQc = async (task: VideoProductionTaskItem) => {
    setBusy(true);
    try {
      const res = await api.qcVideoTask(task.task_id);
      showToast(`🔍 已归档并完成技术质检：${res.delivery_dir}`);
      await loadList();
      await loadDetail(task.task_id);
    } catch (err: any) {
      showToast(`❌ ${err.message || '质检失败'}`);
    } finally {
      setBusy(false);
    }
  };

  const handleSaveQuality = async () => {
    if (!detail) return;
    setBusy(true);
    try {
      await api.updateVideoTaskQuality(detail.task.task_id, {
        status: qualityStatus,
        notes: qualityNotes,
      });
      await api.updateVideoTaskPublishing(detail.task.task_id, { status: pubStatus });
      showToast('💾 已保存内容质量与发布状态（不影响生产状态）');
      await loadList();
      await loadDetail(detail.task.task_id);
    } catch (err: any) {
      showToast(`❌ ${err.message || '保存失败'}`);
    } finally {
      setBusy(false);
    }
  };

  const activeRun = detail?.runs.find((r) => r.run_id === selectedRunId) || detail?.runs[0] || null;
  const primaryVideoFile = activeRun?.manifest?.files.find((f) => f.kind === 'primary_video')?.name || null;
  const coverFile = activeRun?.manifest?.files.find((f) => f.name === 'cover_shipinhao_3x4.png' || f.name === 'cover.png')?.name || null;

  return (
    <div className="p-24">
      <div className="flex items-center justify-between mb-16">
        <div>
          <h2 className="m-0">🎬 视频生产任务（S1.4.1 MVP）</h2>
          <div className="text-muted text-sm mt-4">
            四态分离：生产状态 · 技术质检 · 内容质量 · 发布状态（失败重试不覆盖历史交付包）
          </div>
        </div>
        <div className="flex gap-8">
          <button className="btn btn-sm" onClick={loadList} disabled={loading}>🔄 刷新</button>
          <button className="btn btn-primary btn-sm" onClick={() => setShowCreate((v) => !v)}>+ 新建视频任务</button>
        </div>
      </div>

      {list && (
        <div className="grid gap-12 mb-16" style={{ gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' }}>
          <div className="card p-16"><div className="text-muted text-sm">累计任务</div><div className="text-2xl font-bold mt-4">{list.summary.total}</div></div>
          <div className="card p-16"><div className="text-muted text-sm">生产完成</div><div className="text-2xl font-bold mt-4">{list.summary.completed}</div></div>
          <div className="card p-16"><div className="text-muted text-sm">技术 QC 通过</div><div className="text-2xl font-bold mt-4">{list.summary.qc_passed}</div></div>
          <div className="card p-16"><div className="text-muted text-sm">内容质量待优化</div><div className="text-2xl font-bold mt-4">{list.summary.needs_optimization}</div></div>
        </div>
      )}

      {showCreate && (
        <form className="card p-16 mb-16" onSubmit={handleCreate}>
          <div className="grid gap-12" style={{ gridTemplateColumns: 'repeat(3, minmax(0, 1fr))' }}>
            <input className="input" placeholder="slug（如 my-video-topic）" value={newSlug} onChange={(e) => setNewSlug(e.target.value)} required />
            <input className="input" placeholder="视频标题" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} required />
            <select className="input" value={newEngine} onChange={(e) => setNewEngine(e.target.value)}>
              <option value="cinematic_v3">cinematic_v3（3:4 视觉散文）</option>
              <option value="remotion">remotion（标准分镜）</option>
              <option value="docu">docu（横屏纪录片）</option>
            </select>
            <select className="input" value={newPlatform} onChange={(e) => setNewPlatform(e.target.value)}>
              <option value="wechat_channels">微信视频号</option>
              <option value="douyin">抖音</option>
              <option value="all">多平台</option>
            </select>
            <select className="input" value={newSourceType} onChange={(e) => setNewSourceType(e.target.value)}>
              <option value="inspiration_asset">灵感资产</option>
              <option value="article">公众号文章</option>
              <option value="episode">已有剧集</option>
              <option value="manual">手动创建</option>
            </select>
            <input className="input" placeholder="来源 ID / 文章 slug（选填）" value={newSourceRef} onChange={(e) => setNewSourceRef(e.target.value)} />
          </div>
          <div className="flex gap-8 mt-12">
            <button className="btn btn-primary btn-sm" type="submit" disabled={busy}>创建任务</button>
            <button className="btn btn-sm btn-ghost" type="button" onClick={() => setShowCreate(false)}>取消</button>
          </div>
        </form>
      )}

      <div className="grid gap-16" style={{ gridTemplateColumns: '1.15fr 1fr', alignItems: 'start' }}>
        <div className="card p-16">
          <h3 className="mt-0 mb-12">任务列表</h3>
          {loading ? (
            <div className="text-muted p-16">加载中...</div>
          ) : !list?.items.length ? (
            <div className="text-muted p-16">暂无视频生产任务</div>
          ) : (
            <div className="flex flex-col gap-8">
              {list.items.map((item) => (
                <div
                  key={item.task_id}
                  onClick={() => setSelectedId(item.task_id)}
                  className="card p-12"
                  style={{
                    cursor: 'pointer',
                    borderColor: selectedId === item.task_id ? 'var(--accent, #3b82f6)' : undefined,
                  }}
                >
                  <div className="flex items-center justify-between">
                    <strong>{item.title}</strong>
                    <span className="text-xs text-muted">#{item.run_count} 次执行</span>
                  </div>
                  <div className="text-xs text-muted mt-4">
                    {item.slug} · {item.engine_type} · 来源 {item.source_type}{item.source_ref_id ? `:${item.source_ref_id}` : ''}
                  </div>
                  <div className="flex gap-6 mt-8" style={{ flexWrap: 'wrap' }}>
                    <span className={badgeClass(item.production_status)}>生产: {PROD_LABEL[item.production_status] || item.production_status}</span>
                    <span className={badgeClass(item.technical_qc_status)}>QC: {QC_LABEL[item.technical_qc_status] || item.technical_qc_status}</span>
                    <span className={badgeClass(item.content_quality_status)}>质量: {QUALITY_LABEL[item.content_quality_status] || item.content_quality_status}</span>
                    <span className={badgeClass(item.publishing_status)}>发布: {PUB_LABEL[item.publishing_status] || item.publishing_status}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card p-16">
          {!detail ? (
            <div className="text-muted p-16">请选择左侧任务查看详情与交付包</div>
          ) : (
            <div>
              <div className="flex items-center justify-between">
                <h3 className="m-0">{detail.task.title}</h3>
                <div className="flex gap-6">
                  <button className="btn btn-sm" onClick={() => handleQc(detail.task)} disabled={busy}>🔍 归档并QC</button>
                  <button className="btn btn-primary btn-sm" onClick={() => handleRun(detail.task)} disabled={busy}>▶ 重新生产</button>
                </div>
              </div>
              <div className="text-xs text-muted mt-6">
                任务 ID: {detail.task.task_id} · 脚本: {detail.task.script_rel_path || '--'}
                {detail.task.source_article_slug ? ` · 源文章: ${detail.task.source_article_slug}` : ''}
              </div>
              {detail.task.topic_id && (
                <div className="card p-12 mt-8 text-xs" style={{ background: 'var(--bg-2, #111)', lineHeight: 1.8 }}>
                  <div className="font-bold mb-4">🔗 来源选题与原始灵感</div>
                  {topicDetail ? (
                    <>
                      <div>🎯 选题 <strong>{topicDetail.topic.title}</strong>（{topicDetail.topic.review_status}）</div>
                      <div>🗂️ 原始灵感：{topicDetail.asset?.file_name || topicDetail.topic.asset_id}</div>
                      {topicDetail.topic.angle && <div>💡 传播角度：{topicDetail.topic.angle}</div>}
                      {topicDetail.topic.expected_value && <div>📈 预期价值：{topicDetail.topic.expected_value}</div>}
                    </>
                  ) : (
                    <div className="text-muted">选题 ID：{detail.task.topic_id}（详情加载中或不可用）</div>
                  )}
                </div>
              )}
              {detail.task.last_error && (
                <div className="card p-12 mt-8 border-red text-xs text-red">最近错误：{detail.task.last_error}</div>
              )}

              <div className="mt-16">
                <div className="text-sm font-bold mb-6">内容质量与发布状态（人工独立记录）</div>
                <div className="flex gap-8 mb-8">
                  <select className="input" value={qualityStatus} onChange={(e) => setQualityStatus(e.target.value as VideoContentQualityStatus)}>
                    <option value="unreviewed">质量: 待评估</option>
                    <option value="needs_optimization">质量: 待优化</option>
                    <option value="acceptable">质量: 可发布</option>
                    <option value="flagship">质量: 精品</option>
                  </select>
                  <select className="input" value={pubStatus} onChange={(e) => setPubStatus(e.target.value as VideoPublishingStatus)}>
                    <option value="unpublished">发布: 未发布</option>
                    <option value="scheduled">发布: 已排期</option>
                    <option value="published">发布: 已发布</option>
                    <option value="archived">发布: 已归档</option>
                  </select>
                </div>
                <textarea
                  className="input w-full"
                  rows={2}
                  placeholder="记录观感问题与优化建议（例如：前3秒钩子待加强）..."
                  value={qualityNotes}
                  onChange={(e) => setQualityNotes(e.target.value)}
                />
                <button className="btn btn-sm mt-8" onClick={handleSaveQuality} disabled={busy}>💾 保存评估状态</button>
              </div>

              {detail.runs.length > 0 && (
                <div className="mt-16">
                  <div className="flex items-center justify-between mb-6">
                    <div className="text-sm font-bold">交付版本历史</div>
                    <select className="input" style={{ width: 'auto' }} value={activeRun?.run_id || ''} onChange={(e) => setSelectedRunId(e.target.value)}>
                      {detail.runs.map((r) => (
                        <option key={r.run_id} value={r.run_id}>
                          run_{String(r.attempt_num).padStart(4, '0')} · {PROD_LABEL[r.production_status]} · QC:{QC_LABEL[r.technical_qc_status]}
                        </option>
                      ))}
                    </select>
                  </div>
                  {activeRun && (
                    <div>
                      <div className="text-xs text-muted mb-8">目录：{activeRun.delivery_dir}</div>
                      {primaryVideoFile && (
                        <video
                          controls
                          style={{ width: '100%', maxHeight: 340, borderRadius: 10, background: '#000' }}
                          src={`/api/video-tasks/${detail.task.task_id}/runs/${activeRun.run_id}/artifact/${encodeURIComponent(primaryVideoFile)}`}
                          poster={coverFile ? `/api/video-tasks/${detail.task.task_id}/runs/${activeRun.run_id}/artifact/${encodeURIComponent(coverFile)}` : undefined}
                        />
                      )}
                      {activeRun.qc_report && (
                        <div className="mt-12">
                          <div className="text-sm font-bold mb-6">技术质检明细（{QC_LABEL[activeRun.qc_report.status]}）</div>
                          <div className="flex flex-col gap-4">
                            {activeRun.qc_report.checks.map((ck) => (
                              <div key={ck.name} className="flex items-center justify-between text-xs">
                                <span>{ck.name}</span>
                                <span className={badgeClass(ck.status)}>{ck.detail}</span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                      {activeRun.manifest && (
                        <div className="mt-12">
                          <div className="text-sm font-bold mb-6">交付包文件（{activeRun.manifest.files.length} 个）</div>
                          <div className="flex flex-col gap-4 text-xs">
                            {activeRun.manifest.files.map((f) => (
                              <a
                                key={f.name}
                                target="_blank"
                                rel="noreferrer"
                                href={`/api/video-tasks/${detail.task.task_id}/runs/${activeRun.run_id}/artifact/${encodeURIComponent(f.name)}`}
                              >
                                {f.name} ({(f.size_bytes / 1024).toFixed(1)} KB)
                              </a>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
