export type DissolveVariant = "sky" | "panel"

export type FrameStyle =
  | "baroque"
  | "rococo"
  | "scalloped"
  | "cartouche"
  | "arabesque"
  | "ogee"

export interface RectBounds {
  left: number
  top: number
  right: number
  bottom: number
}

interface FrameParams {
  style: FrameStyle
  lobes: number
  crestHeight: number
  voluteSize: number
  phaseA: number
  phaseB: number
  asymmetry: number
}

const FRAME_STYLES: readonly FrameStyle[] = [
  "baroque",
  "rococo",
  "scalloped",
  "cartouche",
  "arabesque",
  "ogee",
]

const BAYER_4X4 = [
  [0, 8, 2, 10],
  [12, 4, 14, 6],
  [3, 11, 1, 9],
  [15, 7, 13, 5],
] as const

const MAX_CACHE_ENTRIES = 150
const maskCache = new Map<string, string>()

let maskCanvas: HTMLCanvasElement | null = null
let maskCtx: CanvasRenderingContext2D | null = null

export function getInnerRectRatio(variant: DissolveVariant): {
  insetX: number
  insetY: number
} {
  return variant === "sky"
    ? { insetX: 0.1, insetY: 0.12 }
    : { insetX: 0.07, insetY: 0.09 }
}

export function getInnerRectBounds(
  width: number,
  height: number,
  variant: DissolveVariant
): RectBounds {
  const { insetX, insetY } = getInnerRectRatio(variant)
  const cell = variant === "sky" ? 8 : 9

  const snapSide = (total: number, ratio: number): [number, number] => {
    if (total < cell * 4) {
      const pad = Math.max(2, Math.floor(total * ratio))
      return [pad, Math.max(pad + 1, Math.floor(total - pad))]
    }
    const start = Math.max(cell, Math.round((total * ratio) / cell) * cell)
    const maxEnd = Math.floor((total - 2) / cell) * cell
    const end = Math.min(
      maxEnd,
      Math.max(start + cell, Math.round((total * (1 - ratio)) / cell) * cell)
    )
    return [start, Math.max(start + cell, end)]
  }

  const [left, right] = snapSide(width, insetX)
  const [top, bottom] = snapSide(height, insetY)
  return { left, top, right, bottom }
}

function clamp(v: number, min: number, max: number): number {
  return v <= min ? min : v >= max ? max : v
}

function clamp01(v: number): number {
  return v <= 0 ? 0 : v >= 1 ? 1 : v
}

function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = clamp01((x - edge0) / (edge1 - edge0 || 1))
  return t * t * (3 - 2 * t)
}

function avalanche32(x: number): number {
  let z = (Math.floor(x) ^ 0x9e3779b9) >>> 0
  z = Math.imul(z ^ (z >>> 16), 0x85ebca6b) >>> 0
  z = Math.imul(z ^ (z >>> 13), 0xc2b2ae35) >>> 0
  return (z ^ (z >>> 16)) >>> 0
}

function splitMixRand(state: { s: number }): number {
  state.s = (state.s + 0x9e3779b9) >>> 0
  let z = state.s
  z = Math.imul(z ^ (z >>> 16), 0x85ebca6b) >>> 0
  z = Math.imul(z ^ (z >>> 13), 0xc2b2ae35) >>> 0
  return ((z ^ (z >>> 16)) >>> 0) / 4294967296
}

export function pickFrameStyle(seed: number): FrameStyle {
  return FRAME_STYLES[avalanche32(seed) % FRAME_STYLES.length]!
}

function buildFrameParams(seed: number): FrameParams {
  const h0 = avalanche32(seed)
  const state = { s: h0 }
  const r0 = splitMixRand(state)
  const r1 = splitMixRand(state)
  const r2 = splitMixRand(state)
  const r3 = splitMixRand(state)
  const r4 = splitMixRand(state)
  const r5 = splitMixRand(state)

  return {
    style: FRAME_STYLES[h0 % FRAME_STYLES.length]!,
    lobes: 3 + Math.floor(r0 * 4),
    crestHeight: 0.22 + r1 * 0.16,
    voluteSize: 0.18 + r2 * 0.18,
    phaseA: r3 * Math.PI * 2,
    phaseB: r4 * Math.PI * 2,
    asymmetry: (r5 - 0.5) * 0.28,
  }
}

function computeFrameReach(
  params: FrameParams,
  theta: number,
  sideS: number,
  isTopBottom: boolean,
  cornerness: number
): number {
  const absS = Math.abs(sideS)
  const midBell = Math.exp(-Math.pow(sideS / 0.3, 2))
  const cornerBell = Math.pow(cornerness, 1.35)

  switch (params.style) {
    case "baroque": {
      const crown =
        (isTopBottom ? params.crestHeight : params.crestHeight * 0.58) * midBell
      const waist = -0.17 * Math.exp(-Math.pow((absS - 0.54) / 0.2, 2))
      const volute = params.voluteSize * cornerBell
      const ripple = 0.05 * Math.sin(theta * params.lobes * 2 + params.phaseA)
      return clamp(0.56 + crown + waist + volute + ripple, 0.38, 0.94)
    }
    case "scalloped": {
      const scallop = Math.abs(Math.sin(sideS * Math.PI * params.lobes))
      const rosette = params.voluteSize * 0.85 * cornerBell
      return clamp(0.44 + 0.34 * scallop + rosette, 0.38, 0.94)
    }
    case "rococo": {
      const wave =
        0.22 * Math.sin(2 * theta + params.phaseA) +
        0.15 * Math.sin(3 * theta + params.phaseB) +
        0.11 * Math.sin(5 * theta - params.phaseA * 0.7) +
        params.asymmetry * 0.25 * Math.cos(2 * theta - params.phaseB)
      return clamp(0.65 + wave, 0.38, 0.94)
    }
    case "cartouche": {
      const cornerEar =
        absS > 0.64
          ? smoothstep(0.64, 0.9, absS) * (0.28 + params.voluteSize * 0.48)
          : 0
      const clasp =
        absS < 0.28
          ? smoothstep(0.28, 0.04, absS) * (0.24 + params.crestHeight * 0.45)
          : 0
      const railBead = 0.04 * Math.cos(sideS * Math.PI * 3)
      return clamp(0.4 + cornerEar + clasp + railBead, 0.38, 0.94)
    }
    case "arabesque": {
      const wave =
        0.14 * Math.sin(theta * (params.lobes + 2) + params.phaseA) +
        0.09 * Math.cos(theta * (params.lobes * 2) + params.phaseB) +
        0.11 * cornerBell
      return clamp(0.65 + wave, 0.38, 0.94)
    }
    case "ogee": {
      const finialMid =
        Math.pow(Math.max(0, 1 - absS * 2.1), 1.7) *
        (0.28 + params.crestHeight * 0.35)
      const finialCorner =
        Math.pow(cornerness, 1.7) * (0.22 + params.voluteSize * 0.45)
      const cove = -0.22 * Math.sin(absS * Math.PI)
      return clamp(0.58 + finialMid + finialCorner + cove, 0.38, 0.94)
    }
  }
}

function getMaskContext(
  w: number,
  h: number
): { canvas: HTMLCanvasElement; ctx: CanvasRenderingContext2D } | null {
  if (typeof document === "undefined") return null
  if (!maskCanvas) {
    maskCanvas = document.createElement("canvas")
    maskCanvas.width = w
    maskCanvas.height = h
    maskCtx = maskCanvas.getContext("2d")
  } else {
    maskCanvas.width = w
    maskCanvas.height = h
  }
  if (!maskCtx) return null
  return { canvas: maskCanvas, ctx: maskCtx }
}

export function buildPixelEdgeMaskDataUrl(
  width: number,
  height: number,
  seed: number,
  variant: DissolveVariant
): string {
  if (typeof document === "undefined" || width < 16 || height < 16) {
    return ""
  }

  const w = Math.round(width)
  const h = Math.round(height)
  const normalizedSeed = seed >>> 0
  const cacheKey = `${w}x${h}:${normalizedSeed}:${variant}`

  const cached = maskCache.get(cacheKey)
  if (cached !== undefined) {
    return cached
  }

  const surface = getMaskContext(w, h)
  if (!surface) return ""

  const { canvas, ctx } = surface
  const cell = variant === "sky" ? 8 : 9
  const rect = getInnerRectBounds(w, h, variant)
  const innerW = Math.max(1, rect.right - rect.left)
  const innerH = Math.max(1, rect.bottom - rect.top)
  const centerX = (rect.left + rect.right) * 0.5
  const centerY = (rect.top + rect.bottom) * 0.5
  const params = buildFrameParams(normalizedSeed)

  ctx.clearRect(0, 0, w, h)
  ctx.imageSmoothingEnabled = false
  ctx.fillStyle = "#000000"
  ctx.fillRect(rect.left, rect.top, innerW, innerH)

  const cols = Math.ceil(w / cell)
  const rows = Math.ceil(h / cell)

  for (let gy = 0; gy < rows; gy++) {
    const y = gy * cell
    if (y < 2 || y + cell > h - 2) continue
    const py = y + cell * 0.5
    const bayerRow = BAYER_4X4[gy & 3]!

    for (let gx = 0; gx < cols; gx++) {
      const x = gx * cell
      if (x < 2 || x + cell > w - 2) continue
      if (
        x >= rect.left &&
        x + cell <= rect.right &&
        y >= rect.top &&
        y + cell <= rect.bottom
      ) {
        continue
      }

      const px = x + cell * 0.5
      const dx = px < rect.left ? rect.left - px : px > rect.right ? px - rect.right : 0
      const dy = py < rect.top ? rect.top - py : py > rect.bottom ? py - rect.bottom : 0
      if (dx === 0 && dy === 0) continue

      const marginX = Math.max(1, px < rect.left ? rect.left : w - rect.right)
      const marginY = Math.max(1, py < rect.top ? rect.top : h - rect.bottom)
      const ux = dx / marginX
      const uy = dy / marginY
      const u = Math.hypot(ux, uy)

      const isTopBottom = uy >= ux
      const sideS = isTopBottom
        ? clamp((px - centerX) / (innerW * 0.5), -1, 1)
        : clamp((py - centerY) / (innerH * 0.5), -1, 1)
      const cornerness =
        ux > 0 && uy > 0 ? clamp01((2 * Math.min(ux, uy)) / (ux + uy)) : 0
      const theta = Math.atan2(py - centerY, px - centerX)

      const reach = computeFrameReach(
        params,
        theta,
        sideS,
        isTopBottom,
        cornerness
      )
      const t = u / reach
      if (t >= 1.0) continue

      const threshold = ((bayerRow[gx & 3] ?? 0) + 0.5) / 16
      if (1 - t > threshold) {
        ctx.fillRect(x, y, cell, cell)
      }
    }
  }

  const url = canvas.toDataURL("image/png")
  if (maskCache.size >= MAX_CACHE_ENTRIES) {
    const oldest = maskCache.keys().next().value
    if (oldest !== undefined) {
      maskCache.delete(oldest)
    }
  }
  maskCache.set(cacheKey, url)
  return url
}
