import React, { useMemo, useState } from 'react';
import { api } from '../api';
import type { DashboardPlatformCard } from '../types';

interface Props {
  platforms: DashboardPlatformCard[];
  initialTab?: 'ingest' | 'add_platform' | 'api_guide';
  defaultPlatform?: string;
  onClose: () => void;
  onSuccess: (msg: string) => void;
}

function parseNum(raw: string | undefined): number | undefined {
  if (!raw) return undefined;
  const s = raw.trim().replace(/[,%％\s]/g, '');
  if (!s || s === '-' || s === '--') return undefined;
  if (s.endsWith('万') || s.toLowerCase().endsWith('w')) {
    const n = Number(s.slice(0, -1));
    return Number.isNaN(n) ? undefined : Math.round(n * 10000);
  }
  const n = Number(s);
  return Number.isNaN(n) ? undefined : n;
}

const PRESET_PLATFORMS = [
  { id: 'xiaohongshu', name: '小红书', shortName: '小红书', kind: 'mixed', color: '#ef5a6f' },
  { id: 'bilibili', name: 'B站 (哔哩哔哩)', shortName: 'B站', kind: 'video', color: '#fb7185' },
  { id: 'youtube', name: 'YouTube', shortName: 'YouTube', kind: 'video', color: '#dc2626' },
  { id: 'toutiao', name: '今日头条', shortName: '头条', kind: 'article', color: '#f97316' },
  { id: 'kuaishou', name: '快手', shortName: '快手', kind: 'video', color: '#fb923c' },
];

export const DashboardIngestModal: React.FC<Props> = ({
  platforms,
  initialTab = 'ingest',
  defaultPlatform,
  onClose,
  onSuccess,
}) => {
  const [tab, setTab] = useState<'ingest' | 'add_platform' | 'api_guide'>(initialTab);
  const [platformId, setPlatformId] = useState(
    defaultPlatform && defaultPlatform !== 'all' ? defaultPlatform : platforms[0]?.id || 'wechat_channels'
  );
  const [rawText, setRawText] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState('');

  const [newId, setNewId] = useState('');
  const [newName, setNewName] = useState('');
  const [newKind, setNewKind] = useState<'video' | 'article' | 'mixed'>('video');
  const [newColor, setNewColor] = useState('#a59bf0');

  const parsedItems = useMemo(() => {
    const trimmed = rawText.trim();
    if (!trimmed) return [];
    if (trimmed.startsWith('[') || trimmed.startsWith('{')) {
      try {
        const parsed = JSON.parse(trimmed);
        return Array.isArray(parsed) ? parsed : [parsed];
      } catch {
        return [];
      }
    }
    const lines = trimmed.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);

    // 1. 智能识别微信视频号助手（channels.weixin.qq.com）整页复制文本（含「2026年12月13日 10:00」日期行）
    const cnDateRe = /^(\d{4})年(\d{1,2})月(\d{1,2})日(?:\s+(\d{1,2}:\d{2}))?/;
    const hasCnDates = lines.some((l) => cnDateRe.test(l));
    if (hasCnDates) {
      const wxOut: Array<Record<string, unknown>> = [];
      for (let i = 0; i < lines.length; i++) {
        const dm = lines[i].match(cnDateRe);
        if (!dm) continue;
        // 标题通常在日期行的上一行
        let title = '';
        for (let back = i - 1; back >= Math.max(0, i - 3); back--) {
          const cand = lines[back];
          if (!cand || cand === '已声明原创' || cand === '最近视频' || cand === '发表视频' || /^[0-9万千wWkK.,\s]+$/.test(cand)) {
            continue;
          }
          title = cand.slice(0, 60);
          break;
        }
        if (!title) continue;
        const pubDate = `${dm[1]}-${dm[2].padStart(2, '0')}-${dm[3].padStart(2, '0')}`;
        const pubAt = dm[4] ? `${pubDate} ${dm[4]}` : pubDate;
        // 向下收集紧随的 2~5 个指标数字（视频号顺序：播放、喜欢♡、评论、转发、点赞👍）
        const nums: number[] = [];
        for (let fwd = i + 1; fwd < Math.min(lines.length, i + 10); fwd++) {
          const l = lines[fwd];
          if (cnDateRe.test(l)) break;
          if (l === '已声明原创') continue;
          const parts = l.split(/\s+/).filter(Boolean);
          const allNum = parts.length > 0 && parts.every((p) => parseNum(p) !== undefined);
          if (allNum) {
            for (const p of parts) {
              const n = parseNum(p);
              if (n !== undefined) nums.push(n);
            }
            if (nums.length >= 5) break;
          } else if (nums.length > 0) {
            break;
          }
        }
        if (nums.length >= 1) {
          wxOut.push({
            title,
            publishedDate: pubDate,
            publishedAt: pubAt,
            views: nums[0],
            collects: nums[1],
            comments: nums[2],
            shares: nums[3],
            likes: nums[4],
          });
        }
      }
      if (wxOut.length > 0) return wxOut;
    }

    // 2. 标准表格（Tab / 逗号分隔）
    const out: Array<Record<string, unknown>> = [];
    for (const line of lines) {
      const cols = line.includes('\t')
        ? line.split('\t').map((c) => c.trim())
        : line.split(/[,，]/).map((c) => c.trim());
      if (cols.length < 2) continue;
      const head = cols[0].toLowerCase();
      if (head === '标题' || head === 'title' || head === '作品') continue;
      out.push({
        title: cols[0],
        views: parseNum(cols[1]),
        followersGain: parseNum(cols[2]),
        likes: parseNum(cols[3]),
        collects: parseNum(cols[4]),
        comments: parseNum(cols[5]),
        shares: parseNum(cols[6]),
        completionRate: parseNum(cols[7]),
        publishedDate: cols[8] || undefined,
        category: cols[9] || undefined,
      });
    }
    return out;
  }, [rawText]);

  const handleIngest = async () => {
    if (parsedItems.length === 0) {
      setErr('未解析到有效数据行，请检查粘贴格式或 JSON 语法');
      return;
    }
    setSubmitting(true);
    setErr('');
    try {
      const res = await api.ingestDashboard(platformId, parsedItems);
      onSuccess(`✅ 已导入 ${res.ingestedCount} 条数据至 ${platformId}（快照 ${res.snapshotDate}）`);
      onClose();
    } catch (e: any) {
      setErr(e?.message || '导入失败');
    } finally {
      setSubmitting(false);
    }
  };

  const handleAddPlatform = async () => {
    if (!newId.trim() || !newName.trim()) {
      setErr('请填写平台 ID 和显示名称');
      return;
    }
    setSubmitting(true);
    setErr('');
    try {
      const res = await api.registerDashboardPlatform({
        id: newId.trim(),
        name: newName.trim(),
        kind: newKind,
        color: newColor,
      });
      onSuccess(`✅ 已接入新平台「${res.platform.name}」`);
      onClose();
    } catch (e: any) {
      setErr(e?.message || '注册平台失败');
    } finally {
      setSubmitting(false);
    }
  };

  const jsonPayloadSample = JSON.stringify(
    {
      platform: platformId,
      items: [
        {
          id: 'demo_001',
          title: '作品标题',
          category: '开源工具',
          publishedDate: '2026-12-13',
          views: 18500,
          followersGain: 92,
          likes: 430,
          collects: 210,
          comments: 28,
          shares: 65,
          completionRate: 31.5,
        },
      ],
    },
    null,
    2
  );

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card dash-modal" onClick={(e) => e.stopPropagation()}>
        <div className="flex justify-between items-center">
          <h3 className="m-0">多平台数据接入与管理</h3>
          <button className="btn btn-sm btn-ghost" onClick={onClose}>✕</button>
        </div>

        <div className="tabs mb-0">
          <button className={`tab-btn ${tab === 'ingest' ? 'active' : ''}`} onClick={() => setTab('ingest')}>
            📥 批量粘贴 / JSON 导入
          </button>
          <button className={`tab-btn ${tab === 'add_platform' ? 'active' : ''}`} onClick={() => setTab('add_platform')}>
            ➕ 接入新平台
          </button>
          <button className={`tab-btn ${tab === 'api_guide' ? 'active' : ''}`} onClick={() => setTab('api_guide')}>
            🔌 外部脚本 / 定时推送 API
          </button>
        </div>

        {err && <div className="val-item err">{err}</div>}

        {tab === 'ingest' && (
          <div className="flex-col gap-12">
            <div className="field">
              <label className="field-label">目标平台</label>
              <select className="select" value={platformId} onChange={(e) => setPlatformId(e.target.value)}>
                {platforms.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.id})
                  </option>
                ))}
              </select>
            </div>
            <div className="text-xs text-muted lh-normal">
              支持 <strong>3 种格式自动识别</strong>：① 直接在「视频号助手」首页/内容管理页 <code className="inline-code">Cmd+A → Cmd+C</code> 整页粘贴；② 表格（逗号或 Tab 分隔：<code className="inline-code">标题, 播放/阅读, 涨粉, 点赞, 收藏, 评论, 转发, 完播率%, 发布日期, 分类</code>）；③ JSON 数组。导入时会自动按标题匹配本地剧集/文章并覆盖旧数字。
            </div>
            <textarea
              className="textarea textarea-mono"
              style={{ minHeight: 150 }}
              placeholder={'示例：\n开源神器平替收费软件, 1.8万, 95, 420, 210, 18, 66, 32.4%, 2026-12-12, 开源工具\n为什么熬夜会变笨, 9600, 42, 180, 90, 12, 55, 29.1%, 2026-12-11, 科普百科'}
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
            />
            <div className="flex justify-between items-center">
              <span className="text-sm text-muted">
                已解析 <strong className="text-accent">{parsedItems.length}</strong> 条有效记录
              </span>
              <div className="flex gap-8">
                <button className="btn" onClick={onClose}>取消</button>
                <button className="btn btn-primary" disabled={submitting || parsedItems.length === 0} onClick={handleIngest}>
                  {submitting ? '写入中...' : `写入 ${parsedItems.length} 条并更新今日快照`}
                </button>
              </div>
            </div>
          </div>
        )}

        {tab === 'add_platform' && (
          <div className="flex-col gap-12">
            <div className="text-xs text-muted">快速选择常见平台或自定义填写：</div>
            <div className="flex flex-wrap gap-6">
              {PRESET_PLATFORMS.map((pr) => (
                <button
                  key={pr.id}
                  type="button"
                  className="btn btn-sm"
                  onClick={() => {
                    setNewId(pr.id);
                    setNewName(pr.name);
                    setNewKind(pr.kind as any);
                    setNewColor(pr.color);
                  }}
                >
                  <span className="dash-color-dot" style={{ background: pr.color }} />
                  {pr.name}
                </button>
              ))}
            </div>
            <div className="form-grid-2">
              <div className="field">
                <label className="field-label">平台 ID（英文小写）</label>
                <input className="input" placeholder="如 xiaohongshu / bilibili" value={newId} onChange={(e) => setNewId(e.target.value)} />
              </div>
              <div className="field">
                <label className="field-label">显示名称</label>
                <input className="input" placeholder="如 小红书 / B站" value={newName} onChange={(e) => setNewName(e.target.value)} />
              </div>
            </div>
            <div className="form-grid-2">
              <div className="field">
                <label className="field-label">内容形态</label>
                <select className="select" value={newKind} onChange={(e) => setNewKind(e.target.value as any)}>
                  <option value="video">短视频 / 长视频</option>
                  <option value="article">图文 / 专栏</option>
                  <option value="mixed">视频 + 图文混合</option>
                </select>
              </div>
              <div className="field">
                <label className="field-label">标识颜色</label>
                <input className="input" type="color" value={newColor} onChange={(e) => setNewColor(e.target.value)} style={{ height: 34, padding: 2 }} />
              </div>
            </div>
            <div className="flex justify-end gap-8 mt-4">
              <button className="btn" onClick={onClose}>取消</button>
              <button className="btn btn-primary" disabled={submitting} onClick={handleAddPlatform}>
                {submitting ? '注册中...' : '确认接入平台'}
              </button>
            </div>
          </div>
        )}

        {tab === 'api_guide' && (
          <div className="flex-col gap-12">
            <div className="text-sm text-soft lh-normal">
              你的本地采集脚本、浏览器扩展或定时任务可直接以 JSON POST 到 <code className="inline-code">POST /api/dashboard/ingest</code>，看板会自动去重融合、计算日增与全账号排名：
            </div>
            <pre className="dash-code-block">{jsonPayloadSample}</pre>
            <div className="text-xs text-muted">
              每日快照统一保存在 <code className="inline-code">out/analytics/snapshots/YYYY-MM-DD.json</code>，支持随时回溯和跨天做差。
            </div>
            <div className="flex justify-end">
              <button className="btn btn-primary" onClick={onClose}>知道了</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
