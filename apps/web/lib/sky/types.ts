export type SkyNodeKind = "card" | "image" | "video" | "film" | "ghost"

export type SkyNode = {
  id: string
  kind: SkyNodeKind
  memoryId: string
  x: number
  y: number
  w: number
  h: number
  seed: number
  label: string
  sublabel?: string
  src?: string
  moment?: number
  imageId?: string
  videoId?: string
  selected?: boolean
  pendingChoice?: boolean
  branchLabel?: string
  feedback?: string
  hasCard?: boolean
}

export type SkyEdgeKind =
  | "card"
  | "anchor"
  | "draft"
  | "refine"
  | "video"
  | "film"
  | "cluster"

export type SkyEdge = {
  id: string
  from: string
  to: string
  kind: SkyEdgeKind
  sag: number
  seed: number
}

export type SkyBounds = {
  minX: number
  minY: number
  maxX: number
  maxY: number
}

export type SkyCluster = {
  memoryId: string
  title: string
  x: number
  y: number
  bounds: SkyBounds
  imageCount: number
  hasFilm: boolean
}

export type Camera = {
  x: number
  y: number
  scale: number
}

export type SkyGraph = {
  nodes: SkyNode[]
  edges: SkyEdge[]
  clusters: SkyCluster[]
}
