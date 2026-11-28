"use client"

import { useRef, useState } from "react"
import {
  IconFocusCentered,
  IconMinus,
  IconPlus,
  IconRotateClockwise,
} from "@tabler/icons-react"

import { CloudFrame } from "@/components/sky/cloud-frame"
import { Threads } from "@/components/sky/threads"
import { clampScale, zoomAt } from "@/lib/sky/camera"
import type { Camera, SkyEdge, SkyGraph, SkyNode } from "@/lib/sky/types"
import { Button } from "@workspace/ui/components/button"

export function SkyScene({
  graph,
  camera,
  flying,
  focusId,
  travelEdgeId,
  hasMovedNodes,
  activeCardRef,
  onCameraChange,
  onStopFlying,
  onFocusNode,
  onDoubleClickNode,
  onMoveNode,
  onResetNodes,
  onTravelEdge,
  onFitCluster,
}: {
  graph: SkyGraph
  camera: Camera
  flying: boolean
  focusId: string | null
  travelEdgeId: string | null
  hasMovedNodes: boolean
  activeCardRef: React.RefObject<HTMLDivElement | null>
  onCameraChange: (cam: Camera) => void
  onStopFlying: () => void
  onFocusNode: (node: SkyNode) => void
  onDoubleClickNode?: (node: SkyNode) => void
  onMoveNode: (nodeId: string, dx: number, dy: number) => void
  onResetNodes: () => void
  onTravelEdge: (edge: SkyEdge) => void
  onFitCluster: () => void
}) {
  const stageRef = useRef<HTMLDivElement | null>(null)
  const panRef = useRef<{
    x: number
    y: number
    camX: number
    camY: number
  } | null>(null)
  const nodeDragRef = useRef<{
    id: string
    startX: number
    startY: number
    lastX: number
    lastY: number
    moved: boolean
  } | null>(null)
  const [panning, setPanning] = useState(false)
  const [draggingNodeId, setDraggingNodeId] = useState<string | null>(null)

  const zoomCenter = (factor: number) => {
    const el = stageRef.current
    const vw = el?.clientWidth ?? window.innerWidth
    const vh = el?.clientHeight ?? window.innerHeight
    onStopFlying()
    onCameraChange(zoomAt(camera, vw / 2, vh * 0.45, factor))
  }

  return (
    <div
      ref={stageRef}
      tabIndex={-1}
      onDoubleClick={(e) => {
        if (e.target === stageRef.current) onFitCluster()
      }}
      onPointerDown={(e) => {
        if (e.button !== 0) return
        if ((e.target as HTMLElement).closest("button, [role='button'], video"))
          return
        onStopFlying()
        panRef.current = {
          x: e.clientX,
          y: e.clientY,
          camX: camera.x,
          camY: camera.y,
        }
        setPanning(true)
      }}
      onPointerMove={(e) => {
        const d = panRef.current
        if (!d) return
        onCameraChange({
          ...camera,
          x: d.camX + (e.clientX - d.x),
          y: d.camY + (e.clientY - d.y),
        })
      }}
      onPointerUp={() => {
        panRef.current = null
        setPanning(false)
      }}
      onPointerCancel={() => {
        panRef.current = null
        setPanning(false)
      }}
      onWheel={(e) => {
        e.preventDefault()
        onStopFlying()
        const factor = e.deltaY < 0 ? 1.12 : 0.89
        onCameraChange(
          zoomAt(
            { ...camera, scale: clampScale(camera.scale) },
            e.clientX,
            e.clientY,
            factor
          )
        )
      }}
      className={`fixed inset-0 touch-none overflow-hidden select-none focus:outline-none ${
        panning ? "cursor-grabbing" : "cursor-grab"
      }`}
    >
      <div
        className="sky-world absolute top-0 left-0 origin-top-left"
        style={{
          transform: `translate3d(${camera.x}px, ${camera.y}px, 0) scale(${camera.scale})`,
          transition:
            flying && !panning
              ? "transform 850ms cubic-bezier(0.22, 0.8, 0.24, 1)"
              : "none",
        }}
      >
        <Threads
          nodes={graph.nodes}
          edges={graph.edges}
          travelEdgeId={travelEdgeId}
          onTravel={onTravelEdge}
        />

        {graph.nodes.map((node) => {
          const isCard = node.kind === "card"
          const isDraggingThis = draggingNodeId === node.id
          return (
            <div
              key={node.id}
              ref={isCard ? activeCardRef : undefined}
              onPointerDown={(e) => {
                if (e.button !== 0) return
                if ((e.target as HTMLElement).closest("video")) return
                e.stopPropagation()
                onStopFlying()
                e.currentTarget.setPointerCapture(e.pointerId)
                nodeDragRef.current = {
                  id: node.id,
                  startX: e.clientX,
                  startY: e.clientY,
                  lastX: e.clientX,
                  lastY: e.clientY,
                  moved: false,
                }
                setDraggingNodeId(node.id)
              }}
              onPointerMove={(e) => {
                const drag = nodeDragRef.current
                if (!drag || drag.id !== node.id) return
                const totalDist = Math.hypot(
                  e.clientX - drag.startX,
                  e.clientY - drag.startY
                )
                if (totalDist > 5) drag.moved = true
                if (!drag.moved) return
                const dx = (e.clientX - drag.lastX) / camera.scale
                const dy = (e.clientY - drag.lastY) / camera.scale
                drag.lastX = e.clientX
                drag.lastY = e.clientY
                onMoveNode(node.id, dx, dy)
              }}
              onPointerUp={(e) => {
                const drag = nodeDragRef.current
                if (e.currentTarget.hasPointerCapture(e.pointerId)) {
                  e.currentTarget.releasePointerCapture(e.pointerId)
                }
                if (drag && drag.id === node.id) {
                  const wasMoved = drag.moved
                  nodeDragRef.current = null
                  setDraggingNodeId(null)
                  if (!wasMoved) {
                    onFocusNode(node)
                  }
                }
              }}
              onPointerCancel={() => {
                nodeDragRef.current = null
                setDraggingNodeId(null)
              }}
              className={`sky-node absolute -translate-x-1/2 -translate-y-1/2 ${
                isDraggingThis
                  ? "z-30 cursor-grabbing"
                  : "cursor-grab transition-[left,top] duration-700 ease-out"
              }`}
              style={{
                left: node.x,
                top: node.y,
                width: node.w,
                height: node.h,
              }}
            >
              <CloudFrame
                variant={node.kind}
                src={node.src}
                selected={node.selected}
                focused={focusId === node.id}
                pendingChoice={node.pendingChoice}
                label={node.label}
                sublabel={node.sublabel}
                seed={node.seed}
                width={node.w}
                onClick={() => {
                  // Klavye Enter/Space erişilebilirliği için korunur; fare tıklamaları pointerUp ile yönetilir
                  if (!nodeDragRef.current) onFocusNode(node)
                }}
                onDoubleClick={() => onDoubleClickNode?.(node)}
              />
            </div>
          )
        })}
      </div>

      {/* Masaüstü kullanım ipucu */}
      <div className="pointer-events-none fixed bottom-4 left-4 z-10 hidden rounded-full bg-white/70 px-3 py-1 text-[11px] text-muted-foreground shadow-2xs backdrop-blur-sm md:block">
        Bulutları sürükle · Çift tıkla büyüt · Boş alanı kaydır
      </div>

      {/* Yakınlaştırma ve bulut sıfırlama kontrolleri */}
      <div className="fixed right-4 bottom-4 z-20 flex items-center gap-1 rounded-full bg-white/85 p-1 shadow-sm backdrop-blur-md">
        {hasMovedNodes && (
          <Button
            size="icon-sm"
            variant="ghost"
            aria-label="Bulut konumlarını sıfırla"
            title="Bulut konumlarını sıfırla"
            onClick={onResetNodes}
          >
            <IconRotateClockwise className="size-4" />
          </Button>
        )}
        <Button
          size="icon-sm"
          variant="ghost"
          aria-label="Yakınlaştır"
          onClick={() => zoomCenter(1.2)}
        >
          <IconPlus className="size-4" />
        </Button>
        <Button
          size="icon-sm"
          variant="ghost"
          aria-label="Uzaklaştır"
          onClick={() => zoomCenter(0.83)}
        >
          <IconMinus className="size-4" />
        </Button>
        <Button
          size="icon-sm"
          variant="ghost"
          aria-label="Kümeyi sığdır"
          onClick={onFitCluster}
        >
          <IconFocusCentered className="size-4" />
        </Button>
      </div>
    </div>
  )
}
