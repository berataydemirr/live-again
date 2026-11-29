"use client"

import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import {
  IconCloud,
  IconMicrophone,
  IconVolume,
  IconVolumeOff,
  IconX,
} from "@tabler/icons-react"

import { AccessGate } from "@/components/access-gate"
import { MemoriesPanel } from "@/components/panels/memories-panel"
import { NewMemoryPanel } from "@/components/panels/new-memory-panel"
import { EMPTY_PERSON } from "@/components/panels/person-form"
import {
  WorkspacePanel,
  type WorkspaceTab,
} from "@/components/panels/workspace-panel"
import { Home } from "@/components/sky/home"
import { type PieAction } from "@/components/sky/pie-menu"
import { SkyBackground } from "@/components/sky/sky-background"
import EdgeDistortionGallery from "@/components/ui/cue-fisheye-chromatic-card-grid"
import { VoiceInterview } from "@/components/voice-interview"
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

type ViewMode = "home" | "sky" | "interview"
type PanelKind = "new" | "memories" | "workspace" | null

export default function Page() {
  return (
    <AccessGate>
      <Studio />
    </AccessGate>
  )
}

function Studio() {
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
  const [previewSrc, setPreviewSrc] = useState<string | null>(null)
  const [ambientMuted, setAmbientMuted] = useState(false)
  const [ambientPlaying, setAmbientPlaying] = useState(false)
  const ambientAudioRef = useRef<HTMLAudioElement | null>(null)
  const personReqRef = useRef(0)

  const [view, setView] = useState<ViewMode>("home")
  const [panel, setPanel] = useState<PanelKind>(null)
  const [workspaceTab, setWorkspaceTab] = useState<WorkspaceTab>("ekle")
  const [gathered, setGathered] = useState<Set<string>>(() => new Set())

  const heroRef = useRef<HTMLDivElement | null>(null)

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

  useEffect(() => {
    api<Config>("/api/config")
      .then(() => undefined)
      .catch(() => setError("API'ye ulaşılamıyor"))
    api<Person[]>("/api/persons")
      .then(setPersons)
      .catch(() => {})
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
      // Panel açık kalır: kişinin anıları hemen aynı panelde listelenir
      setView("home")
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

  // Aktif anının görselleri: galeride hareketli kartlar olarak gösterilir.
  // Henüz üretilmiş görsel yoksa yüklenen (temizlenmiş) fotoğraflar kullanılır.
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

  // Klavye: Esc önizlemeyi, açık paneli ya da anıyı kapatır
  useEffect(() => {
    if (view === "home") return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey) return
      if (isTypingTarget(e.target)) return
      if (e.key !== "Escape") return
      if (previewSrc) setPreviewSrc(null)
      else if (panel) setPanel(null)
      else {
        setView("home")
        setPanel(null)
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [view, panel, previewSrc])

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

  const handlePieAction = (action: PieAction) => {
    setPanel(action)
  }

  const openVoiceInterview = () =>
    void run(async () => {
      let targetMem = mem ?? memories[0]
      if (!targetMem) {
        let targetPerson = person ?? persons[0]
        if (!targetPerson) {
          targetPerson = await post<Person>("/api/persons", {
            ...EMPTY_PERSON,
            display_name: "Aile Üyesi",
          })
          setPersons((prev) => [targetPerson!, ...prev])
        }
        if (!person || person.id !== targetPerson.id) {
          setPerson(targetPerson)
          setForm(targetPerson)
          setRelText(
            targetPerson.relatives.map((r) => `${r.name}=${r.role}`).join("\n")
          )
          const existingList = await loadMemories(targetPerson.id)
          if (existingList[0]) {
            targetMem = existingList[0]
          }
        }
        if (!targetMem) {
          targetMem = await post<Memory>("/api/memories", {
            person_id: targetPerson.id,
          })
          await loadMemories(targetPerson.id)
        }
      }
      setMem(targetMem)
      setMoment(0)
      setPicked(undefined)
      setPanel(null)
      setView("interview")
    })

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
    if (
      !ambientPlaying &&
      !(panel === "workspace" && workspaceTab === "film")
    ) {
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
      {(view === "home" || view === "interview") && <SkyBackground />}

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
                variant={
                  !ambientMuted && ambientPlaying ? "secondary" : "ghost"
                }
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
              onClick={openVoiceInterview}
            >
              <IconMicrophone className="mr-1 size-3.5" />
              Sesli Röportaj
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="rounded-full text-xs"
              onClick={() => setPanel("memories")}
            >
              <IconCloud className="mr-1 size-3.5" />
              Anılarım
            </Button>
          </div>
        </header>
      )}

      {/* Ana görünüm: Açılış bulutu, Gökyüzü sahnesi veya Sesli Röportaj */}
      {view === "home" && (
        <Home
          heroRef={heroRef}
          hasSky={memories.some((m) => !gathered.has(m.id)) && !!mem}
          onAction={handlePieAction}
          onEnterSky={() => {
            setView("sky")
            setPanel("workspace")
          }}
          onOpenInterview={openVoiceInterview}
        />
      )}

      {view === "sky" && (
        <EdgeDistortionGallery
          images={activeMemoryImages.map((item) => item.src)}
          bg="#f7f4fb"
          showSyntheticBadge={(mem?.images.length ?? 0) > 0}
          emptyMessage="Bu anıda henüz görsel yok · + kartına tıklayıp başlayın"
          editCardLabel={(mem?.images.length ?? 0) > 0 ? "Düzenle" : "Başla"}
          onEditClick={() => {
            setWorkspaceTab(
              (mem?.images.length ?? 0) > 0 ? "gorseller" : "ekle"
            )
            setPanel("workspace")
          }}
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

      {view === "interview" && mem && (
        <VoiceInterview
          mem={mem}
          person={person}
          onMemoryChange={(next) => {
            setMem(next)
            setMemories((prev) => prev.map((x) => (x.id === next.id ? next : x)))
          }}
          onExitToSky={() => {
            setView("sky")
            setPanel(null)
          }}
          onBackHome={() => {
            setView("home")
            setPanel(null)
          }}
        />
      )}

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

      {view === "sky" && mem && panel === "workspace" && (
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
          onOpenInterview={openVoiceInterview}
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
