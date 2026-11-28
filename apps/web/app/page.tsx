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
  IconShieldLock,
  IconX,
} from "@tabler/icons-react"
import { ArrowLeft, Images } from "lucide-react"

import { MemoriesPanel } from "@/components/panels/memories-panel"
import { NewMemoryPanel } from "@/components/panels/new-memory-panel"
import { EMPTY_PERSON } from "@/components/panels/person-form"
import { TransparencyPanel } from "@/components/panels/transparency-panel"
import {
  WorkspacePanel,
  type WorkspaceTab,
} from "@/components/panels/workspace-panel"
import { Home } from "@/components/sky/home"
import { Horizon } from "@/components/sky/horizon"
import { type PieAction } from "@/components/sky/pie-menu"
import { SkyBackground } from "@/components/sky/sky-background"
import { DockThreads, type DockThreadTarget } from "@/components/sky/threads"
import EdgeDistortionGallery from "@/components/ui/cue-fisheye-chromatic-card-grid"
import {
  api,
  type Config,
  media,
  type Memory,
  type Person,
  type PersonIn,
  post,
  uploadInterview,
} from "@/lib/api/client"
import { isTypingTarget } from "@/lib/sky/dom"
import { Badge } from "@workspace/ui/components/badge"
import { Button } from "@workspace/ui/components/button"

type ViewMode = "home" | "sky"
type PanelKind = "new" | "memories" | "transparency" | "workspace" | null

export default function Page() {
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
  const [refineMode, setRefineMode] = useState<"auto" | "single" | "divergent">(
    "single"
  )
  const [selectedRefIds, setSelectedRefIds] = useState<string[]>([])
  const [useRefsInRefine, setUseRefsInRefine] = useState(false)
  const [videoMode, setVideoMode] = useState<"short" | "story30">("short")
  const [previewSrc, setPreviewSrc] = useState<string | null>(null)

  const [view, setView] = useState<ViewMode>("home")
  const [panel, setPanel] = useState<PanelKind>(null)
  const [workspaceTab, setWorkspaceTab] = useState<WorkspaceTab>("ekle")
  const [gathered, setGathered] = useState<Set<string>>(() => new Set())

  const heroRef = useRef<HTMLDivElement | null>(null)
  const horizonRefs = useRef<Record<string, HTMLButtonElement | null>>({})
  const [dockOrigin, setDockOrigin] = useState<{ x: number; y: number } | null>(
    null
  )
  const [dockTargets, setDockTargets] = useState<DockThreadTarget[]>([])

  const lastMemIdRef = useRef<string | undefined>(undefined)
  const seenImageIdsRef = useRef<Set<string>>(new Set())

  const syncMemory = useCallback((updated: Memory) => {
    setMem(updated)
    setMemories((prev) => {
      const exists = prev.some((m) => m.id === updated.id)
      return exists
        ? prev.map((m) => (m.id === updated.id ? updated : m))
        : [...prev, updated]
    })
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

  useEffect(() => {
    api<Config>("/api/config")
      .then(setConfig)
      .catch(() => setError("API'ye ulaşılamıyor"))
    api<Person[]>("/api/persons")
      .then(setPersons)
      .catch(() => {})
  }, [])

  const loadMemories = useCallback(async (pid: string) => {
    const list = await api<Memory[]>(`/api/memories?person_id=${pid}`)
    setMemories(list)
    return list
  }, [])

  const choosePerson = useCallback(
    (p: Person) => {
      setPerson(p)
      setForm(p)
      setRelText(p.relatives.map((r) => `${r.name}=${r.role}`).join("\n"))
      setMem(undefined)
      setGathered(new Set())
      void loadMemories(p.id)
    },
    [loadMemories]
  )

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
  useEffect(() => {
    if (!mem || !running) return
    const t = setInterval(() => void refresh(mem.id), 2000)
    return () => clearInterval(t)
  }, [mem, running, refresh])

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

  // Klavye seyrüseferi
  useEffect(() => {
    if (view === "home") return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey) return
      if (isTypingTarget(e.target)) return

      if (e.key === "Escape") {
        if (previewSrc) {
          setPreviewSrc(null)
        } else if (panel) {
          setPanel(null)
        } else {
          setView("home")
        }
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [view, panel, previewSrc])

  const gatheredMemories = useMemo(
    () => memories.filter((m) => gathered.has(m.id)),
    [memories, gathered]
  )

  const activeMemoryImages = useMemo(() => {
    if (!mem) return []
    const items: { src: string; id?: string; moment: number }[] = []
    for (const img of mem.images) {
      const src = media(img.url)
      if (src) items.push({ src, id: img.id, moment: img.moment })
    }
    if (items.length === 0) {
      for (const inp of mem.inputs) {
        if (inp.kind === "image" && inp.safe_file) {
          const src = media(inp.safe_file)
          if (src) items.push({ src, moment: 0 })
        }
      }
    }
    return items
  }, [mem])

  useLayoutEffect(() => {
    if (gatheredMemories.length === 0 || view !== "home") {
      setDockOrigin(null)
      setDockTargets([])
      return
    }
    const update = () => {
      const originEl = heroRef.current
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
  }, [view, gatheredMemories, memories])

  const openMemoryInSky = (m: Memory) => {
    setGathered((prev) => {
      const next = new Set(prev)
      next.delete(m.id)
      return next
    })
    setMem(m)
    setMoment(0)
    setPicked(undefined)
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
    if (remaining.length === 0) {
      setView("home")
      setPanel(null)
    } else {
      const next = remaining[0]!
      setMem(next)
    }
  }

  const handlePieAction = (action: PieAction) => {
    setPanel(action)
  }

  const runningJobs = Object.entries(mem?.jobs ?? {}).filter(
    ([, j]) => j.status === "running"
  )

  return (
    <main className="relative min-h-screen overflow-hidden">
      {view === "home" && <SkyBackground />}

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

      {/* Aktif anı üst çubuğu */}
      {view === "sky" && mem && (
        <header className="pointer-events-none fixed inset-x-0 top-0 z-20 flex items-center justify-between gap-2 px-4 py-3 md:px-6">
          <div className="pointer-events-auto flex min-w-0 items-center gap-2 rounded-full bg-white/80 px-3.5 py-1.5 shadow-xs backdrop-blur-md">
            <button
              type="button"
              onClick={() => {
                setView("home")
                setPanel(null)
              }}
              className="inline-flex items-center gap-1.5 font-heading text-lg whitespace-nowrap text-foreground hover:opacity-75"
            >
              <ArrowLeft className="size-4" />
              Live Again
            </button>
            <span className="text-muted-foreground/50">·</span>
            <span className="truncate text-xs text-foreground/80">
              {person?.display_name} · {mem.card?.title || mem.title}
            </span>
            {mem.images.length > 0 && (
              <Badge variant="secondary" className="text-[10px]">
                Sentetik anı
              </Badge>
            )}
            {runningJobs.map(([k]) => (
              <Badge key={k} variant="secondary" className="text-[10px]">
                {k}…
              </Badge>
            ))}
          </div>

          <div className="pointer-events-auto flex items-center gap-1.5 rounded-full bg-white/80 p-1 shadow-xs backdrop-blur-md">
            <Button
              size="sm"
              variant={panel === "memories" ? "secondary" : "ghost"}
              className="rounded-full text-xs"
              onClick={() =>
                setPanel((p) => (p === "memories" ? null : "memories"))
              }
              title="Anılarım"
              aria-label="Anılarım"
            >
              <Images className="size-3.5 sm:mr-1" />
              <span className="hidden sm:inline">Anılarım</span>
            </Button>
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
          </div>
        </header>
      )}

      {/* Ana görünüm: Açılış bulutu veya aktif anının 3D Fisheye kart ızgarası (bulutsuz) */}
      {view === "home" ? (
        <Home
          heroRef={heroRef}
          hasSky={memories.some((m) => !gathered.has(m.id)) && !!mem}
          onAction={handlePieAction}
          onEnterSky={() => {
            setView("sky")
            setPanel("workspace")
          }}
        />
      ) : (
        <EdgeDistortionGallery
          images={activeMemoryImages.map((item) => item.src)}
          bg="#f7f4fb"
          showSyntheticBadge={(mem?.images.length ?? 0) > 0}
          emptyMessage="Bu anıda henüz görsel yok · Çalışma alanından taslak üretin"
          onCardClick={(idx, src) => {
            const target = activeMemoryImages[idx]
            if (target) {
              setMoment(target.moment)
              if (target.id) setPicked(target.id)
              setWorkspaceTab("gorseller")
            }
            setPreviewSrc(src)
          }}
        />
      )}

      {/* Ufuk ve ekran uzayı ağları */}
      <DockThreads
        origin={dockOrigin}
        targets={dockTargets}
        hidden={view !== "home"}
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
          refineMode={refineMode}
          onRefineModeChange={setRefineMode}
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
              setWorkspaceTab("gorseller")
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
              mode: refineMode,
              ref_input_ids: useRefsInRefine ? selectedRefIds : [],
            })
            setPicked(undefined)
            setFeedback("")
          }}
          onSelectImage={(imageId, imgMoment) =>
            act(`select/${imgMoment}`, { image_id: imageId })
          }
          videoMode={videoMode}
          onVideoModeChange={setVideoMode}
          onAnimate={(imageId, imgMoment) =>
            act("animate", {
              image_id: imageId,
              moment: imgMoment,
              blur_level: "medium",
              duration_mode: videoMode,
            })
          }
          onMakeAmbient={() => act("ambient", { duration: 15, muffled: true })}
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
    </main>
  )
}
