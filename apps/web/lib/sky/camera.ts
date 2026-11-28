import type { Camera, SkyBounds } from "@/lib/sky/types"

const MIN_SCALE = 0.25
const MAX_SCALE = 2.2

export function clampScale(s: number): number {
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, s))
}

export function framePoint(
  wx: number,
  wy: number,
  vw: number,
  vh: number,
  scale = 1,
  rightOffset = 0
): Camera {
  const s = clampScale(scale)
  const usableW = Math.max(240, vw - rightOffset)
  return {
    x: usableW / 2 - wx * s,
    y: vh * 0.45 - wy * s,
    scale: s,
  }
}

export function frameBounds(
  bounds: SkyBounds,
  vw: number,
  vh: number,
  rightOffset = 0
): Camera {
  const usableW = Math.max(280, vw - rightOffset)
  const usableH = Math.max(280, vh - 160)
  const bw = Math.max(320, bounds.maxX - bounds.minX + 180)
  const bh = Math.max(260, bounds.maxY - bounds.minY + 180)
  const scale = clampScale(Math.min(usableW / bw, usableH / bh, 1))
  const cx = (bounds.minX + bounds.maxX) / 2
  const cy = (bounds.minY + bounds.maxY) / 2
  return framePoint(cx, cy, vw, vh, scale, rightOffset)
}

export function zoomAt(
  cam: Camera,
  sx: number,
  sy: number,
  factor: number
): Camera {
  const nextScale = clampScale(cam.scale * factor)
  const ratio = nextScale / cam.scale
  return {
    x: sx - (sx - cam.x) * ratio,
    y: sy - (sy - cam.y) * ratio,
    scale: nextScale,
  }
}

export function toScreen(
  cam: Camera,
  wx: number,
  wy: number
): { x: number; y: number } {
  return {
    x: wx * cam.scale + cam.x,
    y: wy * cam.scale + cam.y,
  }
}
