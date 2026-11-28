"use client"

import type { SkyEdge, SkyNode } from "@/lib/sky/types"

export function Threads({
  nodes,
  edges,
}: {
  nodes: SkyNode[]
  edges: SkyEdge[]
  travelEdgeId?: string | null
  onTravel?: (edge: SkyEdge) => void
}) {
  // Sade bağlantılar: tek ince, yarı saydam çizgi. Tıklanmaz, dikkat dağıtmaz;
  // yalnızca hangi görselin hangisinden türediğini gösterir.
  const byId = new Map(nodes.map((n) => [n.id, n]))
  return (
    <svg
      className="pointer-events-none absolute top-0 left-0 h-px w-px overflow-visible"
      aria-hidden="true"
    >
      {edges.map((edge) => {
        const from = byId.get(edge.from)
        const to = byId.get(edge.to)
        if (!from || !to) return null
        const midY = (from.y + to.y) / 2
        const d = `M ${from.x},${from.y} C ${from.x},${midY} ${to.x},${midY} ${to.x},${to.y}`
        return (
          <path
            key={edge.id}
            d={d}
            fill="none"
            stroke="currentColor"
            strokeWidth={1.25}
            strokeLinecap="round"
            className="text-foreground/15"
          />
        )
      })}
    </svg>
  )
}

export type DockThreadTarget = {
  id: string
  x: number
  y: number
}

export function DockThreads({
  origin,
  targets,
  hidden,
}: {
  origin: { x: number; y: number } | null
  targets: DockThreadTarget[]
  hidden?: boolean
}) {
  if (!origin || targets.length === 0) return null

  return (
    <svg
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-10 h-full w-full overflow-visible transition-opacity duration-300"
      style={{ opacity: hidden ? 0 : 1 }}
    >
      {targets.map((t) => {
        const mx = (origin.x + t.x) / 2
        const my =
          Math.min(origin.y, t.y) + Math.abs(t.y - origin.y) * 0.45 - 40
        const d = `M ${origin.x},${origin.y} Q ${mx},${my} ${t.x},${t.y}`
        return (
          <g key={t.id}>
            <path
              d={d}
              fill="none"
              strokeWidth={4}
              className="sky-thread-glow"
              opacity={0.45}
            />
            <path
              d={d}
              fill="none"
              strokeWidth={1.1}
              className="sky-thread-line"
            />
            <path
              d={d}
              fill="none"
              pathLength={100}
              strokeWidth={2}
              strokeLinecap="round"
              className="sky-beam"
            />
          </g>
        )
      })}
    </svg>
  )
}
