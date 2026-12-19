import React from 'react'
import { pct } from '../format.js'

export function Donut({ rows, label }) {
  const total = rows.reduce((s, r) => s + r.count, 0)
  const R = 54, C = 2 * Math.PI * R
  let offset = 0
  return (
    <div className="donutwrap">
      <svg viewBox="0 0 140 140" width="170" height="170" role="img"
           aria-label={`${label}: ${rows.filter((r) => r.count).map((r) => `${r.label} ${r.count}`).join(', ') || 'no data'}`}>
        <circle cx="70" cy="70" r={R} fill="none" stroke="var(--line2)" strokeWidth="18" />
        {rows.filter((r) => r.count > 0).map((r) => {
          const len = (r.count / total) * C
          const el = (
            <circle key={r.key} cx="70" cy="70" r={R} fill="none" stroke={r.color} strokeWidth="18"
                    strokeDasharray={`${len} ${C - len}`} strokeDashoffset={-offset} transform="rotate(-90 70 70)" />
          )
          offset += len
          return el
        })}
        <text x="70" y="70" textAnchor="middle" className="svgbig">{total}</text>
        <text x="70" y="88" textAnchor="middle" className="svgsmall">runs</text>
      </svg>
      <ul className="legend">
        {rows.map((r) => (
          <li key={r.key}><i style={{ background: r.color }} />{r.label}<b>{r.count}</b>
            <span className="mut small">{pct(r.count, total)}%</span></li>
        ))}
      </ul>
    </div>
  )
}

export function HBars({ rows }) {
  const total = rows.reduce((s, r) => s + r.count, 0)
  return (
    <div className="hbars">
      {rows.map((r) => (
        <div key={r.key} className="hrow">
          <span className="hlabel">{r.label}</span>
          <div className="hbar" role="img" aria-label={`${r.label}: ${r.count} (${pct(r.count, total)}%)`}>
            <i style={{ width: `${pct(r.count, total)}%`, background: r.color }} />
          </div>
          <b className="hcount">{r.count}</b><span className="mut small hpct">{pct(r.count, total)}%</span>
        </div>
      ))}
    </div>
  )
}

export function Histogram({ buckets, threshold = 0.8 }) {
  const max = Math.max(1, ...buckets.map((b) => b.count))
  return (
    <svg viewBox="0 0 320 160" role="img" className="chart"
         aria-label={`Confidence score distribution: ${buckets.map((b) => `${b.bucket} ${b.count}`).join(', ')}`}>
      {buckets.map((b, i) => {
        const h = (b.count / max) * 100
        return (
          <g key={b.bucket}>
            <rect x={20 + i * 29} y={120 - h} width="24" height={h} rx="3" fill="var(--accent)" />
            {b.count > 0 && <text x={32 + i * 29} y={114 - h} textAnchor="middle" className="svgsmall">{b.count}</text>}
            {i % 2 === 0 && <text x={20 + i * 29} y="136" className="svgsmall">{(i / 10).toFixed(1)}</text>}
          </g>
        )
      })}
      <text x="310" y="136" textAnchor="end" className="svgsmall">1.0</text>
      <line x1={20 + threshold * 10 * 29} x2={20 + threshold * 10 * 29} y1="6" y2="120" stroke="var(--esc-fg)" strokeDasharray="4 3" />
      <text x={16 + threshold * 10 * 29} y="14" textAnchor="end" className="svgsmall">answer threshold {threshold.toFixed(2)}</text>
      <line x1="16" x2="312" y1="120" y2="120" stroke="var(--line)" />
    </svg>
  )
}

export function Radar({ values }) {
  const axes = [['Reasoning', 0, -1], ['Evidence', 1, 0], ['Consistency', 0, 1], ['Context', -1, 0]]
  const pt = (dx, dy, k) => `${110 + dx * 70 * k},${110 + dy * 70 * k}`
  const ring = (k) => axes.map(([, dx, dy]) => pt(dx, dy, k)).join(' ')
  const shape = axes.map(([n, dx, dy]) => pt(dx, dy, values[n.toLowerCase()])).join(' ')
  return (
    <svg viewBox="-30 -6 280 232" role="img" className="chart radar"
         aria-label={`Confidence dimensions: ${axes.map(([n]) => `${n} ${Number(values[n.toLowerCase()]).toFixed(2)}`).join(', ')}`}>
      {[0.25, 0.5, 0.75, 1].map((k) => <polygon key={k} points={ring(k)} fill="none" stroke="var(--line)" />)}
      {axes.map(([n, dx, dy]) => <line key={n} x1="110" y1="110" x2={110 + dx * 70} y2={110 + dy * 70} stroke="var(--line)" />)}
      <polygon points={shape} fill="var(--accent)" fillOpacity="0.28" stroke="var(--accent)" strokeWidth="2" />
      {axes.map(([n, dx, dy]) => (
        <text key={n} x={110 + dx * 82} y={110 + dy * 82 + (dy > 0 ? 12 : dy < 0 ? -4 : 4)}
              textAnchor={dx > 0 ? 'start' : dx < 0 ? 'end' : 'middle'} className="svgsmall">
          {n} {Number(values[n.toLowerCase()]).toFixed(2)}
        </text>
      ))}
    </svg>
  )
}

export function LineChart({ points }) {
  const n = points.length
  const x = (i) => 34 + (i * 290) / (n - 1)
  const y = (v) => 124 - v * 112
  return (
    <svg viewBox="0 0 340 160" role="img" className="chart"
         aria-label={`Confidence score of the last ${n} runs, from ${points[0].y.toFixed(2)} to ${points[n - 1].y.toFixed(2)}`}>
      {[0, 0.5, 1].map((g) => (
        <g key={g}><line x1="30" x2="330" y1={y(g)} y2={y(g)} stroke="var(--line)" />
          <text x="26" y={y(g) + 3} textAnchor="end" className="svgsmall">{g.toFixed(1)}</text></g>
      ))}
      <polyline points={points.map((p, i) => `${x(i)},${y(p.y)}`).join(' ')} fill="none" stroke="var(--accent)" strokeWidth="2" />
      {points.map((p, i) => (
        <circle key={p.id} cx={x(i)} cy={y(p.y)} r="4" fill={p.color}><title>{`${p.incident} - ${p.decision} - ${p.y.toFixed(2)}`}</title></circle>
      ))}
      <text x="30" y="150" className="svgsmall">older</text>
      <text x="330" y="150" textAnchor="end" className="svgsmall">latest</text>
    </svg>
  )
}

export function DayBars({ days }) {
  const max = Math.max(1, ...days.map((d) => d.runs))
  const w = Math.min(36, 300 / days.length - 6)
  return (
    <svg viewBox="0 0 340 160" role="img" className="chart"
         aria-label={`Runs per day: ${days.map((d) => `${d.day} ${d.runs}`).join(', ')}`}>
      {days.map((d, i) => {
        const h = (d.runs / max) * 100, e = (d.escalations / max) * 100, x0 = 30 + i * (w + 6)
        return (
          <g key={d.day}>
            <rect x={x0} y={120 - h} width={w} height={h} rx="3" fill="var(--accent)" />
            <rect x={x0} y={120 - e} width={w} height={e} rx="3" fill="var(--esc-fg)" />
            <text x={x0 + w / 2} y="136" textAnchor="middle" className="svgsmall">{d.day.slice(5)}</text>
          </g>
        )
      })}
      <line x1="26" x2="334" y1="120" y2="120" stroke="var(--line)" />
    </svg>
  )
}
//fix
