import React, { useEffect, useRef } from 'react';

export default function EvidenceDrawer({ isOpen, title = 'Record Evidence', onClose, triggerRef, children }) {
  const closeBtnRef = useRef(null);
  const drawerRef = useRef(null);

  useEffect(() => {
    if (!isOpen) {
      // Ensure cleanup when drawer closes
      if (drawerRef.current) {
        drawerRef.current.style.overflow = 'auto';
        drawerRef.current.style.userSelect = 'auto';
      }
      return;
    }

    // Focus trap setup when drawer opens
    if (drawerRef.current) {
      drawerRef.current.style.overflow = 'hidden';
      drawerRef.current.style.userSelect = 'none';
    }

    // Move focus to close button immediately
    closeBtnRef.current?.focus();

    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      }
    };

    const onFocusOutside = (e) => {
      if (drawerRef.current && !drawerRef.current.contains(e.target)) {
        onClose();
      }
    };

    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('focusout', onFocusOutside, true);

    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('focusout', onFocusOutside, true);
      if (drawerRef.current) {
        drawerRef.current.style.overflow = 'auto';
        drawerRef.current.style.userSelect = 'auto';
      }
    };
  }, [isOpen, onClose, triggerRef]);

  if (!isOpen) return null;

  return (
    <div
      ref={drawerRef}
      className="evidence-drawer-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      aria-describedby={triggerRef?.current?.getAttribute('aria-label')}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      tabIndex={0}
    >
      <div className="evidence-drawer-panel" style={{}}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid var(--color-border)', paddingBottom: '12px' }}>
          <h3 style={{ margin: 0, fontSize: '15px', color: 'var(--color-navy-heading)' }}>{title}</h3>
          <button
            ref={closeBtnRef}
            type="button"
            className="btn-secondary btn-small"
            onClick={onClose}
            aria-label="Close evidence drawer"
          >
            Close (Esc)
          </button>
        </div>
        <div>{children}</div>
      </div>
    </div>
  );
}
