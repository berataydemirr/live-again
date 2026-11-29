"use client"

import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { IconMicrophone, IconPlus, IconX } from "@tabler/icons-react"

import { PhotoAmbience } from "@/components/photo-ambience"
import { AccessGate } from "@/components/access-gate"
import { MemoryWheel } from "@/components/memory-wheel"
import { MemoriesPanel } from "@/components/panels/memories-panel"
import { NewMemoryPanel } from "@/components/panels/new-memory-panel"
import { EMPTY_PERSON } from "@/components/panels/person-form"
import { WorkspacePanel } from "@/components/panels/workspace-panel"
import { Home } from "@/components/sky/home"
import { SkyBackground } from "@/components/sky/sky-background"
import { VoiceInterview } from "@/components/voice-interview"
import { Wordmark } from "@/components/wordmark"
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
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from "@workspace/ui/components/dialog"
import { isTypingTarget } from "@/lib/sky/dom"

type ViewMode = "home" | "sky" | "interview"
type PanelKind = "new" | "memories" | "switcher" | "workspace" | null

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

  const [sending, setSending] = useState(false)
  const [text, setText] = useState("")
  const [moment, setMoment] = useState(0)
  const [picked, setPicked] = useState<string>()
  const [feedback, setFeedback] = useState("")
  const [selectedRefIds, setSelectedRefIds] = useState<string[]>([])
  const [useRefsInRefine, setUseRefsInRefine] = useState(false)
  const [preview, setPreview] = useState<{ src: string; id?: string } | null>(
    null
  )
  const [ambientMuted, setAmbientMuted] = useState(false)
  const personReqRef = useRef(0)

  const [view, setView] = useState<ViewMode>("home")
  const addButton = useRef<HTMLButtonElement>(null)
  const [editorOrigin, setEditorOrigin] = useState({ x: 0, y: 0 })
  function openEditor(x: number, y: number) {
    setEditorOrigin({
      x: x - window.innerWidth / 2,
      y: y - window.innerHeight / 2,
    })
    setPanel("workspace")
  }
  const [panel, setPanel] = useState<PanelKind>(null)
  const afterCreateViewRef = useRef<"sky" | "interview">("sky")
  const lastMemIdRef = useRef<string | undefined>(undefined)
  // Ses kaydı: dökümü bitince metin kutusuna aktarılır (yükleme öncesi girdi kimlikleri)
  const pendingAudioRef = useRef<{ memId: string; before: Set<string> } | null>(
    null
  )
  // Gönder: sahne kartı hazır olunca görsel kendiliğinden üretilir
  const autoDraftRef = useRef<string | null>(null)
  const seenImageIdsRef = useRef<Set<string>>(new Set())
  const pendingInterviewRef = useRef(false)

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

  const updatePersonForm = useCallback((p: Person) => {
    setPerson(p)
    setForm(p)
    setRelText(p.relatives.map((r) => `${r.name}=${r.role}`).join("\n"))
  }, [])

  const activePerson = useMemo(
    () =>
      person ?? (mem ? persons.find((p) => p.id === mem.person_id) : undefined),
    [person, persons, mem]
  )

  const enableAudioConsent = useCallback(async () => {
    const owner =
      person ?? (mem ? persons.find((p) => p.id === mem.person_id) : undefined)
    if (!owner) throw new Error("Önce bir kişi kartı seçin.")
    const body: PersonIn = {
      display_name: owner.display_name,
      birth_year: owner.birth_year ?? null,
      hometown: owner.hometown ?? "",
      relatives: owner.relatives,
      sensitive_terms: owner.sensitive_terms,
      consent: {
        ...EMPTY_PERSON.consent!,
        ...owner.consent,
        audio: true,
      },
    }
    const updated = await api<Person>(`/api/persons/${owner.id}`, {
      method: "PUT",
      body: JSON.stringify(body),
    })
    setPersons((prev) => prev.map((p) => (p.id === updated.id ? updated : p)))
    updatePersonForm(updated)
  }, [person, persons, mem, updatePersonForm])

  const choosePerson = useCallback(
    (p: Person) => {
      updatePersonForm(p)
      setMem(undefined)
      setMemories([])
      // Panel açık kalır: kişinin anıları hemen aynı panelde listelenir
      setView("home")
      void loadMemories(p.id)
    },
    [loadMemories, updatePersonForm]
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

  // Ses dökümü bitince metni kutuya taşı, ses girdisini kaldır (Gönder'de metin olarak eklenir)
  useEffect(() => {
    const pending = pendingAudioRef.current
    if (!mem || !pending || pending.memId !== mem.id) return
    if (mem.jobs?.girdi?.status === "running") return
    pendingAudioRef.current = null
    const fresh = mem.inputs.filter(
      (i) => i.kind === "audio" && !pending.before.has(i.id)
    )
    if (mem.jobs?.girdi?.status === "error" || fresh.length === 0) return
    const spoken = fresh
      .map((i) => (i.local_text || i.redacted_text).trim())
      .filter(Boolean)
      .join(" ")
    if (spoken) {
      setText((prev) => (prev.trim() ? `${prev.trim()} ${spoken}` : spoken))
    }
    const mid = mem.id
    void (async () => {
      let latest: Memory | undefined
      for (const item of fresh) {
        latest = await api<Memory>(`/api/memories/${mid}/inputs/${item.id}`, {
          method: "DELETE",
        }).catch(() => latest)
      }
      if (latest) syncMemory(latest)
    })()
  }, [mem, syncMemory])

  useEffect(() => {
    if (!mem || autoDraftRef.current !== mem.id) return
    const status = mem.jobs?.kart?.status
    if (status === "running") return
    autoDraftRef.current = null
    if (status === "done" && mem.card) {
      void act("drafts", {
        style: "ruya",
        blur_level: "medium",
        moment,
        count: 1,
        ref_input_ids: selectedRefIds,
      })
    }
    // act her çizimde yeniden tanımlanır; yalnız anı değişimi tetiklesin
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mem])

  const uploadVideo = async (file: File) => {
    const fd = new FormData()
    fd.append("kind", "video")
    fd.append("file", file)
    const updated = await post<Memory>(
      `/api/memories/${mem!.id}/inputs/file`,
      fd
    )
    syncMemory(updated)
  }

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

  const gallerySources = useMemo(
    () => activeMemoryImages.map((item) => item.src),
    [activeMemoryImages]
  )

  // Klavye: Esc önizlemeyi, açık paneli ya da anıyı kapatır
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (preview || panel === "workspace" || panel === "switcher") return
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey) return
      if (isTypingTarget(e.target)) return
      if (e.key !== "Escape") return
      if (panel) setPanel(null)
      else {
        setView("home")
        setPanel(null)
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [view, panel, preview])

  const openMemoryInSky = (m: Memory) => {
    setText("")
    setFeedback("")
    setPreview(null)
    setMem(m)
    setMoment(0)
    setPicked(undefined)
    setView("sky")
    setPanel(null)
    void run(() => refresh(m.id))
  }

  const previewImage = preview?.id
    ? mem?.images.find((img) => img.id === preview.id)
    : undefined
  const previewSound = previewImage?.ambient_id
    ? mem?.ambient_sounds?.find((sound) => sound.id === previewImage.ambient_id)
    : undefined

  // Sesli röportaj açık anı üzerinde yürür; yoksa kişi veya boş anı otomatik seçilir
  const openVoiceInterview = async () => {
    setError("")
    if (mem) {
      const owner = persons.find((p) => p.id === mem.person_id)
      if (owner && owner.id !== person?.id) updatePersonForm(owner)
      setMoment(0)
      setPicked(undefined)
      setPanel(null)
      setView("interview")
      return
    }
    if (persons.length > 0) {
      const owner = person ?? persons[0]!
      if (owner.id !== person?.id) updatePersonForm(owner)
      try {
        const list = await loadMemories(owner.id)
        let target =
          list.find(
            (m) =>
              !m.interview?.completed &&
              m.inputs.length === 0 &&
              m.images.length === 0
          ) ?? list[0]
        if (!target) {
          target = await post<Memory>("/api/memories", {
            person_id: owner.id,
            title: "Sesli anı",
          })
          await loadMemories(owner.id)
        }
        setMem(target)
        setMoment(0)
        setPicked(undefined)
        setPanel(null)
        setView("interview")
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
      }
      return
    }
    afterCreateViewRef.current = "interview"
    setPanel("new")
  }

  return (
    <main className="relative min-h-screen overflow-hidden">
      {/* Hata bildirimi */}
      {error && panel !== "workspace" && (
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

      {view === "sky" && mem && (
        <header className="pointer-events-none fixed inset-x-0 top-0 z-20 grid grid-cols-[1fr_minmax(0,1.3fr)_1fr] items-start gap-1 px-2 py-3 sm:px-6">
          <button
            className="pointer-events-auto justify-self-start rounded-full bg-white/90 px-2.5 py-2 text-sm sm:px-4 sm:text-xl"
            onClick={() => {
              setView("home")
              setPanel(null)
            }}
          >
            <Wordmark />
          </button>
          <div className="flex min-w-0 flex-col items-center gap-1">
            <MemoryWheel
              current={mem}
              persons={persons}
              memories={memories}
              open={panel === "switcher"}
              onOpenChange={(open) => setPanel(open ? "switcher" : null)}
              onPick={(memory, owner, list) => {
                if (owner && owner.id !== person?.id) {
                  ++personReqRef.current
                  updatePersonForm(owner)
                  setMemories(list)
                }
                if (memory.id !== mem.id) openMemoryInSky(memory)
                else setPanel(null)
              }}
              onNew={(owner) => {
                choosePerson(owner)
                setPanel("new")
              }}
            />
          </div>
          <button
            onClick={() => void openVoiceInterview()}
            className="pointer-events-auto inline-flex items-center gap-1.5 justify-self-end rounded-full bg-white/90 px-3 py-2 text-xs font-medium text-stone-800 shadow-xs hover:bg-white"
          >
            <IconMicrophone size={15} />
            <span className="hidden sm:inline">Sesli röportaj</span>
          </button>
          <button
            ref={addButton}
            aria-label="Anıya ekle"
            aria-haspopup="dialog"
            onClick={(event) => {
              const rect = event.currentTarget.getBoundingClientRect()
              openEditor(rect.left + rect.width / 2, rect.top + rect.height / 2)
            }}
            className="pointer-events-auto fixed bottom-5 left-1/2 grid size-11 -translate-x-1/2 place-items-center rounded-full bg-white/95 shadow-md hover:bg-white"
          >
            <IconPlus size={21} />
          </button>
        </header>
      )}
      {view === "home" ? (
        <Home
          onOpenArchive={() => setPanel("memories")}
          onCreate={() => {
            afterCreateViewRef.current = "sky"
            setPanel("new")
          }}
          onResume={
            mem
              ? () => {
                  setView("sky")
                  setPanel(null)
                }
              : undefined
          }
          onInterview={() => void openVoiceInterview()}
        />
      ) : view === "interview" ? (
        mem && (
          <>
            <SkyBackground />
            <VoiceInterview
              mem={mem}
              person={activePerson}
              onPersonChange={(next) => {
                updatePersonForm(next)
                setPersons((prev) =>
                  prev.map((p) => (p.id === next.id ? next : p))
                )
              }}
              onMemoryChange={(next) => {
                setMem(next)
                setMemories((prev) =>
                  prev.map((x) => (x.id === next.id ? next : x))
                )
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
          </>
        )
      ) : (
        <EdgeDistortionGallery
          images={gallerySources}
          bg="#f7f4fb"
          editCardLabel="Ekle"
          onEditClick={openEditor}
          onCardClick={(idx, src) => {
            const target = activeMemoryImages[idx]
            if (target) {
              setMoment(target.moment)
              if (target.id) setPicked(target.id)
            }
            setPreview({ src, id: target?.id })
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
              if (afterCreateViewRef.current === "interview") {
                afterCreateViewRef.current = "sky"
                setMem(created)
                setMoment(0)
                setPicked(undefined)
                setPanel(null)
                setView("interview")
              } else {
                openMemoryInSky(created)
              }
            })
          }
          onClose={() => {
            pendingInterviewRef.current = false
            setPanel(null)
          }}
        />
      )}

      {panel === "memories" && (
        <MemoriesPanel
          persons={persons}
          person={person}
          memories={memories}
          activeMemoryId={mem?.id}
          onSelectPerson={choosePerson}
          onOpenMemory={openMemoryInSky}
          onNewMemory={() => setPanel("new")}
          onClose={() => setPanel(null)}
        />
      )}

      {view === "sky" && mem && panel === "workspace" && (
        <WorkspacePanel
          key={mem.id}
          origin={editorOrigin}
          error={error}
          onReturnFocus={() => addButton.current?.focus()}
          mem={mem}
          person={activePerson}
          onEnableAudioConsent={enableAudioConsent}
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
          sending={sending}
          onUploadVideo={uploadVideo}
          onUploadImages={async (files) => {
            const fd = new FormData()
            files.forEach((file) => fd.append("files", file))
            const updated = await post<Memory>(
              `/api/memories/${mem.id}/inputs/images`,
              fd
            )
            syncMemory(updated)
          }}
          onUploadAudio={async (file, speaker, local) => {
            pendingAudioRef.current = {
              memId: mem.id,
              before: new Set(mem.inputs.map((i) => i.id)),
            }
            const updated = await uploadInterview(mem.id, file, speaker, local)
            syncMemory(updated)
          }}
          onSend={async () => {
            if (sending) return
            setSending(true)
            try {
              await run(async () => {
                if (text.trim()) {
                  const input = await post<Memory["inputs"][number]>(
                    `/api/memories/${mem.id}/inputs/text`,
                    { text: text.trim() }
                  )
                  setMem((current) =>
                    current?.id === mem.id &&
                    !current.inputs.some((item) => item.id === input.id)
                      ? { ...current, inputs: [...current.inputs, input] }
                      : current
                  )
                  if (lastMemIdRef.current === mem.id) setText("")
                }
                const updated = await post<Memory>(
                  `/api/memories/${mem.id}/card`
                )
                autoDraftRef.current = mem.id
                syncMemory(updated)
              })
            } finally {
              setSending(false)
            }
          }}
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
          previewOpen={!!preview}
          onMuteChange={setAmbientMuted}
          onMakeFilm={() => act("film")}
          onPreviewImage={(img) =>
            setPreview({ src: media(img.url), id: img.id })
          }
          onRefresh={() => void run(() => refresh(mem.id))}
          onClose={() => setPanel(null)}
        />
      )}

      {/* Tam ekran görsel önizleme */}
      {preview && (
        <Dialog
          open
          onOpenChange={(open) => {
            if (!open) setPreview(null)
          }}
        >
          <DialogContent
            aria-describedby={undefined}
            showCloseButton={false}
            className="w-fit max-w-[94vw] gap-0 overflow-hidden rounded-3xl bg-black p-0 sm:max-w-[min(94vw,72rem)]"
          >
            <DialogTitle className="sr-only">Tam ekran önizleme</DialogTitle>
            <img
              src={preview.src}
              alt="Anı fotoğrafı"
              className="max-h-[88vh] w-auto object-contain"
            />
            {previewSound?.url && (
              <div className="absolute right-3 bottom-3">
                <PhotoAmbience
                  key={preview.id}
                  src={media(previewSound.url)}
                  autoStart={!ambientMuted}
                  onMuteChange={setAmbientMuted}
                />
              </div>
            )}
            <button
              type="button"
              aria-label="Önizlemeyi kapat"
              onClick={() => setPreview(null)}
              className="absolute top-3 right-3 grid size-9 place-items-center rounded-full bg-black/60 text-white hover:bg-black/80"
            >
              <IconX className="size-4" />
            </button>
          </DialogContent>
        </Dialog>
      )}
    </main>
  )
}
