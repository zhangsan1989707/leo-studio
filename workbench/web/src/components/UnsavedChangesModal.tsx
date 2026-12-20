import React, { useEffect } from 'react';

export interface UnsavedGuardState {
  dirty: boolean;
  label: string;
  save: () => Promise<boolean>;
}

export const CLEAN_UNSAVED_GUARD: UnsavedGuardState = {
  dirty: false,
  label: '',
  save: async () => true,
};

interface Props {
  open: boolean;
  label: string;
  saving: boolean;
  mode?: 'leave' | 'archive';
  title?: string;
  description?: string;
  saveLabel?: string;
  savingLabel?: string;
  saveHint?: string;
  discardLabel?: string;
  cancelLabel?: string;
  onSaveAndLeave: () => void;
  onDiscardAndLeave: () => void;
  onCancel: () => void;
}

export const UnsavedChangesModal: React.FC<Props> = ({
  open,
  label,
  saving,
  mode = 'leave',
  title = '离开当前编辑页面？',
  description,
  saveLabel = '保存并离开',
  savingLabel = '正在保存并离开...',
  saveHint = '推荐 · 保存成功后切换',
  discardLabel = '放弃修改并离开',
  cancelLabel = '继续编辑',
  onSaveAndLeave,
  onDiscardAndLeave,
  onCancel,
}) => {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !saving) {
        e.preventDefault();
        onCancel();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, saving, onCancel]);

  if (!open) return null;

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="unsaved-modal-title"
      data-unsaved-modal="true"
      data-unsaved-mode={mode}
      onClick={() => {
        if (!saving) onCancel();
      }}
    >
      <div
        className="modal-card"
        style={{ maxWidth: 440, width: '100%' }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-8 mb-8">
          <span className="badge badge-warn">未保存修改</span>
          <h3 id="unsaved-modal-title" className="m-0">
            {title}
          </h3>
        </div>
        <p className="text-sm text-muted mb-16 lh-normal">
          {description ?? `当前内容${label ? `（${label}）` : ''}存在尚未保存的修改，请选择如何处理。`}
        </p>
        <div className="flex-col gap-8">
          <button
            type="button"
            className="btn btn-primary w-full justify-between"
            data-unsaved-action="save"
            disabled={saving}
            onClick={onSaveAndLeave}
          >
            <span>{saving ? savingLabel : saveLabel}</span>
            <span className="text-xs" style={{ opacity: 0.85 }}>
              {saveHint}
            </span>
          </button>
          <div className="flex gap-8">
            <button
              type="button"
              className="btn btn-ghost-danger flex-1"
              data-unsaved-action="discard"
              disabled={saving}
              onClick={onDiscardAndLeave}
            >
              {discardLabel}
            </button>
            <button
              type="button"
              className="btn flex-1"
              data-unsaved-action="cancel"
              disabled={saving}
              onClick={onCancel}
            >
              {cancelLabel}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
