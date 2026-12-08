import React from 'react'

export const Chip = ({ cls, children }) => <span className={`chip ${cls || 'cla'}`}>{children}</span>

export const Card = ({ title, children, className = '' }) => (
  <section className={`card ${className}`}>
    {title && <h2>{title}</h2>}
    {children}
  </section>
)

export const Bar = ({ label, value }) => (
  <div className="barrow">
    <div className="barhead"><span>{label}</span><b>{Number(value).toFixed(2)}</b></div>
    <div className="bar" role="img" aria-label={`${label} ${Number(value).toFixed(2)}`}>
      <i style={{ width: `${Math.round(Math.min(1, Math.max(0, value)) * 100)}%` }} />
    </div>
  </div>
)

export const ErrorBox = ({ error, onRetry }) => (
  <div className="notice bad" role="alert">
    <span>{error.message}</span>
    {onRetry && <button className="btn" onClick={onRetry}>Retry</button>}
  </div>
)

export const Loading = () => <p className="mut" aria-live="polite">Loading...</p>

export function State({ loading, error, data, reload, children }) {
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (loading && !data) return <Loading />
  return data ? children(data) : null
}
