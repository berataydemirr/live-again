"use client"

import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react"
import {
  IconCloudDownload,
  IconLayoutSidebarRight,
  IconLogout,
  IconShieldLock,
  IconVolume,
  IconVolumeOff,
  IconX,
} from "@tabler/icons-react"

import { MemoriesPanel } from "@/components/panels/memories-panel"
import { NewMemoryPanel } from "@/components/panels/new-memory-panel"
import { EMPTY_PERSON } from "@/components/panels/person-form"
import { TransparencyPanel } from "@/components/panels/transparency-panel"
import {
  WorkspacePanel,
  type WorkspaceTab,
} from "@/components/panels/workspace-panel"
import { AuthScreen } from "@/components/sky/auth-screen"
import { Home } from "@/components/sky/home"
import { Horizon } from "@/components/sky/horizon"
import { type PieAction } from "@/components/sky/pie-menu"
import { SkyBackground } from "@/components/sky/sky-background"
import { SkyScene } from "@/components/sky/sky-scene"
import { DockThreads, type DockThreadTarget } from "@/components/sky/threads"
import {
  api,
  type AuthStatus,
  getAuthStatus,
  getMe,
  getToken,
  logoutAccount,
  type Config,
  media,
  type Memory,
  onUnauthorized,
  type Person,
  type PersonIn,
  post,
  uploadInterview,
  type UserRead,
} from "@/lib/api/client"
import { frameBounds, framePoint, zoomAt } from "@/lib/sky/camera"
import { isTypingTarget } from "@/lib/sky/dom"
import { buildSky } from "@/lib/sky/layout"
import type { Camera, SkyEdge, SkyNode } from "@/lib/sky/types"
import { Badge } from "@workspace/ui/components/badge"
import { Button } from "@workspace/ui/components/button"

type ViewMode = "home" | "sky"
type PanelKind = "new" | "memories" | "transparency" | "workspace" | null
type AuthState = "loading" | "guest" | "ready"

export default function Page() {
  const [authState, setAuthState] = useState<AuthState>("loading")
  const [user, setUser] = useState<UserRead | null>(null)
  const [authStatus, setAuthStatus] = useState<AuthStatus | null>(null)
  const [authNotice, setAuthNotice] = useState("")
  const [config, setConfig] = useState<Config>()
  const [persons, setPersons] = useState<Person[]>([])
  const [person, setPerson] = useState<Person>()
  const [form, setForm] = useState<PersonIn>(EMPTY_PERSON)
  const [relText, setRelText] = useState("")
  const [memories, setMemories] = useState<Memory[]>([])
  const [mem, setMem] = useState<Memory>()
  const [error, setError] = useState("")

  const [text, setText] = useState("")
  const [moment, setMoment] = useState(0)
  const [picked, setPicked] = useState<string>()
  const [feedback, setFeedback] = useState("")
  const [selectedRefIds, setSelectedRefIds] = useState<string[]>([])
  const [useRefsInRefine, setUseRefsInRefine] = useState(false)
  const [nodeOffsets, setNodeOffsets] = useState<
    Record<string, { dx: number; dy: number }>
  >({})
  const [previewSrc, setPreviewSrc] = useState<string | null>(null)
  const [ambientMuted, setAmbientMuted] = useState(false)
  const [ambientPlaying, setAmbientPlaying] = useState(false)
  const ambientAudioRef = useRef<HTMLAudioElement | null>(null)
  const personReqRef = useRef(0)
  const lastFittedMemRef = useRef<string | null>(null)

  const [view, setView] = useState<ViewMode>("home")
  const [panel, setPanel] = useState<PanelKind>(null)
  const [workspaceTab, setWorkspaceTab] = useState<WorkspaceTab>("ekle")
  const [focusId, setFocusId] = useState<string | null>(null)
  const [gathered, setGathered] = useState<Set<string>>(() => new Set())
  const [camera, setCamera] = useState<Camera>({ x: 0, y: 0, scale: 1 })
  const [flying, setFlying] = useState(false)
  const [travelEdgeId, setTravelEdgeId] = useState<string | null>(null)

  const heroRef = useRef<HTMLDivElement | null>(null)
  const activeCardRef = useRef<HTMLDivElement | null>(null)
  const horizonRefs = useRef<Record<string, HTMLButtonElement | null>>({})
  const [dockOrigin, setDockOrigin] = useState<{ x: number; y: number } | null>(
    null
  )
  const [dockTargets, setDockTargets] = useState<DockThreadTarget[]>([])

  const lastMemIdRef = useRef<string | undefined>(undefined)
  const seenImageIdsRef = useRef<Set<string>>(new Set())

  const syncMemory = useCallback((updated: Memory) => {
    setMem((current) =>
      !current || current.id === updated.id ? updated : current
    )
    setMemories((prev) =>
      prev.some((m) => m.id === updated.id)
        ? prev.map((m) => (m.id === updated.id ? updated : m))
        : prev
    )
  }, [])

  useEffect(() => {
    if (!mem) {
      lastMemIdRef.current = undefined
      seenImageIdsRef.current = new Set()
      setSelectedRefIds([])
      setUseRefsInRefine(false)
      return
    }
    const imgIds = mem.inputs
      .filter((i) => i.kind === "image" && i.safe_file)
      .map((i) => i.id)

    if (lastMemIdRef.current !== mem.id) {
      lastMemIdRef.current = mem.id
      seenImageIdsRef.current = new Set(imgIds)
      setSelectedRefIds(imgIds)
      setUseRefsInRefine(false)
      return
    }

    const added = imgIds.filter((id) => !seenImageIdsRef.current.has(id))
    seenImageIdsRef.current = new Set(imgIds)
    const validSet = new Set(imgIds)
    setSelectedRefIds((prev) => [
      ...prev.filter((id) => validSet.has(id)),
      ...added,
    ])
  }, [mem])

  const run = async (fn: () => Promise<unknown>) => {
    setError("")
    try {
      await fn()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const resetSessionState = useCallback(() => {
    const audio = ambientAudioRef.current
    if (audio) {
      audio.pause()
      audio.removeAttribute("src")
      audio.load()
    }
    setAmbientPlaying(false)
    setPersons([])
    setPerson(undefined)
    setForm(EMPTY_PERSON)
    setRelText("")
    setMemories([])
    setMem(undefined)
    setGathered(new Set())
    setFocusId(null)
    setView("home")
    setPanel(null)
    setError("")
    if (typeof window !== "undefined") {
      for (const key of Object.keys(localStorage)) {
        if (key.startsWith("ses:")) localStorage.removeItem(key)
      }
    }
  }, [])

  const handleLogout = useCallback(
    async (notice = "") => {
      await logoutAccount()
      resetSessionState()
      setUser(null)
      setAuthNotice(notice)
      setAuthState("guest")
      void getAuthStatus()
        .then(setAuthStatus)
        .catch(() => {})
    },
    [resetSessionState]
  )

  useEffect(() => {
    onUnauthorized(() => {
      resetSessionState()
      setUser(null)
      setAuthNotice("Oturum süresi doldu, lütfen tekrar giriş yapın.")
      setAuthState("guest")
      void getAuthStatus()
        .then(setAuthStatus)
        .catch(() => {})
    })
    return () => onUnauthorized(null)
  }, [resetSessionState])

  useEffect(() => {
    api<Config>("/api/config")
      .then(setConfig)
      .catch(() => setError("API'ye ulaşılamıyor"))
    let cancelled = false
    const bootstrapAuth = async () => {
      try {
        const status = await getAuthStatus()
        if (!cancelled) setAuthStatus(status)
      } catch {
        // Durum alınamazsa çoklu mod varsayılır.
      }
      if (!getToken()) {
        if (!cancelled) setAuthState("guest")
        return
      }
      try {
        const me = await getMe()
        if (!cancelled) {
          setUser(me)
          setAuthState("ready")
        }
      } catch {
        if (!cancelled) setAuthState("guest")
      }
    }
    void bootstrapAuth()
    return () => {
      cancelled = true
    }
  }, [])

  const loadMemories = useCallback(async (pid: string) => {
    const reqId = ++personReqRef.current
    const list = await api<Memory[]>(`/api/memories?person_id=${pid}`)
    if (reqId === personReqRef.current) {
      setMemories(list)
    }
    return list
  }, [])

  const choosePerson = useCallback(
    (p: Person) => {
      setPerson(p)
      setForm(p)
      setRelText(p.relatives.map((r) => `${r.name}=${r.role}`).join("\n"))
      setMem(undefined)
      setMemories([])
      setGathered(new Set())
      setFocusId(null)
      setView("home")
      setPanel(null)
      void loadMemories(p.id)
    },
    [loadMemories]
  )

  useEffect(() => {
    if (authState !== "ready") return
    let cancelled = false
    api<Person[]>("/api/persons")
      .then((list) => {
        if (cancelled) return
        setPersons(list)
        if (list.length === 1 && list[0]) {
          choosePerson(list[0])
        }
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [authState, choosePerson])

  const savePerson = () =>
    run(async () => {
      const body: PersonIn = {
        ...form,
        relatives: relText
          .split("\n")
          .map((l) => l.split("=").map((s) => s.trim()))
          .filter((p) => p.length === 2 && p[0] && p[1])
          .map(([name = "", role = ""]) => ({ name, role })),
      }
      const p = person
        ? await api<Person>(`/api/persons/${person.id}`, {
            method: "PUT",
            body: JSON.stringify(body),
          })
        : await post<Person>("/api/persons", body)
      setPersons(await api<Person[]>("/api/persons"))
      choosePerson(p)
    })

  const refresh = useCallback(async (id: string) => {
    const updated = await api<Memory>(`/api/memories/${id}`)
    setMemories((prev) => prev.map((m) => (m.id === id ? updated : m)))
    setMem((current) => (current?.id === id ? updated : current))
  }, [])

  const running = Object.values(mem?.jobs ?? {}).some(
    (j) => j.status === "running"
  )
  const memId = mem?.id
  useEffect(() => {
    if (!memId || !running) return
    const t = setInterval(() => {
      void refresh(memId).catch(() => {})
    }, 2000)
    return () => clearInterval(t)
  }, [memId, running, refresh])

  const act = (path: string, body?: unknown) =>
    run(async () => {
      const updated = await post<Memory>(
        `/api/memories/${mem!.id}/${path}`,
        body
      )
      syncMemory(updated)
    })

  const upload = (kind: string, file: File) =>
    run(async () => {
      const fd = new FormData()
      fd.append("kind", kind)
      fd.append("file", file)
      const updated = await post<Memory>(
        `/api/memories/${mem!.id}/inputs/file`,
        fd
      )
      syncMemory(updated)
    })

  const baseGraph = useMemo(
    () =>
      buildSky(
        memories,
        mem?.id,
        gathered,
        moment,
        mem?.jobs?.taslak?.status === "running" ? moment : null
      ),
    [memories, mem?.id, mem?.jobs?.taslak?.status, gathered, moment]
  )

  const graph = useMemo(() => {
    if (Object.keys(nodeOffsets).length === 0) return baseGraph
    return {
      ...baseGraph,
      nodes: baseGraph.nodes.map((n) => {
        const off = nodeOffsets[n.id]
        return off ? { ...n, x: n.x + off.dx, y: n.y + off.dy } : n
      }),
    }
  }, [baseGraph, nodeOffsets])

  const rightOffset =
    panel && typeof window !== "undefined" && window.innerWidth >= 768
      ? Math.min(440, window.innerWidth * 0.46)
      : 0

  const fitCluster = useCallback(
    (memoryId?: string) => {
      if (typeof window === "undefined") return
      const target =
        graph.clusters.find((c) => c.memoryId === (memoryId ?? mem?.id)) ??
        graph.clusters[0]
      if (!target) return
      setFlying(true)
      setCamera(
        frameBounds(
          target.bounds,
          window.innerWidth,
          window.innerHeight,
          rightOffset
        )
      )
    },
    [graph.clusters, mem?.id, rightOffset]
  )

  const focusNode = useCallback(
    (node: SkyNode) => {
      if (typeof window === "undefined") return
      setFocusId(node.id)
      const targetMem = memories.find((m) => m.id === node.memoryId)
      if (targetMem && targetMem.id !== mem?.id) {
        setMem(targetMem)
      }
      if (node.moment !== undefined) setMoment(node.moment)
      if (node.imageId) setPicked(node.imageId)

      setFlying(true)
      setCamera(
        framePoint(
          node.x,
          node.y,
          window.innerWidth,
          window.innerHeight,
          1,
          rightOffset
        )
      )

      if (node.kind === "image" || node.kind === "ghost") {
        setWorkspaceTab("gorseller")
        setPanel("workspace")
      } else if (node.kind === "card") {
        setWorkspaceTab("ekle")
        setPanel("workspace")
      } else if (node.kind === "film" || node.kind === "video") {
        setWorkspaceTab("film")
        setPanel("workspace")
      }
    },
    [memories, mem?.id, rightOffset]
  )

  const travelEdge = useCallback(
    (edge: SkyEdge) => {
      const targetId = focusId === edge.to ? edge.from : edge.to
      const target = graph.nodes.find((n) => n.id === targetId)
      if (!target) return
      setTravelEdgeId(edge.id)
      window.setTimeout(() => {
        focusNode(target)
      }, 220)
      window.setTimeout(() => {
        setTravelEdgeId(null)
      }, 650)
    },
    [focusId, graph.nodes, focusNode]
  )

  useLayoutEffect(() => {
    if (view !== "sky") {
      lastFittedMemRef.current = null
      return
    }
    if (
      mem?.id &&
      graph.clusters.length > 0 &&
      !focusId &&
      lastFittedMemRef.current !== mem.id
    ) {
      lastFittedMemRef.current = mem.id
      fitCluster(mem.id)
    }
  }, [view, mem?.id, graph.clusters.length, focusId, fitCluster])

  useEffect(() => {
    if (!flying) return
    const t = window.setTimeout(() => setFlying(false), 950)
    return () => window.clearTimeout(t)
  }, [flying, camera])

  // Klavye seyrüseferi
  useEffect(() => {
    if (view !== "sky") return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey) return
      if (isTypingTarget(e.target)) return

      if (e.key === "Escape") {
        if (previewSrc) {
          setPreviewSrc(null)
        } else if (panel) {
          setPanel(null)
        } else {
          setFocusId(null)
        }
        return
      }
      if (e.key === "Home") {
        e.preventDefault()
        const cardNode = graph.nodes.find(
          (n) => n.kind === "card" && n.memoryId === mem?.id
        )
        if (cardNode) focusNode(cardNode)
        else fitCluster()
        return
      }
      if (e.key === "+" || e.key === "=") {
        e.preventDefault()
        setFlying(false)
        setCamera((c) =>
          zoomAt(c, window.innerWidth / 2, window.innerHeight * 0.45, 1.18)
        )
        return
      }
      if (e.key === "-") {
        e.preventDefault()
        setFlying(false)
        setCamera((c) =>
          zoomAt(c, window.innerWidth / 2, window.innerHeight * 0.45, 0.85)
        )
        return
      }
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        if (graph.nodes.length === 0) return
        e.preventDefault()
        const sorted = [...graph.nodes].sort((a, b) => a.x - b.x || a.y - b.y)
        const idx = sorted.findIndex((n) => n.id === focusId)
        const nextIdx =
          e.key === "ArrowRight"
            ? (idx + 1) % sorted.length
            : (idx - 1 + sorted.length) % sorted.length
        const next = sorted[nextIdx]
        if (next) focusNode(next)
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [
    view,
    panel,
    previewSrc,
    graph.nodes,
    focusId,
    mem?.id,
    focusNode,
    fitCluster,
  ])

  const gatheredMemories = useMemo(
    () => memories.filter((m) => gathered.has(m.id)),
    [memories, gathered]
  )

  useLayoutEffect(() => {
    if (gatheredMemories.length === 0) {
      setDockOrigin(null)
      setDockTargets([])
      return
    }
    const update = () => {
      const originEl = view === "home" ? heroRef.current : activeCardRef.current
      if (!originEl) {
        setDockOrigin(null)
        return
      }
      const or = originEl.getBoundingClientRect()
      setDockOrigin({ x: or.left + or.width / 2, y: or.bottom - 20 })
      const targets: DockThreadTarget[] = []
      for (const gm of gatheredMemories) {
        const el = horizonRefs.current[gm.id]
        if (!el) continue
        const r = el.getBoundingClientRect()
        targets.push({ id: gm.id, x: r.left + r.width / 2, y: r.top + 18 })
      }
      setDockTargets(targets)
    }
    update()
    window.addEventListener("resize", update)
    return () => window.removeEventListener("resize", update)
  }, [view, gatheredMemories, camera, memories])

  const openMemoryInSky = (m: Memory) => {
    setGathered((prev) => {
      const next = new Set(prev)
      next.delete(m.id)
      return next
    })
    setMem(m)
    setNodeOffsets({})
    setMoment(0)
    setPicked(undefined)
    setFocusId(null)
    setView("sky")
    setPanel("workspace")
    setWorkspaceTab(m.images.length > 0 ? "gorseller" : "ekle")
    void run(() => refresh(m.id))
  }

  const gatherMemory = (memoryId: string) => {
    setGathered((prev) => new Set(prev).add(memoryId))
    const remaining = memories.filter(
      (m) => m.id !== memoryId && !gathered.has(m.id)
    )
    setNodeOffsets({})
    setMoment(0)
    setPicked(undefined)
    setFocusId(null)
    if (remaining.length === 0) {
      setView("home")
      setPanel(null)
    } else {
      const next = remaining[0]!
      setMem(next)
      setWorkspaceTab(next.images.length > 0 ? "gorseller" : "ekle")
    }
  }

  const handlePieAction = (action: PieAction) => {
    setPanel(action)
  }

  const runningJobs = Object.entries(mem?.jobs ?? {}).filter(
    ([, j]) => j.status === "running"
  )

  const activeAmbientSound = useMemo(() => {
    if (view !== "sky" || !mem) return undefined
    const momentImgs = (mem.images ?? []).filter((i) => i.moment === moment)
    const selectedId = mem.selected?.[moment] ?? mem.selected?.[String(moment)]
    const activeImgId =
      (picked && momentImgs.some((i) => i.id === picked)
        ? picked
        : undefined) ??
      (selectedId && momentImgs.some((i) => i.id === selectedId)
        ? selectedId
        : undefined)
    const activeImg =
      momentImgs.find((i) => i.id === activeImgId) ??
      momentImgs[momentImgs.length - 1]
    return (
      mem.ambient_sounds?.find((s) => s.id === activeImg?.ambient_id) ??
      mem.ambient_sounds?.[mem.ambient_sounds.length - 1]
    )
  }, [view, mem, moment, picked])

  const activeAmbientId = activeAmbientSound?.id ?? ""
  const activeAmbientUrl = activeAmbientSound?.url ?? ""

  const shouldPlayAmbient =
    view === "sky" &&
    Boolean(activeAmbientId && activeAmbientUrl) &&
    !ambientMuted &&
    !(panel === "workspace" && workspaceTab === "film")

  useEffect(() => {
    const audio = ambientAudioRef.current
    if (!audio) return
    audio.volume = 0.55

    if (!shouldPlayAmbient || !activeAmbientId || !activeAmbientUrl) {
      audio.pause()
      return
    }

    const nextSrc = media(activeAmbientUrl)
    if (audio.dataset.soundId !== activeAmbientId) {
      audio.src = nextSrc
      audio.dataset.soundId = activeAmbientId
      audio.load()
    }

    let cancelled = false
    let unlock: ((e: Event) => void) | null = null
    const onUnlock = (ev: Event) => unlock?.(ev)

    const startPlay = () => {
      void audio
        .play()
        .then(() => {
          if (!cancelled) setAmbientPlaying(true)
        })
        .catch(() => {
          if (cancelled) return
          setAmbientPlaying(false)
          if (!unlock) {
            unlock = (ev: Event) => {
              if (
                ev.target instanceof Element &&
                ev.target.closest("[data-ambient-toggle]")
              ) {
                return
              }
              unlock = null
              window.removeEventListener("pointerdown", onUnlock)
              if (!cancelled) {
                void audio
                  .play()
                  .then(() => {
                    if (!cancelled) setAmbientPlaying(true)
                  })
                  .catch(() => {})
              }
            }
            window.addEventListener("pointerdown", onUnlock)
          }
        })
    }

    startPlay()
    return () => {
      cancelled = true
      unlock = null
      window.removeEventListener("pointerdown", onUnlock)
    }
  }, [shouldPlayAmbient, activeAmbientId, activeAmbientUrl])

  const toggleAmbient = useCallback(() => {
    const audio = ambientAudioRef.current
    if (!audio || !activeAmbientId || !activeAmbientUrl) return
    audio.volume = 0.55
    const nextSrc = media(activeAmbientUrl)
    if (audio.dataset.soundId !== activeAmbientId) {
      audio.src = nextSrc
      audio.dataset.soundId = activeAmbientId
      audio.load()
    }
    if (ambientMuted) {
      setAmbientMuted(false)
      if (!(panel === "workspace" && workspaceTab === "film")) {
        void audio.play().catch(() => {})
      }
      return
    }
    if (!ambientPlaying && !(panel === "workspace" && workspaceTab === "film")) {
      void audio.play().catch(() => {})
      return
    }
    setAmbientMuted(true)
    audio.pause()
  }, [
    ambientMuted,
    ambientPlaying,
    activeAmbientId,
    activeAmbientUrl,
    panel,
    workspaceTab,
  ])

  return (
    <main className="relative min-h-screen overflow-hidden">
      <audio
        ref={ambientAudioRef}
        loop
        playsInline
        preload="auto"
        onPlay={() => setAmbientPlaying(true)}
        onPause={() => setAmbientPlaying(false)}
        className="sr-only"
      />
      <SkyBackground camera={view === "sky" ? camera : undefined} />

      {authState === "loading" && (
        <div className="relative z-10 flex min-h-screen items-center justify-center px-4">
          <div className="rounded-full border border-white/60 bg-white/75 px-5 py-2.5 text-xs text-foreground/80 shadow-sm backdrop-blur-md">
            Gökyüzü hazırlanıyor…
          </div>
        </div>
      )}

      {authState === "guest" && (
        <AuthScreen
          status={authStatus}
          notice={authNotice}
          onAuthenticated={(u) => {
            setUser(u)
            setAuthNotice("")
            setAuthState("ready")
          }}
        />
      )}

      {authState === "ready" && (
        <>

      {/* Hata bildirimi */}
      {error && (
        <div
          role="alert"
          className="fixed top-4 left-1/2 z-50 flex -translate-x-1/2 items-center gap-2 rounded-full bg-white/90 px-4 py-2 text-xs text-destructive shadow-md backdrop-blur-md"
        >
          <span>{error}</span>
          <button
            type="button"
            aria-label="Hatayı kapat"
            onClick={() => setError("")}
            className="rounded-full p-0.5 hover:bg-destructive/10"
          >
            <IconX className="size-3.5" />
          </button>
        </div>
      )}

      {/* Gökyüzü üst çubuğu */}
      {view === "sky" && mem && (
        <header className="pointer-events-none fixed inset-x-0 top-0 z-20 flex items-center justify-between gap-2 px-4 py-3 md:px-6">
          <div className="pointer-events-auto flex min-w-0 items-center gap-2 rounded-full bg-white/75 px-3.5 py-1.5 shadow-xs backdrop-blur-md">
            <button
              type="button"
              onClick={() => {
                setView("home")
                setPanel(null)
              }}
              className="font-heading text-lg whitespace-nowrap text-foreground hover:opacity-75"
            >
              Live Again
            </button>
            <span className="text-muted-foreground/50">·</span>
            <span className="truncate text-xs text-foreground/80">
              {person?.display_name} · {mem.card?.title || mem.title}
            </span>
            {runningJobs.map(([k]) => (
              <Badge key={k} variant="secondary" className="text-[10px]">
                {k}…
              </Badge>
            ))}
          </div>

          <div className="pointer-events-auto flex items-center gap-1.5 rounded-full bg-white/75 p-1 shadow-xs backdrop-blur-md">
            {activeAmbientSound && (
              <Button
                size="sm"
                data-ambient-toggle=""
                variant={!ambientMuted && ambientPlaying ? "secondary" : "ghost"}
                className="rounded-full text-xs"
                onClick={toggleAmbient}
                title={
                  activeAmbientSound.description_tr ||
                  "Dönem ortam sesini aç/kapat"
                }
              >
                {ambientMuted || !ambientPlaying ? (
                  <IconVolumeOff className="mr-1 size-3.5" />
                ) : (
                  <IconVolume className="mr-1 size-3.5" />
                )}
                Ortam
              </Button>
            )}
            <Button
              size="sm"
              variant="ghost"
              className="rounded-full text-xs"
              onClick={() => gatherMemory(mem.id)}
              title="Anıyı ufka topla"
              aria-label="Anıyı ufka topla"
            >
              <IconCloudDownload className="size-3.5 sm:mr-1" />
              <span className="hidden sm:inline">Topla</span>
            </Button>
            <Button
              size="sm"
              variant={panel === "transparency" ? "secondary" : "ghost"}
              className="rounded-full text-xs"
              onClick={() =>
                setPanel((p) => (p === "transparency" ? null : "transparency"))
              }
              title="Dışarı giden veri"
              aria-label="Dışarı giden veri"
            >
              <IconShieldLock className="size-3.5 sm:mr-1" />
              <span className="hidden sm:inline">Veri</span>
            </Button>
            <Button
              size="sm"
              variant={panel === "workspace" ? "default" : "ghost"}
              className="rounded-full text-xs"
              onClick={() =>
                setPanel((p) => (p === "workspace" ? null : "workspace"))
              }
            >
              <IconLayoutSidebarRight className="mr-1 size-3.5" />
              Çalışma alanı
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="rounded-full text-xs"
              onClick={() => void handleLogout()}
              title="Çıkış yap"
              aria-label="Çıkış yap"
            >
              <IconLogout className="size-3.5" />
            </Button>
          </div>
        </header>
      )}

      {/* Ana görünüm: Açılış bulutu veya Gökyüzü sahnesi */}
      {view === "home" ? (
        <Home
          heroRef={heroRef}
          hasSky={memories.some((m) => !gathered.has(m.id)) && !!mem}
          userLabel={user?.display_name || user?.email}
          onLogout={() => void handleLogout()}
          onAction={handlePieAction}
          onEnterSky={() => {
            setView("sky")
            setPanel("workspace")
          }}
        />
      ) : (
        <SkyScene
          graph={graph}
          camera={camera}
          flying={flying}
          focusId={focusId}
          travelEdgeId={travelEdgeId}
          hasMovedNodes={Object.keys(nodeOffsets).length > 0}
          activeCardRef={activeCardRef}
          onCameraChange={setCamera}
          onStopFlying={() => setFlying(false)}
          onFocusNode={focusNode}
          onDoubleClickNode={(node) => {
            if (node.kind === "image" && node.src) {
              setPreviewSrc(node.src)
            }
          }}
          onMoveNode={(nodeId, dx, dy) =>
            setNodeOffsets((prev) => {
              const cur = prev[nodeId] ?? { dx: 0, dy: 0 }
              return {
                ...prev,
                [nodeId]: { dx: cur.dx + dx, dy: cur.dy + dy },
              }
            })
          }
          onResetNodes={() => setNodeOffsets({})}
          onTravelEdge={travelEdge}
          onFitCluster={() => fitCluster()}
        />
      )}

      {/* Ufuk ve ekran uzayı ağları */}
      <DockThreads
        origin={dockOrigin}
        targets={dockTargets}
        hidden={view === "sky" && flying}
      />
      <Horizon
        memories={gatheredMemories}
        itemRefs={horizonRefs}
        onRelease={(mid) => {
          const target = memories.find((m) => m.id === mid)
          if (target) openMemoryInSky(target)
        }}
      />

      {/* Sis panelleri */}
      {panel === "new" && (
        <NewMemoryPanel
          persons={persons}
          person={person}
          form={form}
          relText={relText}
          onSelectPerson={choosePerson}
          onNewPerson={() => setPerson(undefined)}
          onChangeForm={setForm}
          onChangeRelText={setRelText}
          onSavePerson={savePerson}
          onCreateMemory={(title) =>
            run(async () => {
              const created = await post<Memory>("/api/memories", {
                person_id: person!.id,
                ...(title ? { title } : {}),
              })
              await loadMemories(person!.id)
              openMemoryInSky(created)
              setWorkspaceTab("ekle")
            })
          }
          onClose={() => setPanel(null)}
        />
      )}

      {panel === "memories" && (
        <MemoriesPanel
          persons={persons}
          person={person}
          memories={memories}
          activeMemoryId={mem?.id}
          gathered={gathered}
          onSelectPerson={choosePerson}
          onOpenMemory={openMemoryInSky}
          onNewMemory={() => setPanel("new")}
          onClose={() => setPanel(null)}
        />
      )}

      {panel === "transparency" && (
        <TransparencyPanel
          memory={mem}
          config={config}
          onClose={() => setPanel(null)}
        />
      )}

      {panel === "workspace" && mem && (
        <WorkspacePanel
          mem={mem}
          person={person}
          tab={workspaceTab}
          onTabChange={setWorkspaceTab}
          text={text}
          onTextChange={setText}
          moment={moment}
          onMomentChange={setMoment}
          picked={picked}
          onPick={setPicked}
          feedback={feedback}
          onFeedbackChange={setFeedback}
          selectedRefIds={selectedRefIds}
          onToggleRefId={(id) =>
            setSelectedRefIds((prev) =>
              prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
            )
          }
          useRefsInRefine={useRefsInRefine}
          onToggleUseRefsInRefine={() => setUseRefsInRefine((v) => !v)}
          onAddText={() =>
            run(async () => {
              await post(`/api/memories/${mem.id}/inputs/text`, { text })
              setText("")
              await refresh(mem.id)
            })
          }
          onUploadVideo={(file) => upload("video", file)}
          onUploadImages={async (items, role) => {
            const fd = new FormData()
            items.forEach((item) => {
              fd.append("files", item.file)
              fd.append("captions", item.caption)
            })
            fd.append("image_role", role)
            const updated = await post<Memory>(
              `/api/memories/${mem.id}/inputs/images`,
              fd
            )
            syncMemory(updated)
          }}
          onUploadAudio={async (file, speaker, local) => {
            const updated = await uploadInterview(mem.id, file, speaker, local)
            syncMemory(updated)
          }}
          onDeleteInput={(inputId) =>
            run(async () => {
              const updated = await api<Memory>(
                `/api/memories/${mem.id}/inputs/${inputId}`,
                { method: "DELETE" }
              )
              syncMemory(updated)
            })
          }
          onBuildCard={() =>
            run(async () => {
              if (text.trim()) {
                await post(`/api/memories/${mem.id}/inputs/text`, { text })
                setText("")
              }
              const updated = await post<Memory>(`/api/memories/${mem.id}/card`)
              syncMemory(updated)
              if (updated.card) {
                setWorkspaceTab("gorseller")
              }
            })
          }
          onGenerateDrafts={() =>
            act("drafts", {
              style: "ruya",
              blur_level: "medium",
              moment,
              count: 1,
              ref_input_ids: selectedRefIds,
            })
          }
          onRefine={async (imageId, imgMoment) => {
            await act("refine", {
              image_id: imageId,
              moment: imgMoment,
              feedback,
              blur_level: "medium",
              mode: "auto",
              ref_input_ids: useRefsInRefine ? selectedRefIds : [],
            })
            setPicked(undefined)
            setFeedback("")
          }}
          onSelectImage={(imageId, imgMoment) =>
            act(`select/${imgMoment}`, { image_id: imageId })
          }
          onAnimate={(imageId, imgMoment) =>
            act("animate", {
              image_id: imageId,
              moment: imgMoment,
              blur_level: "medium",
              duration_mode: "short",
            })
          }
          onMakeAmbient={() => act("ambient", { duration: 15, muffled: true })}
          ambientMuted={ambientMuted}
          ambientPlaying={ambientPlaying}
          onToggleAmbient={toggleAmbient}
          onMakeFilm={() => act("film")}
          onPreviewImage={setPreviewSrc}
          onRefresh={() => void run(() => refresh(mem.id))}
          onClose={() => setPanel(null)}
        />
      )}

      {/* Tam ekran görsel önizleme */}
      {previewSrc && (
        <div
          role="dialog"
          aria-label="Tam ekran önizleme"
          onClick={() => setPreviewSrc(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="relative max-h-[90vh] max-w-5xl overflow-hidden rounded-3xl bg-black shadow-2xl"
          >
            <img
              src={previewSrc}
              alt="Sentetik anı tam ekran"
              className="max-h-[88vh] w-auto object-contain"
            />
            <span className="pointer-events-none absolute bottom-3 left-3 rounded-full bg-black/60 px-3 py-1 text-xs font-medium text-white backdrop-blur-xs">
              Sentetik anı
            </span>
            <button
              type="button"
              aria-label="Önizlemeyi kapat"
              onClick={() => setPreviewSrc(null)}
              className="absolute top-3 right-3 grid size-9 place-items-center rounded-full bg-black/60 text-white hover:bg-black/80"
            >
              <IconX className="size-4" />
            </button>
          </div>
        </div>
      )}
        </>
      )}
    </main>
  )
}
