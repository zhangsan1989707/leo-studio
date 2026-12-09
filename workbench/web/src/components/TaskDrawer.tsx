import React, { useEffect, useRef } from 'react';
import type { TaskRecord } from '../types';

interface Props {
  task: TaskRecord | null;
  expanded: boolean;
  onToggle: () => void;
  onClose: () => void;
  onCancel: (id: string) => void;
}

export const TaskDrawer: React.FC<Props> = ({
  task,
  expanded,
  onToggle,
  onClose,
  onCancel,
}) => {
  const termRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (expanded && termRef.current) {
      termRef.current.scrollTop = termRef.current.scrollHeight;
    }
  }, [task?.logs.length, expanded]);

  if (!task) return null;

  const statusBadge =
    task.status === 'queued' ? (
      <span className="badge badge-info">🕒 排队中</span>
    ) : task.status === 'running' ? (
      <span className="badge badge-accent">⏳ 运行中</span>
    ) : task.status === 'done' ? (
      <span className="badge badge-ok">✅ 已完成</span>
    ) : task.status === 'cancelled' ? (
      <span className="badge badge-warn">🛑 已取消</span>
    ) : (
      <span className="badge badge-err">❌ 失败 (code {task.exitCode})</span>
    );

  return (
    <div className="task-dock">
      <div className="task-dock-header" onClick={onToggle}>
        <div className="flex items-center gap-8 min-w-0">
          {statusBadge}
          <span
            style={{
              fontWeight: 600,
              fontSize: 13,
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              whiteSpace: 'nowrap',
            }}
          >
            {task.label}
          </span>
        </div>
        <div className="flex items-center gap-6">
          {(task.status === 'running' || task.status === 'queued') && (
            <button
              className="btn btn-sm btn-danger"
              onClick={(e) => {
                e.stopPropagation();
                onCancel(task.id);
              }}
            >
              取消
            </button>
          )}
          <button
            className="btn btn-sm btn-ghost"
            onClick={(e) => {
              e.stopPropagation();
              onToggle();
            }}
          >
            {expanded ? '收起' : '展开日志'}
          </button>
          {task.status !== 'running' && task.status !== 'queued' && (
            <button
              className="btn btn-sm btn-ghost"
              onClick={(e) => {
                e.stopPropagation();
                onClose();
              }}
            >
              ✕
            </button>
          )}
        </div>
      </div>

      {expanded && (
        <div className="task-terminal" ref={termRef}>
          {task.logs.length === 0 ? '等待日志输出...' : task.logs.join('\n')}
        </div>
      )}
    </div>
  );
};
