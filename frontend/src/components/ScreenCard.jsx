import React from 'react';
import { IconEvidence } from './Icons';

export default function ScreenCard({
  scopeFilters = [],
  coverageLabel = null,
  staleNotice = null,
  errorNotice = null,
  metricCards = [],
  primaryContent,
  inspectorContent,
  evidenceColumns = [],
  evidenceRows = [],
  evidenceTitle = 'Evidence list',
  evidenceActions,
  onRowClick,
  emptyState,
  isLoading = false,
}) {
  return (
    <article className="analyst-workstation-card">
      {/* Scope & Coverage Bar */}
      <div className="card-scope-bar">
        <div className="scope-bar-tags">
          {scopeFilters.map((tag, idx) => (
            <React.Fragment key={idx}>
              {idx > 0 && <span className="scope-bar-sep">/</span>}
              <span className={`scope-bar-tag ${idx === 0 ? 'active' : ''}`}>{tag}</span>
            </React.Fragment>
          ))}
        </div>
        {coverageLabel && (
          <span className="scope-coverage-pill">{coverageLabel}</span>
        )}
      </div>

      {/* Independent Stale / Refresh-Error Banners */}
      {staleNotice && (
        <div className="state-banner stale" role="status">
          <strong>Stale snapshot:</strong> {staleNotice}
        </div>
      )}
      {errorNotice && (
        <div className="state-banner error" role="alert">
          <strong>Refresh failed:</strong> {errorNotice}
        </div>
      )}

      {/* Metric Summary Bar */}
      {metricCards.length > 0 && (
        <div className="metrics-summary-bar">
          {metricCards.map((mc, idx) => (
            <div key={idx} className="metric-summary-card">
              <span className="metric-summary-label">{mc.label}</span>
              <div className="metric-summary-value-row">
                <span className="metric-summary-val tabular-nums">{isLoading ? '—' : mc.value}</span>
                {mc.sub && <span className="metric-summary-sub">{mc.sub}</span>}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Empty / Access Denied / Unconfigured Dataset State */}
      {emptyState ? (
        <div style={{ padding: '24px' }}>
          {emptyState}
        </div>
      ) : (
        <>
          <div className="grid-12-content">
            <section className="col-primary-8">
              {isLoading ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', padding: '16px' }}>
                  <div className="skeleton skeleton-text" aria-live="polite" style={{ width: '40%' }} />
                  <div className="skeleton skeleton-card" aria-live="polite" style={{ height: '220px' }} />
                </div>
              ) : (
                primaryContent
              )}
            </section>

            <aside className="col-inspector-4">
              {isLoading ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', padding: '16px' }}>
                  <div className="skeleton skeleton-text" aria-live="polite" style={{ width: '60%' }} />
                  <div className="skeleton skeleton-card" aria-live="polite" style={{ height: '100px' }} />
                  <div className="skeleton skeleton-card" aria-live="polite" style={{ height: '100px' }} />
                </div>
              ) : (
                inspectorContent
              )}
            </aside>
          </div>

          {/* Evidence List Table at Bottom */}
          {evidenceColumns.length > 0 && (
            <section className="evidence-section">
              <div className="evidence-header-row">
                <h3 className="evidence-heading">
                  <IconEvidence /> <span>{evidenceTitle}</span>
                </h3>
                {evidenceActions && <div className="evidence-actions">{evidenceActions}</div>}
              </div>

              <div className="evidence-table-container">
                <table className="evidence-table" aria-label={evidenceTitle}>
                  <thead>
                    <tr>
                      {evidenceColumns.map((col, idx) => (
                        <th key={idx} scope="col">{col}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {evidenceRows.length > 0 ? (
                      evidenceRows.map((row, rIdx) => (
                        <tr
                          key={rIdx}
                          className={onRowClick ? 'clickable' : ''}
                          onClick={(e) => onRowClick && onRowClick(row, e.currentTarget)}
                          tabIndex={onRowClick ? 0 : undefined}
                          onKeyDown={(e) => {
                            if (onRowClick && (e.key === 'Enter' || e.key === ' ')) {
                              e.preventDefault();
                              onRowClick(row, e.currentTarget);
                            }
                          }}
                        >
                          {Array.isArray(row.cells) ? (
                            row.cells.map((cell, cIdx) => (
                              <td key={cIdx}>{cell}</td>
                            ))
                          ) : (
                            Object.values(row).map((val, cIdx) => (
                              <td key={cIdx}>{val}</td>
                            ))
                          )}
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td colSpan={evidenceColumns.length} style={{ textAlign: 'center', color: 'var(--color-text-muted)', padding: '24px' }}>
                          No matching records for the active scope and filters.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </article>
  );
}
