"use client"

/**
 * Cue Foundations · Fisheye Chromatic Card Grid
 * ────────────────────────────────────────────
 * An infinitely wrapping draggable 5×5 grid of image cards rendered in Three.js with a custom shader that bulges edges and splits RGB channels.
 *
 * Original Cue ID: cue059
 * Category: 3D & WebGL
 * ────────────────────────────────────────────
 */

import React, { useEffect, useRef } from "react"
import * as THREE from "three"
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js"
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js"
import { ShaderPass } from "three/examples/jsm/postprocessing/ShaderPass.js"

import { cn } from "@workspace/ui/lib/utils"

export const DEFAULT_IMAGES: string[] = []

export interface EdgeDistortionGalleryProps {
  images?: string[]
  /** Optional CORS proxy prefix for external hosts; never applied to local/API URLs */
  corsProxy?: string
  /** Background CSS color for the WebGL canvas */
  bg?: string
  /** Grid rows/cols (default 5×5) */
  gridSize?: number
  /** Idle drift velocity (world units/frame) */
  drift?: [number, number]
  /** Optional callback fired when a card is tapped/clicked without dragging */
  onCardClick?: (index: number, src: string) => void
  /** Show 'Sentetik anı' badge & interaction hint overlay */
  showSyntheticBadge?: boolean
  /** Optional message shown when images array is explicitly empty */
  emptyMessage?: string
  /** Görsellerin arasına "+" düzenleme kartı ekler; tıklanınca onEditClick çağrılır */
  editCardLabel?: string
  onEditClick?: () => void
  className?: string
}

const EDGE_DISTORTION_SHADER = {
  uniforms: { tDiffuse: { value: null } },
  vertexShader: `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: `
    uniform sampler2D tDiffuse;
    varying vec2 vUv;
    void main() {
      vec2 uv  = vUv;
      vec2 pos = uv * 2.0 - 1.0;
      float r  = max(abs(pos.x), abs(pos.y));
      float edgeStrength = smoothstep(0.75, 1.05, r);
      float k = 0.3 * edgeStrength;
      vec2 distortedPos = pos / (1.0 + k * r * r);
      vec2 warpUv = distortedPos * 0.5 + 0.5;
      float offsetAmount = edgeStrength * 0.008;
      vec2 offset = length(pos) > 0.0001 ? normalize(pos) * offsetAmount : vec2(0.0);
      float red   = texture2D(tDiffuse, warpUv + offset).r;
      float green = texture2D(tDiffuse, warpUv).g;
      float blue  = texture2D(tDiffuse, warpUv - offset).b;
      gl_FragColor = vec4(red, green, blue, 1.0);
    }
  `,
}

function isLocalOrDirectUrl(url: string): boolean {
  return (
    url.startsWith("/") ||
    url.startsWith("data:") ||
    url.startsWith("blob:") ||
    /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(?::|\/|$)/i.test(url)
  )
}

function resolveTextureUrl(url: string, corsProxy: string): string {
  if (!corsProxy || isLocalOrDirectUrl(url)) return url
  return corsProxy + encodeURIComponent(url)
}

function createRoundedAlphaMask(
  w = 600,
  h = 750,
  radius = 40
): THREE.CanvasTexture {
  const canvas = document.createElement("canvas")
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext("2d")!
  ctx.fillStyle = "#000"
  ctx.fillRect(0, 0, w, h)
  ctx.fillStyle = "#fff"
  ctx.beginPath()
  if (typeof ctx.roundRect === "function") {
    ctx.roundRect(0, 0, w, h, radius)
  } else {
    ctx.rect(0, 0, w, h)
  }
  ctx.fill()
  return new THREE.CanvasTexture(canvas)
}

const EDIT_CARD = "__edit__"
const EDIT_CARD_IMAGE = "/cards/add-card.webp"
const EDIT_CARD_IMAGE_ASPECT = 1432 / 2000

/** "+" işaretli düzenleme kartı dokusu (görsellerle aynı oranda, yumuşak renk). */
function createEditCardTexture(label: string): THREE.CanvasTexture {
  const w = 600
  const h = 750
  const canvas = document.createElement("canvas")
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext("2d")!
  const grad = ctx.createLinearGradient(0, 0, w, h)
  grad.addColorStop(0, "#fbf8ff")
  grad.addColorStop(1, "#ece4f7")
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, w, h)
  ctx.strokeStyle = "rgba(43, 45, 99, 0.25)"
  ctx.lineWidth = 6
  ctx.setLineDash([22, 16])
  ctx.strokeRect(36, 36, w - 72, h - 72)
  ctx.setLineDash([])
  ctx.fillStyle = "#2b2d63"
  ctx.beginPath()
  ctx.arc(w / 2, h / 2 - 50, 110, 0, Math.PI * 2)
  ctx.fill()
  ctx.strokeStyle = "#ffffff"
  ctx.lineWidth = 22
  ctx.lineCap = "round"
  ctx.beginPath()
  ctx.moveTo(w / 2 - 52, h / 2 - 50)
  ctx.lineTo(w / 2 + 52, h / 2 - 50)
  ctx.moveTo(w / 2, h / 2 - 102)
  ctx.lineTo(w / 2, h / 2 + 2)
  ctx.stroke()
  ctx.fillStyle = "#2b2d63"
  ctx.font = "600 52px Inter, system-ui, sans-serif"
  ctx.textAlign = "center"
  ctx.fillText(label, w / 2, h / 2 + 150)
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

export default function EdgeDistortionGallery({
  images = DEFAULT_IMAGES,
  corsProxy = "",
  bg = "#f7f4fb",
  gridSize = 5,
  drift = [1.0, -0.5],
  onCardClick,
  showSyntheticBadge = false,
  emptyMessage,
  editCardLabel = "Düzenle",
  onEditClick,
  className,
}: EdgeDistortionGalleryProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const rafRef = useRef<number | null>(null)
  const onCardClickRef = useRef(onCardClick)
  const onEditClickRef = useRef(onEditClick)
  const hasEditCard = Boolean(onEditClick)

  useEffect(() => {
    onCardClickRef.current = onCardClick
    onEditClickRef.current = onEditClick
  }, [onCardClick, onEditClick])

  const driftXProp = drift[0]
  const driftYProp = drift[1]

  useEffect(() => {
    if (!containerRef.current) return
    const mount = containerRef.current

    const getWidth = () => mount.clientWidth || window.innerWidth
    const getHeight = () => mount.clientHeight || window.innerHeight

    // ── Scene / camera / renderer ──
    const scene = new THREE.Scene()
    scene.background = new THREE.Color(bg)

    const frustumSize = 2000
    const aspect = getWidth() / Math.max(1, getHeight())
    const camera = new THREE.OrthographicCamera(
      (frustumSize * aspect) / -2,
      (frustumSize * aspect) / 2,
      frustumSize / 2,
      frustumSize / -2,
      -1000,
      1000
    )
    camera.position.z = 100

    const renderer = new THREE.WebGLRenderer({ antialias: false })
    renderer.setSize(getWidth(), getHeight())
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    mount.appendChild(renderer.domElement)

    // ── Alpha mask + grid ──
    const alphaMap = createRoundedAlphaMask(600, 750, 40)
    const loader = new THREE.TextureLoader()
    loader.crossOrigin = "anonymous"
    const cardGeometry = new THREE.PlaneGeometry(600, 750)
    const cards: THREE.Mesh[] = []

    // Düzenleme kartı görsel dizisinin sonuna eklenir; ızgara döngüsel dolduğu için
    // kartların arasında düzenli aralıklarla görünür.
    const slots = hasEditCard ? [...images, EDIT_CARD] : images
    let editTexture: THREE.Texture | null = null
    if (hasEditCard) {
      // Ekleme kartı görseli; yüklenemezse çizilmiş "+" kart kullanılır
      editTexture = loader.load(EDIT_CARD_IMAGE, undefined, undefined, () => {
        const fallback = createEditCardTexture(editCardLabel)
        cards.forEach((card) => {
          if ((card.userData as { src?: string }).src !== EDIT_CARD) return
          const mat = card.material as THREE.MeshBasicMaterial
          mat.map = fallback
          mat.needsUpdate = true
        })
      })
      editTexture.colorSpace = THREE.SRGBColorSpace
      // Görsel, kart oranından (600x750) biraz daha uzun: dikeyde ortadan kırpılır
      const cropY = EDIT_CARD_IMAGE_ASPECT / (600 / 750)
      editTexture.repeat.set(1, cropY)
      editTexture.offset.set(0, (1 - cropY) / 2)
    }

    if (slots.length > 0) {
      for (let i = 0; i < gridSize; i++) {
        for (let j = 0; j < gridSize; j++) {
          const idx = (i * gridSize + j) % slots.length
          const rawSrc = slots[idx]!
          if (rawSrc === EDIT_CARD && editTexture) {
            const editMaterial = new THREE.MeshBasicMaterial({
              alphaMap,
              transparent: true,
              alphaTest: 0.1,
              map: editTexture,
            })
            const editCard = new THREE.Mesh(cardGeometry, editMaterial)
            editCard.userData = { index: -1, src: EDIT_CARD }
            const c = (gridSize - 1) / 2
            editCard.position.x = (i - c) * 800
            editCard.position.y = (j - c) * -950
            scene.add(editCard)
            cards.push(editCard)
            continue
          }
          const resolvedUrl = resolveTextureUrl(rawSrc, corsProxy)

          const material = new THREE.MeshBasicMaterial({
            alphaMap,
            transparent: true,
            alphaTest: 0.1,
          })

          const texture = loader.load(resolvedUrl, undefined, undefined, () => {
            // Yüklenemeyen görselin yerine başka bir fotoğraf koyulmaz (yanıltıcı olur);
            // kart sade, nötr bir renkte kalır.
            material.map = null
            material.color.set("#e9e4f0")
            material.needsUpdate = true
          })
          material.map = texture

          const card = new THREE.Mesh(cardGeometry, material)
          card.userData = { index: idx, src: rawSrc }
          const c = (gridSize - 1) / 2
          card.position.x = (i - c) * 800
          card.position.y = (j - c) * -950
          scene.add(card)
          cards.push(card)
        }
      }
    }

    // ── Post-processing ──
    const composer = new EffectComposer(renderer)
    composer.addPass(new RenderPass(scene, camera))
    const distortionPass = new ShaderPass(EDGE_DISTORTION_SHADER)
    distortionPass.renderToScreen = true
    composer.addPass(distortionPass)

    // ── Interaction state ──
    const raycaster = new THREE.Raycaster()
    const pointerNdc = new THREE.Vector2()
    let isDragging = false
    let moved = false
    let downStart = { x: 0, y: 0 }
    let prev = { x: 0, y: 0 }
    let driftX = driftXProp
    let driftY = driftYProp
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
      driftX = 0
      driftY = 0
    }

    const pickCard = (clientX: number, clientY: number) => {
      const rect = mount.getBoundingClientRect()
      if (!rect.width || !rect.height) return null
      const px = ((clientX - rect.left) / rect.width) * 2 - 1
      const py = -((clientY - rect.top) / rect.height) * 2 + 1
      // Ekrandaki nokta, kenar kırılması shader'ında sahnenin başka bir noktasını gösterir;
      // tıklama da aynı dönüşümle doğru karta denk gelir.
      const r = Math.max(Math.abs(px), Math.abs(py))
      const t = Math.min(1, Math.max(0, (r - 0.75) / 0.3))
      const k = 0.3 * t * t * (3 - 2 * t)
      const scale = 1 / (1 + k * r * r)
      pointerNdc.set(px * scale, py * scale)
      raycaster.setFromCamera(pointerNdc, camera)
      const hits = raycaster.intersectObjects(cards, false)
      return hits[0]?.object ?? null
    }

    const onDown = (x: number, y: number) => {
      isDragging = true
      moved = false
      downStart = { x, y }
      prev = { x, y }
      mount.style.cursor = "grabbing"
    }

    const onMove = (x: number, y: number) => {
      if (!isDragging) return
      const dx = x - prev.x
      const dy = y - prev.y
      if (Math.hypot(x - downStart.x, y - downStart.y) > 6) {
        moved = true
      }
      const panSpeed = (frustumSize / Math.max(1, getHeight())) * 1.5
      camera.position.x -= dx * panSpeed
      camera.position.y += dy * panSpeed
      prev = { x, y }
    }

    const onUp = (x?: number, y?: number) => {
      if (!isDragging) return
      const wasClick = !moved
      isDragging = false
      mount.style.cursor = "grab"
      if (
        wasClick &&
        onCardClickRef.current &&
        typeof x === "number" &&
        typeof y === "number"
      ) {
        const hit = pickCard(x, y)
        if (hit) {
          const { index, src } = hit.userData as { index: number; src: string }
          if (src === EDIT_CARD) onEditClickRef.current?.()
          else onCardClickRef.current(index, src)
        }
      }
    }

    const md = (e: MouseEvent) => {
      if (e.button !== 0) return
      onDown(e.clientX, e.clientY)
    }
    const mm = (e: MouseEvent) => onMove(e.clientX, e.clientY)
    const mu = (e: MouseEvent) => onUp(e.clientX, e.clientY)
    const ml = () => onUp()

    const ts = (e: TouchEvent) => {
      const t = e.touches[0]
      if (t) onDown(t.clientX, t.clientY)
    }
    const tm = (e: TouchEvent) => {
      const t = e.touches[0]
      if (t) onMove(t.clientX, t.clientY)
    }
    const te = (e: TouchEvent) => {
      const t = e.changedTouches[0]
      onUp(t?.clientX, t?.clientY)
    }

    mount.addEventListener("mousedown", md)
    window.addEventListener("mousemove", mm)
    window.addEventListener("mouseup", mu)
    window.addEventListener("mouseleave", ml)
    mount.addEventListener("touchstart", ts, { passive: true })
    window.addEventListener("touchmove", tm, { passive: true })
    window.addEventListener("touchend", te)

    // ── Animate + infinite wrap ──
    const thresholdX = 800 * (gridSize / 2)
    const thresholdY = 950 * (gridSize / 2)

    const animate = () => {
      rafRef.current = requestAnimationFrame(animate)
      if (!isDragging) {
        camera.position.x += driftX
        camera.position.y += driftY
      }
      cards.forEach((card) => {
        if (card.position.x < camera.position.x - thresholdX)
          card.position.x += thresholdX * 2
        if (card.position.x > camera.position.x + thresholdX)
          card.position.x -= thresholdX * 2
        if (card.position.y < camera.position.y - thresholdY)
          card.position.y += thresholdY * 2
        if (card.position.y > camera.position.y + thresholdY)
          card.position.y -= thresholdY * 2
      })
      composer.render()
    }
    animate()

    // ── Resize ──
    const onResize = () => {
      const w = getWidth()
      const h = Math.max(1, getHeight())
      const a = w / h
      camera.left = (frustumSize * a) / -2
      camera.right = (frustumSize * a) / 2
      camera.top = frustumSize / 2
      camera.bottom = -frustumSize / 2
      camera.updateProjectionMatrix()
      renderer.setSize(w, h)
      composer.setSize(w, h)
    }
    window.addEventListener("resize", onResize)

    // ── Cleanup on unmount ──
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current)
      mount.removeEventListener("mousedown", md)
      window.removeEventListener("mousemove", mm)
      window.removeEventListener("mouseup", mu)
      window.removeEventListener("mouseleave", ml)
      mount.removeEventListener("touchstart", ts)
      window.removeEventListener("touchmove", tm)
      window.removeEventListener("touchend", te)
      window.removeEventListener("resize", onResize)
      cards.forEach((c) => {
        const mat = c.material as THREE.MeshBasicMaterial
        mat.map?.dispose()
        mat.dispose()
      })
      cardGeometry.dispose()
      alphaMap.dispose()
      distortionPass.material.dispose()
      composer.renderTarget1.dispose()
      composer.renderTarget2.dispose()
      editTexture?.dispose()
      renderer.dispose()
      if (renderer.domElement.parentNode) {
        renderer.domElement.parentNode.removeChild(renderer.domElement)
      }
    }
  }, [
    images,
    corsProxy,
    bg,
    gridSize,
    driftXProp,
    driftYProp,
    hasEditCard,
    editCardLabel,
  ])

  return (
    <div className={cn("fixed inset-0 overflow-hidden", className)}>
      <div
        ref={containerRef}
        className="h-full w-full cursor-grab overflow-hidden"
        aria-label="Rüyamsı anı kartları galerisi"
      />
      {images.length === 0 && emptyMessage && (
        <div className="pointer-events-none fixed inset-0 z-10 flex items-center justify-center px-6">
          <div className="rounded-full bg-white/80 px-5 py-2.5 text-xs font-medium text-muted-foreground shadow-xs backdrop-blur-md">
            {emptyMessage}
          </div>
        </div>
      )}
      {images.length > 0 && showSyntheticBadge && (
        <div className="pointer-events-none fixed bottom-4 left-4 z-10 flex items-center gap-2 rounded-full bg-white/80 px-3 py-1 text-[11px] text-foreground/85 shadow-2xs backdrop-blur-sm">
          <span className="font-medium">Sentetik anı</span>
          <span className="hidden text-muted-foreground md:inline">
            · Sürükleyerek gezinin · Büyütmek için karta tıklayın
          </span>
        </div>
      )}
    </div>
  )
}
