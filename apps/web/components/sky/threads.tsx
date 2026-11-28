"use client"

import type { SkyEdge, SkyNode } from "@/lib/sky/types"

export function Threads({
  nodes,
  edges,
  travelEdgeId,
  onTravel,
}: {
  nodes: SkyNode[]
  edges: SkyEdge[]
  travelEdgeId: string | null
  onTravel: (edge: SkyEdge) => void
}) {
  const byId = new Map(nodes.map((n) => [n.id, n]))

  return (
    <svg
      className="pointer-events-none absolute top-0 left-0 h-px w-px overflow-visible"
      aria-hidden="false"
    >
      {edges.map((edge) => {
        const from = byId.get(edge.from)
        const to = byId.get(edge.to)
        if (!from || !to) return null

        const verticalFlow =
          edge.kind === "card" || edge.kind === "refine" || edge.kind === "film"
        const midY = (from.y + to.y) / 2
        const mx = (from.x + to.x) / 2
        const d1 = verticalFlow
          ? `M ${from.x},${from.y} C ${from.x},${midY} ${to.x},${midY} ${to.x},${to.y}`
          : `M ${from.x},${from.y} Q ${mx},${midY + edge.sag} ${to.x},${to.y}`
        const d2 = verticalFlow
          ? `M ${from.x},${from.y} C ${from.x + 14},${midY} ${to.x - 14},${midY} ${to.x},${to.y}`
          : `M ${from.x},${from.y} Q ${mx},${midY + edge.sag * 0.75} ${to.x},${to.y}`
        const isTraveling = travelEdgeId === edge.id
        const delay = `-${((edge.seed % 70) / 10).toFixed(1)}s`

        return (
          <g
            key={edge.id}
            tabIndex={0}
            role="button"
            aria-label="Işığı takip et"
            className="sky-thread-group pointer-events-auto focus:outline-none"
            onClick={(e) => {
              e.stopPropagation()
              onTravel(edge)
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault()
                onTravel(edge)
              }
            }}
          >
            {/* Vuruş alanı */}
            <path
              d={d1}
              fill="none"
              stroke="transparent"
              strokeWidth={28}
              style={{ pointerEvents: "stroke" }}
            />
            {/* Parıltı */}
            <path
              d={d1}
              fill="none"
              strokeWidth={isTraveling ? 7 : 5}
              opacity={isTraveling ? 0.95 : 0.55}
              className="sky-thread-glow"
            />
            {/* Ana tel + ikinci ince tel */}
            <path
              d={d1}
              fill="none"
              strokeWidth={1.15}
              className="sky-thread-line"
            />
            <path
              d={d2}
              fill="none"
              strokeWidth={0.7}
              opacity={0.6}
              className="sky-thread-line"
            />
            {/* Hüzme */}
            <path
              d={d1}
              fill="none"
              pathLength={100}
              strokeWidth={isTraveling ? 3.2 : 2.2}
              strokeLinecap="round"
              className={isTraveling ? "sky-beam-once" : "sky-beam"}
              style={isTraveling ? undefined : { animationDelay: delay }}
            />
          </g>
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
