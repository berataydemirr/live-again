"use client"

import { useRef, useState } from "react"
import { IconFocusCentered, IconMinus, IconPlus } from "@tabler/icons-react"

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
  activeCardRef,
  onCameraChange,
  onStopFlying,
  onFocusNode,
  onTravelEdge,
  onFitCluster,
}: {
  graph: SkyGraph
  camera: Camera
  flying: boolean
  focusId: string | null
  travelEdgeId: string | null
  activeCardRef: React.RefObject<HTMLDivElement | null>
  onCameraChange: (cam: Camera) => void
  onStopFlying: () => void
  onFocusNode: (node: SkyNode) => void
  onTravelEdge: (edge: SkyEdge) => void
  onFitCluster: () => void
}) {
  const stageRef = useRef<HTMLDivElement | null>(null)
  const dragRef = useRef<{
    x: number
    y: number
    camX: number
    camY: number
    moved: boolean
  } | null>(null)
  const [dragging, setDragging] = useState(false)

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
        dragRef.current = {
          x: e.clientX,
          y: e.clientY,
          camX: camera.x,
          camY: camera.y,
          moved: false,
        }
        setDragging(true)
      }}
      onPointerMove={(e) => {
        const d = dragRef.current
        if (!d) return
        const dx = e.clientX - d.x
        const dy = e.clientY - d.y
        if (Math.abs(dx) > 3 || Math.abs(dy) > 3) d.moved = true
        onCameraChange({
          ...camera,
          x: d.camX + dx,
          y: d.camY + dy,
        })
      }}
      onPointerUp={() => {
        dragRef.current = null
        setDragging(false)
      }}
      onPointerCancel={() => {
        dragRef.current = null
        setDragging(false)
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
        dragging ? "cursor-grabbing" : "cursor-grab"
      }`}
    >
      <div
        className="sky-world absolute top-0 left-0 origin-top-left"
        style={{
          transform: `translate3d(${camera.x}px, ${camera.y}px, 0) scale(${camera.scale})`,
          transition:
            flying && !dragging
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
          return (
            <div
              key={node.id}
              ref={isCard ? activeCardRef : undefined}
              className="sky-node absolute -translate-x-1/2 -translate-y-1/2 transition-[left,top] duration-700 ease-out"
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
                onClick={() => onFocusNode(node)}
              />
            </div>
          )
        })}
      </div>

      {/* Yakınlaştırma kontrolleri */}
      <div className="fixed right-4 bottom-4 z-20 flex items-center gap-1 rounded-full bg-white/75 p-1 shadow-sm backdrop-blur-md">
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
