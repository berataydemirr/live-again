import { media, type GenImage, type Memory } from "@/lib/api/client"
import { hashSeed } from "@/lib/sky/dom"
import type {
  SkyBounds,
  SkyCluster,
  SkyEdge,
  SkyGraph,
  SkyNode,
} from "@/lib/sky/types"

const CARD_W = 300
const CARD_H = 225
const IMG_W = 340
const IMG_H = 255
const FILM_W = 440
const FILM_H = 330
const VIDEO_W = 180
const VIDEO_H = 135

const GROUP_R = 260
const GROUP_GAP = 920
const ROW_BELOW = 340
const CHILD_GAP = 310
const CLUSTER_GAP = 3400

function makeEdge(from: string, to: string, kind: SkyEdge["kind"]): SkyEdge {
  const id = `${from}->${to}`
  const seed = hashSeed(id)
  return {
    id,
    from,
    to,
    kind,
    sag: 38 + (seed % 58),
    seed,
  }
}

export function buildSky(
  memories: Memory[],
  activeMemoryId: string | undefined,
  gathered: Set<string>,
  ghostMoment: number | null
): SkyGraph {
  const open = memories
    .filter((m) => !gathered.has(m.id))
    .sort((a, b) => a.created_at.localeCompare(b.created_at))

  const nodes: SkyNode[] = []
  const edges: SkyEdge[] = []
  const clusters: SkyCluster[] = []
  const nodeById = new Map<string, SkyNode>()

  const pushNode = (node: SkyNode) => {
    nodes.push(node)
    nodeById.set(node.id, node)
  }

  let prevLastAnchorId: string | null = null

  open.forEach((m, clusterIndex) => {
    const cx = clusterIndex * CLUSTER_GAP
    const cy = 0
    const cardId = `card:${m.id}`

    const cardSublabel = m.card
      ? [m.card.era_label, m.card.place].filter(Boolean).join(" · ") ||
        "Sahne hazır"
      : m.inputs.length > 0
        ? `${m.inputs.length} girdi · Sahne bekleniyor`
        : "Henüz girdi yok"

    pushNode({
      id: cardId,
      kind: "card",
      memoryId: m.id,
      x: cx,
      y: cy,
      w: CARD_W,
      h: CARD_H,
      seed: hashSeed(cardId),
      label: m.card?.title || m.title || "Yeni anı",
      sublabel: cardSublabel,
      hasCard: !!m.card,
    })

    if (prevLastAnchorId) {
      edges.push(makeEdge(prevLastAnchorId, cardId, "cluster"))
    }

    const momentMaxFromImages = m.images.reduce(
      (max, img) => Math.max(max, img.moment + 1),
      0
    )
    const momentCount = Math.max(
      m.card?.moments?.length ?? 0,
      momentMaxFromImages,
      1
    )

    const anchors: string[] = []

    for (let g = 0; g < momentCount; g++) {
      const gx = cx + (g - (momentCount - 1) / 2) * GROUP_GAP
      const gy = cy + ROW_BELOW + GROUP_R
      const momentImgs = m.images.filter((i) => i.moment === g)
      const selectedId = m.selected?.[g] ?? m.selected?.[String(g)]

      const latestRoundId =
        [...momentImgs].reverse().find((i) => i.kind === "refine" && i.round_id)
          ?.round_id ?? ""
      const latestSiblings = latestRoundId
        ? momentImgs.filter(
            (i) => i.kind === "refine" && i.round_id === latestRoundId
          )
        : []
      const pendingChoiceIds = new Set(
        latestSiblings.length >= 2 &&
          !latestSiblings.some((s) => s.id === selectedId)
          ? latestSiblings.map((s) => s.id)
          : []
      )

      const drafts = momentImgs.filter((i) => i.kind === "draft")
      const anchorImg = drafts[0] ?? momentImgs[0]

      if (anchorImg) {
        const anchorId = `img:${anchorImg.id}`
        anchors.push(anchorId)
        const ax = gx
        const ay = gy - GROUP_R * 0.55

        pushNode({
          id: anchorId,
          kind: "image",
          memoryId: m.id,
          x: ax,
          y: ay,
          w: IMG_W,
          h: IMG_H,
          seed: hashSeed(anchorId),
          label: `${g + 1}. an · taslak`,
          src: media(anchorImg.url),
          moment: g,
          imageId: anchorImg.id,
          selected: selectedId === anchorImg.id,
          pendingChoice: pendingChoiceIds.has(anchorImg.id),
          branchLabel: anchorImg.branch_label,
          feedback: anchorImg.feedback,
        })
        edges.push(makeEdge(cardId, anchorId, "card"))

        const otherDrafts = drafts.filter((d) => d.id !== anchorImg.id)
        otherDrafts.forEach((d, k) => {
          const theta =
            ((180 - ((k + 1) * 180) / (otherDrafts.length + 1)) * Math.PI) / 180
          const dx = gx + Math.cos(theta) * GROUP_R
          const dy = gy + Math.sin(theta) * GROUP_R * 0.85
          const dId = `img:${d.id}`
          pushNode({
            id: dId,
            kind: "image",
            memoryId: m.id,
            x: dx,
            y: dy,
            w: IMG_W,
            h: IMG_H,
            seed: hashSeed(dId),
            label: `${g + 1}. an · taslak`,
            src: media(d.url),
            moment: g,
            imageId: d.id,
            selected: selectedId === d.id,
            pendingChoice: pendingChoiceIds.has(d.id),
            branchLabel: d.branch_label,
            feedback: d.feedback,
          })
          edges.push(makeEdge(anchorId, dId, "draft"))
        })

        // Düzeltme ağacı: parent_id üzerinden özyinelemeli yerleştirme
        const imgIdSet = new Set(momentImgs.map((i) => i.id))
        const childrenByParent = new Map<string, GenImage[]>()
        for (const img of momentImgs) {
          if (img.id === anchorImg.id) continue
          if (otherDrafts.some((d) => d.id === img.id)) continue
          const parentKey =
            img.parent_id && imgIdSet.has(img.parent_id)
              ? img.parent_id
              : anchorImg.id
          const list = childrenByParent.get(parentKey) ?? []
          list.push(img)
          childrenByParent.set(parentKey, list)
        }

        const placeRefinements = (
          parentImgId: string,
          px: number,
          py: number
        ) => {
          const kids = childrenByParent.get(parentImgId) ?? []
          kids.forEach((child, j) => {
            const cxChild = px + (j - (kids.length - 1) / 2) * CHILD_GAP
            const cyChild = py + CHILD_GAP
            const cId = `img:${child.id}`
            pushNode({
              id: cId,
              kind: "image",
              memoryId: m.id,
              x: cxChild,
              y: cyChild,
              w: IMG_W,
              h: IMG_H,
              seed: hashSeed(cId),
              label: child.branch_label || `${g + 1}. an · düzeltme`,
              src: media(child.url),
              moment: g,
              imageId: child.id,
              selected: selectedId === child.id,
              pendingChoice: pendingChoiceIds.has(child.id),
              branchLabel: child.branch_label,
              feedback: child.feedback,
            })
            edges.push(makeEdge(`img:${parentImgId}`, cId, "refine"))
            placeRefinements(child.id, cxChild, cyChild)
          })
        }

        for (const d of [anchorImg, ...otherDrafts]) {
          const dNode = nodeById.get(`img:${d.id}`)
          if (dNode) {
            placeRefinements(d.id, dNode.x, dNode.y)
          }
        }
      } else if (
        m.id === activeMemoryId &&
        m.jobs?.taslak?.status === "running" &&
        ghostMoment === g
      ) {
        for (let k = 0; k < 4; k++) {
          const theta = ((180 - ((k + 1) * 180) / 5) * Math.PI) / 180
          const gxPos = gx + Math.cos(theta) * (GROUP_R * 0.85)
          const gyPos = gy + Math.sin(theta) * (GROUP_R * 0.65)
          const ghostId = `ghost:${m.id}:${g}:${k}`
          pushNode({
            id: ghostId,
            kind: "ghost",
            memoryId: m.id,
            x: gxPos,
            y: gyPos,
            w: IMG_W * 0.85,
            h: IMG_H * 0.85,
            seed: hashSeed(ghostId),
            label: "Taslak üretiliyor…",
            moment: g,
          })
          edges.push(makeEdge(cardId, ghostId, "card"))
        }
      } else if (m.card) {
        const ghostId = `ghost:${m.id}:${g}:empty`
        pushNode({
          id: ghostId,
          kind: "ghost",
          memoryId: m.id,
          x: gx,
          y: gy - 80,
          w: IMG_W * 0.82,
          h: IMG_H * 0.82,
          seed: hashSeed(ghostId),
          label: `${g + 1}. an · Taslak yok`,
          sublabel: "Üretmek için tıkla",
          moment: g,
        })
        edges.push(makeEdge(cardId, ghostId, "card"))
      }
    }

    for (let i = 0; i < anchors.length - 1; i++) {
      edges.push(makeEdge(anchors[i]!, anchors[i + 1]!, "anchor"))
    }

    // Video klipleri: üst görselin sağ üstünde
    m.videos.forEach((v, idx) => {
      const parent = nodeById.get(`img:${v.image_id}`) ?? nodeById.get(cardId)
      if (!parent) return
      const vId = `video:${v.id}`
      const vx = parent.x + 240 + (idx % 2) * 70
      const vy = parent.y - 155 - Math.floor(idx / 2) * 90
      pushNode({
        id: vId,
        kind: "video",
        memoryId: m.id,
        x: vx,
        y: vy,
        w: VIDEO_W,
        h: VIDEO_H,
        seed: hashSeed(vId),
        label: "Canlı klip",
        src: media(v.url),
        videoId: v.id,
        imageId: v.image_id,
      })
      edges.push(makeEdge(parent.id, vId, "video"))
    })

    // Final anı filmi
    if (m.film?.url) {
      const filmId = `film:${m.id}`
      pushNode({
        id: filmId,
        kind: "film",
        memoryId: m.id,
        x: cx,
        y: cy - 430,
        w: FILM_W,
        h: FILM_H,
        seed: hashSeed(filmId),
        label: "Anı filmi",
        sublabel: m.title,
        src: media(m.film.url),
      })
      edges.push(makeEdge(cardId, filmId, "film"))
    }

    const clusterNodes = nodes.filter((n) => n.memoryId === m.id)
    const bounds: SkyBounds = clusterNodes.reduce(
      (acc, n) => ({
        minX: Math.min(acc.minX, n.x - n.w / 2),
        minY: Math.min(acc.minY, n.y - n.h / 2),
        maxX: Math.max(acc.maxX, n.x + n.w / 2),
        maxY: Math.max(acc.maxY, n.y + n.h / 2),
      }),
      {
        minX: cx - CARD_W / 2,
        minY: cy - CARD_H / 2,
        maxX: cx + CARD_W / 2,
        maxY: cy + CARD_H / 2,
      }
    )

    clusters.push({
      memoryId: m.id,
      title: m.card?.title || m.title || "Yeni anı",
      x: cx,
      y: cy,
      bounds,
      imageCount: m.images.length,
      hasFilm: !!m.film?.url,
    })

    prevLastAnchorId = anchors[anchors.length - 1] ?? cardId
  })

  return { nodes, edges, clusters }
}
