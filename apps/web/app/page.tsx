"use client"

import { useCallback, useEffect, useRef, useState } from "react"

import {
  IMAGE_ROLE_LABELS,
  ImageInputs,
  type ImageRole,
} from "@/components/image-inputs"
import { InterviewAudio } from "@/components/interview-audio"
import { Badge } from "@workspace/ui/components/badge"
import { Button } from "@workspace/ui/components/button"
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@workspace/ui/components/card"
import { Input } from "@workspace/ui/components/input"
import { Textarea } from "@workspace/ui/components/textarea"

import { CardSpeech } from "@/components/card-speech"
import {
  api,
  type Config,
  media,
  type Memory,
  type Person,
  type PersonIn,
  post,
  restore,
  uploadInterview,
} from "@/lib/api/client"

const EMPTY_PERSON: PersonIn = {
  display_name: "",
  birth_year: null,
  hometown: "",
  relatives: [],
  sensitive_terms: [],
  consent: { audio: false, likeness: false, research: true },
}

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
  const [style, setStyle] = useState("ruya")
  const [blurLevel, setBlurLevel] = useState<"light" | "medium" | "heavy">(
    "medium"
  )
  const [moment, setMoment] = useState(0)
  const [picked, setPicked] = useState<string>()
  const [feedback, setFeedback] = useState("")
  const [refineMode, setRefineMode] = useState<"auto" | "single" | "divergent">(
    "auto"
  )
  const [motionHint, setMotionHint] = useState("")
  const [selectedRefIds, setSelectedRefIds] = useState<string[]>([])
  const [useRefsInRefine, setUseRefsInRefine] = useState(false)
  const lastMemIdRef = useRef<string | undefined>(undefined)
  const seenImageIdsRef = useRef<Set<string>>(new Set())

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
    api<Person[]>("/api/persons").then(setPersons)
  }, [])

  const loadMemories = useCallback(async (pid: string) => {
    setMemories(await api<Memory[]>(`/api/memories?person_id=${pid}`))
  }, [])

  const choosePerson = (p: Person) => {
    setPerson(p)
    setForm(p)
    setRelText(p.relatives.map((r) => `${r.name}=${r.role}`).join("\n"))
    setMem(undefined)
    loadMemories(p.id)
  }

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
    setMem((current) => (current?.id === id ? updated : current))
  }, [])

  // Bir iş çalışırken anıyı 2 sn'de bir yenile
  const running = Object.values(mem?.jobs ?? {}).some(
    (j) => j.status === "running"
  )
  useEffect(() => {
    if (!mem || !running) return
    const t = setInterval(() => refresh(mem.id), 2000)
    return () => clearInterval(t)
  }, [mem, running, refresh])

  const act = (path: string, body?: unknown) =>
    run(async () =>
      setMem(await post<Memory>(`/api/memories/${mem!.id}/${path}`, body))
    )

  const upload = (kind: string, file: File) =>
    run(async () => {
      const fd = new FormData()
      fd.append("kind", kind)
      fd.append("file", file)
      setMem(await post<Memory>(`/api/memories/${mem!.id}/inputs/file`, fd))
    })

  const tok = mem?.tokens ?? {}
  const card = mem?.card
  const images = (mem?.images ?? []).filter((i) => i.moment === moment)
  const job = (name: string) => mem?.jobs?.[name]?.status

  const latestRoundId =
    [...images].reverse().find((i) => i.kind === "refine" && i.round_id)
      ?.round_id ?? ""
  const latestSiblings = latestRoundId
    ? images.filter((i) => i.kind === "refine" && i.round_id === latestRoundId)
    : []
  const selectedId = mem?.selected?.[moment]
  const effectivePicked =
    (picked && images.some((i) => i.id === picked) ? picked : undefined) ??
    (selectedId && images.some((i) => i.id === selectedId)
      ? selectedId
      : undefined)
  const activeImg =
    images.find((i) => i.id === effectivePicked) ?? images[images.length - 1]
  const activeSound =
    mem?.ambient_sounds?.find((s) => s.id === activeImg?.ambient_id) ??
    mem?.ambient_sounds?.[mem.ambient_sounds.length - 1]
  const pendingChoices =
    latestSiblings.length >= 2 &&
    !latestSiblings.some((s) => s.id === selectedId)
      ? latestSiblings
      : []

  const imageIds = new Set(images.map((i) => i.id))
  const byId = new Map(images.map((i) => [i.id, i]))
  const activePathIds = new Set<string>()
  let cursorId: string | undefined = effectivePicked ?? selectedId
  while (cursorId && !activePathIds.has(cursorId)) {
    activePathIds.add(cursorId)
    const parentId = byId.get(cursorId)?.parent_id ?? undefined
    cursorId = parentId && imageIds.has(parentId) ? parentId : undefined
  }
  const byParent = new Map<string, typeof images>()
  for (const img of images) {
    const pKey =
      img.parent_id && imageIds.has(img.parent_id) ? img.parent_id : "__root__"
    const list = byParent.get(pKey) ?? []
    list.push(img)
    byParent.set(pKey, list)
  }
  const treeRows: { img: (typeof images)[number]; level: number }[] = []
  const walkTree = (parentKey: string, level: number) => {
    for (const node of byParent.get(parentKey) ?? []) {
      treeRows.push({ img: node, level })
      walkTree(node.id, level + 1)
    }
  }
  walkTree("__root__", 0)

  return (
    <main className="mx-auto flex max-w-7xl flex-col gap-8 px-4 py-6 md:px-8 md:py-10">
      <header className="relative overflow-hidden rounded-3xl border bg-card/70 px-6 py-8 shadow-sm md:px-10 md:py-10">
        <div className="pointer-events-none absolute -top-24 -right-16 size-72 rounded-full bg-primary/15 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-28 -left-10 size-72 rounded-full bg-amber-300/20 blur-3xl" />
        <div className="relative flex flex-col gap-3">
          <span className="w-fit rounded-full border bg-background/70 px-3 py-1 text-xs text-muted-foreground">
            Aile hafızası · Sentetik anılar
          </span>
          <h1 className="font-heading text-4xl tracking-tight md:text-5xl">
            Live Again
          </h1>
          <p className="max-w-2xl text-base text-muted-foreground">
            Aile büyüklerinizin anlattığı anıları rüya gibi görsellere ve kısa
            bir filme dönüştürün. Birlikte bakın, konuşun, hatırlayın.
          </p>
          <p className="text-xs text-muted-foreground">
            Kişisel bilgiler bu cihazda kalır; dışarıya yalnızca maskelenmiş
            içerik gider.
          </p>
          {error && (
            <p className="w-fit rounded-md bg-destructive/10 px-3 py-1.5 text-sm text-destructive">
              {error}
            </p>
          )}
        </div>
      </header>

      <div className="grid gap-6 lg:grid-cols-[300px_1fr_320px]">
        {/* ---------- Kişi ve anılar ---------- */}
        <aside className="flex flex-col gap-4">
          <Card>
            <CardHeader>
              <CardTitle className="font-heading text-lg">
                Aile büyüğü
              </CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-2 text-sm">
              <div className="flex flex-wrap gap-1">
                {persons.map((p) => (
                  <Button
                    key={p.id}
                    size="sm"
                    variant={p.id === person?.id ? "default" : "outline"}
                    onClick={() => choosePerson(p)}
                  >
                    {p.display_name}
                  </Button>
                ))}
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    setPerson(undefined)
                    setForm(EMPTY_PERSON)
                    setRelText("")
                  }}
                >
                  + Yeni
                </Button>
              </div>
              <Input
                placeholder="Adı soyadı (dışarı gitmez)"
                value={form.display_name}
                onChange={(e) =>
                  setForm({ ...form, display_name: e.target.value })
                }
              />
              <div className="flex gap-2">
                <Input
                  placeholder="Doğum yılı"
                  value={form.birth_year ?? ""}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      birth_year: Number(e.target.value) || null,
                    })
                  }
                />
                <Input
                  placeholder="Memleket (şehir)"
                  value={form.hometown ?? ""}
                  onChange={(e) =>
                    setForm({ ...form, hometown: e.target.value })
                  }
                />
              </div>
              <Textarea
                rows={3}
                placeholder={"Yakınlar: isim=rol\nMehmet=babası"}
                value={relText}
                onChange={(e) => setRelText(e.target.value)}
              />
              <Input
                placeholder="Her zaman gizlenecek kelimeler (virgülle)"
                value={(form.sensitive_terms ?? []).join(", ")}
                onChange={(e) =>
                  setForm({
                    ...form,
                    sensitive_terms: e.target.value
                      .split(",")
                      .map((s) => s.trim())
                      .filter(Boolean),
                  })
                }
              />
              {(["audio", "likeness", "research"] as const).map((k) => (
                <label key={k} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={!!form.consent?.[k]}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        consent: {
                          ...EMPTY_PERSON.consent!,
                          ...form.consent,
                          [k]: e.target.checked,
                        },
                      })
                    }
                  />
                  {k === "audio"
                    ? "Ses yazıya dökülmek üzere fal’a gönderilebilir"
                    : k === "likeness"
                      ? "Referans fotoğrafta yüzler korunsun (üretilen görseller her zaman yumuşatılır)"
                      : "Web araştırması yapılabilir"}
                </label>
              ))}
              <Button onClick={savePerson} disabled={!form.display_name}>
                Kaydet
              </Button>
            </CardContent>
          </Card>

          {person && (
            <Card>
              <CardHeader>
                <CardTitle className="font-heading text-lg">Anılar</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-2">
                {memories.map((m) => (
                  <Button
                    key={m.id}
                    variant={m.id === mem?.id ? "default" : "outline"}
                    className="justify-start"
                    onClick={() => {
                      setMem(m)
                      setBlurLevel(m.blur_level ?? "medium")
                      setMoment(0)
                      setPicked(undefined)
                      void run(() => refresh(m.id))
                    }}
                  >
                    {m.title}
                  </Button>
                ))}
                <Button
                  variant="ghost"
                  onClick={() =>
                    run(async () => {
                      const m = await post<Memory>("/api/memories", {
                        person_id: person.id,
                      })
                      await loadMemories(person.id)
                      setMem(m)
                    })
                  }
                >
                  + Yeni anı
                </Button>
              </CardContent>
            </Card>
          )}
        </aside>

        {/* ---------- Akış ---------- */}
        <section className="flex flex-col gap-4">
          {!mem && (
            <p className="text-sm text-muted-foreground">
              Bir aile büyüğü ve anı seçin.
            </p>
          )}
          {mem && (
            <>
              <Card>
                <CardHeader>
                  <StepTitle n={1}>Anıyı dinle</StepTitle>
                </CardHeader>
                <CardContent className="flex flex-col gap-3 text-sm">
                  <Textarea
                    rows={4}
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    placeholder="Anlattıkları: yer, yıl, kimler vardı, ne giyiyorlardı, hangi sesler, kokular..."
                  />
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      disabled={!text.trim()}
                      onClick={() =>
                        run(async () => {
                          await post(`/api/memories/${mem.id}/inputs/text`, {
                            text,
                          })
                          setText("")
                          await refresh(mem.id)
                        })
                      }
                    >
                      Metni ekle
                    </Button>
                    <label className="cursor-pointer rounded-md border border-input px-3 py-1.5 hover:bg-muted">
                      Video
                      <input
                        type="file"
                        className="hidden"
                        accept="video/*"
                        onChange={(e) => {
                          if (e.target.files?.[0]) {
                            upload("video", e.target.files[0])
                          }
                          e.target.value = ""
                        }}
                      />
                    </label>
                    {job("girdi") === "running" && (
                      <Badge variant="secondary">işleniyor…</Badge>
                    )}
                  </div>
                  <ImageInputs
                    key={`img-${mem.id}`}
                    likenessAllowed={!!person?.consent.likeness}
                    busy={job("girdi") === "running"}
                    onSubmit={async (items, role) => {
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
                      setMem((current) =>
                        current?.id === updated.id ? updated : current
                      )
                    }}
                  />
                  <details className="rounded-xl border bg-muted/30 px-3 py-2">
                    <summary className="cursor-pointer text-sm font-medium">
                      Sesle anlat (isteğe bağlı)
                    </summary>
                    <InterviewAudio
                      key={mem.id}
                      cloudAllowed={!!person?.consent.audio}
                      busy={job("girdi") === "running"}
                      onSubmit={async (file, speaker, local) => {
                        const updated = await uploadInterview(
                          mem.id,
                          file,
                          speaker,
                          local
                        )
                        setMem((current) =>
                          current?.id === updated.id ? updated : current
                        )
                      }}
                    />
                  </details>
                  {mem.jobs?.girdi?.status === "error" && (
                    <p role="alert" className="text-destructive">
                      {mem.jobs.girdi.error}
                    </p>
                  )}
                  {mem.inputs.map((i) => (
                    <div
                      key={i.id}
                      className="grid gap-2 rounded-md bg-muted/40 p-3 md:grid-cols-2"
                    >
                      <div>
                        <div className="mb-1 text-xs text-muted-foreground">
                          Yerelde ({i.kind}){" "}
                          {i.speaker === "facilitator"
                            ? "· Aile üyesinin sorusu"
                            : i.speaker === "narrator"
                              ? "· Anlatıcı"
                              : ""}
                        </div>
                        {i.safe_file && (
                          <img
                            src={media(i.safe_file)}
                            alt=""
                            className="mb-2 max-h-32 rounded"
                          />
                        )}
                        {!!i.segments?.length && i.file ? (
                          <div>
                            <audio
                              controls
                              preload="none"
                              src={media(i.file)}
                              aria-label="Görüşme kaydı"
                            />
                            {i.segments.map((s) => (
                              <button
                                key={s.start}
                                className="block text-left underline"
                                onClick={(event) => {
                                  const player =
                                    event.currentTarget.parentElement?.querySelector(
                                      "audio"
                                    )
                                  if (player) {
                                    player.currentTime = s.start
                                    void player.play().catch(() => {})
                                  }
                                }}
                              >
                                {Math.floor(s.start / 60)}:
                                {String(Math.floor(s.start % 60)).padStart(
                                  2,
                                  "0"
                                )}{" "}
                                · {s.text}
                              </button>
                            ))}
                            {i.processing_seconds ? (
                              <p>
                                İşlem süresi ·{" "}
                                {Math.round(i.processing_seconds)} sn
                              </p>
                            ) : null}
                            {i.candidates?.map((c, index) => (
                              <article key={index}>
                                <button
                                  className="underline"
                                  onClick={() =>
                                    c.memory_id &&
                                    void run(() => refresh(c.memory_id!))
                                  }
                                >
                                  {c.title}
                                </button>
                                <p>{c.summary}</p>
                                {c.contradictions?.map((v, n) => (
                                  <p key={n}>Kontrol edilecek ayrıntı · {v}</p>
                                ))}
                              </article>
                            ))}
                          </div>
                        ) : (
                          <p className="whitespace-pre-wrap">{i.local_text}</p>
                        )}
                      </div>
                      <div>
                        <div className="mb-1 flex items-center justify-between gap-2 text-xs text-muted-foreground">
                          <span>
                            {i.speaker === "facilitator"
                              ? "Anı kartından hariç"
                              : "Maskelenmiş metin"}
                          </span>
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            className="h-6 px-2 text-xs text-muted-foreground hover:text-destructive"
                            onClick={() =>
                              run(async () => {
                                const updated = await api<Memory>(
                                  `/api/memories/${mem.id}/inputs/${i.id}`,
                                  { method: "DELETE" }
                                )
                                setMem((current) =>
                                  current?.id === updated.id ? updated : current
                                )
                              })
                            }
                          >
                            Kaldır
                          </Button>
                        </div>
                        <p className="whitespace-pre-wrap">{i.redacted_text}</p>
                        <div className="mt-1 flex flex-wrap gap-1">
                          {i.image_role && (
                            <Badge variant="outline">
                              {IMAGE_ROLE_LABELS[i.image_role as ImageRole] ??
                                i.image_role}
                            </Badge>
                          )}
                          {i.findings.map((f) => (
                            <Badge key={f.type} variant="outline">
                              {f.type} ×{f.count}
                            </Badge>
                          ))}
                          {i.note && (
                            <Badge variant="secondary">{i.note}</Badge>
                          )}
                        </div>
                      </div>
                    </div>
                  ))}
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <StepTitle n={2}>Anı kartı</StepTitle>
                  <Button
                    size="sm"
                    disabled={
                      (!mem.inputs.length && !text.trim()) ||
                      job("kart") === "running"
                    }
                    title={
                      !mem.inputs.length && !text.trim()
                        ? "Önce yukarıya anıyı yazın"
                        : undefined
                    }
                    onClick={() =>
                      run(async () => {
                        // Kutuda eklenmemiş metin varsa önce onu ekle
                        if (text.trim()) {
                          await post(`/api/memories/${mem.id}/inputs/text`, {
                            text,
                          })
                          setText("")
                        }
                        setMem(
                          await post<Memory>(`/api/memories/${mem.id}/card`)
                        )
                      })
                    }
                  >
                    {job("kart") === "running"
                      ? "Hazırlanıyor…"
                      : card
                        ? "Yenile"
                        : "Oluştur"}
                  </Button>
                </CardHeader>
                {card && (
                  <CardContent className="flex flex-col gap-2 text-sm">
                    <p className="text-lg font-medium">
                      {card.title}{" "}
                      <span className="text-sm text-muted-foreground">
                        · {card.era_label} · {card.place}
                      </span>
                    </p>
                    <p>{restore(card.scene, tok)}</p>
                    <p className="text-muted-foreground">
                      Duygu: {card.emotion} · Sesler: {card.sensory?.sounds} ·
                      Kokular: {card.sensory?.smells}
                    </p>
                    {mem.research?.era_notes_tr && (
                      <p className="italic">{mem.research.era_notes_tr}</p>
                    )}
                    <div className="flex flex-wrap gap-1">
                      {mem.research?.sources?.map((s) => (
                        <a
                          key={s.url}
                          href={s.url}
                          target="_blank"
                          rel="noreferrer"
                        >
                          <Badge variant="outline">{s.title}</Badge>
                        </a>
                      ))}
                    </div>
                    <CardSpeech
                      key={JSON.stringify([
                        mem.id,
                        card.narration,
                        card.follow_up_questions,
                      ])}
                      memoryId={mem.id}
                      card={card}
                      tokens={tok}
                      onSettled={() => void run(() => refresh(mem.id))}
                    />
                  </CardContent>
                )}
              </Card>

              {card && (
                <Card>
                  <CardHeader className="flex flex-row items-center justify-between">
                    <CardTitle className="text-base">
                      Ortam sesi (görselsiz)
                    </CardTitle>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={
                        (!mem.inputs.length && !card) ||
                        job("ortam_sesi") === "running"
                      }
                      onClick={() =>
                        act("ambient", { duration: 15, muffled: true })
                      }
                    >
                      {job("ortam_sesi") === "running"
                        ? "Üretiliyor…"
                        : "Ortam sesi üret"}
                    </Button>
                  </CardHeader>
                  {(mem.ambient_sounds?.length ?? 0) > 0 && (
                    <CardContent className="flex flex-col gap-3 text-sm">
                      {mem.ambient_sounds?.map((s) => (
                        <div
                          key={s.id}
                          className="flex flex-col gap-1.5 rounded-md bg-muted/40 p-3"
                        >
                          {s.description_tr && (
                            <div className="text-xs font-medium">
                              {s.description_tr}
                            </div>
                          )}
                          <audio
                            src={media(s.url)}
                            controls
                            loop
                            className="w-full"
                          />
                          {(s.layers?.length ?? 0) > 0 && (
                            <div className="flex flex-wrap gap-1">
                              {s.layers?.map((layer) => (
                                <Badge key={layer} variant="outline">
                                  {layer}
                                </Badge>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </CardContent>
                  )}
                </Card>
              )}

              {card && (
                <Card>
                  <CardHeader>
                    <StepTitle n={3}>Görseller</StepTitle>
                  </CardHeader>
                  <CardContent className="flex flex-col gap-3 text-sm">
                    <div className="flex flex-wrap gap-2">
                      {card.moments?.map((m, i) => (
                        <Button
                          key={i}
                          size="sm"
                          variant={i === moment ? "default" : "outline"}
                          onClick={() => {
                            setMoment(i)
                            setPicked(undefined)
                          }}
                        >
                          {i + 1}. {m.caption}
                        </Button>
                      ))}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {Object.entries(config?.styles ?? {}).map(
                        ([k, label]) => (
                          <Button
                            key={k}
                            size="sm"
                            variant={k === style ? "secondary" : "ghost"}
                            title={label}
                            onClick={() => setStyle(k)}
                          >
                            {label.split(":")[0]}
                          </Button>
                        )
                      )}
                      <Button
                        disabled={job("taslak") === "running"}
                        onClick={() =>
                          act("drafts", {
                            style,
                            blur_level: blurLevel,
                            moment,
                            count: 4,
                            ref_input_ids: selectedRefIds,
                          })
                        }
                      >
                        {job("taslak") === "running"
                          ? "Üretiliyor…"
                          : "4 taslak üret"}
                      </Button>
                      <Button
                        variant="outline"
                        disabled={job("video") === "running"}
                        onClick={() =>
                          act("videos/direct", {
                            moment,
                            style,
                            blur_level: blurLevel,
                            motion_hint: motionHint,
                            ref_input_ids: selectedRefIds,
                          })
                        }
                      >
                        {job("video") === "running"
                          ? "Video üretiliyor…"
                          : "Doğrudan video üret"}
                      </Button>
                    </div>
                    {(() => {
                      const imageRefs = mem.inputs.filter(
                        (i) => i.kind === "image" && i.safe_file
                      )
                      if (!imageRefs.length) return null
                      return (
                        <div className="flex flex-col gap-1.5 rounded-md bg-muted/30 p-2">
                          <div className="flex items-center justify-between text-xs text-muted-foreground">
                            <span>
                              Referans fotoğraflar ({selectedRefIds.length}/
                              {imageRefs.length})
                            </span>
                            <span>Seçili olanlar taslaklara yön verir</span>
                          </div>
                          <div className="flex flex-wrap gap-2">
                            {imageRefs.map((ref) => {
                              const active = selectedRefIds.includes(ref.id)
                              return (
                                <button
                                  key={ref.id}
                                  type="button"
                                  onClick={() =>
                                    setSelectedRefIds((prev) =>
                                      prev.includes(ref.id)
                                        ? prev.filter((id) => id !== ref.id)
                                        : [...prev, ref.id]
                                    )
                                  }
                                  className={`overflow-hidden rounded border-2 p-0.5 ${
                                    active
                                      ? "border-primary"
                                      : "border-transparent opacity-50"
                                  }`}
                                  title={
                                    ref.caption_local ||
                                    IMAGE_ROLE_LABELS[
                                      (ref.image_role as ImageRole) ??
                                        "atmosphere"
                                    ]
                                  }
                                >
                                  <img
                                    src={media(ref.safe_file!)}
                                    alt=""
                                    className="h-12 w-16 rounded object-cover"
                                  />
                                  {ref.caption_local && (
                                    <div className="max-w-16 truncate px-0.5 pt-0.5 text-[10px] text-muted-foreground">
                                      {ref.caption_local}
                                    </div>
                                  )}
                                </button>
                              )
                            })}
                          </div>
                        </div>
                      )
                    })()}
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs text-muted-foreground">
                        Bulanıklık:
                      </span>
                      {Object.entries(config?.blur_levels ?? {}).map(
                        ([k, label]) => (
                          <Button
                            key={k}
                            size="sm"
                            variant={k === blurLevel ? "secondary" : "ghost"}
                            title={label}
                            onClick={() =>
                              setBlurLevel(k as "light" | "medium" | "heavy")
                            }
                          >
                            {label.split(":")[0]}
                          </Button>
                        )
                      )}
                    </div>
                    {activeSound && (
                      <div className="flex flex-col gap-1.5 rounded-md bg-muted/40 p-2.5">
                        <div className="text-xs text-muted-foreground">
                          Sahne ortam sesi:{" "}
                          {activeSound.description_tr || "Aktif anı sesi"}
                        </div>
                        <audio
                          key={activeSound.id}
                          src={media(activeSound.url)}
                          controls
                          loop
                          className="w-full"
                        />
                      </div>
                    )}
                    {pendingChoices.length >= 2 && (
                      <div className="flex flex-col gap-2 rounded-lg border border-primary/30 bg-primary/5 p-3">
                        <div className="text-xs font-medium">
                          Hangisi hatıranıza daha yakın? (Seçiminizden devam
                          edilecek)
                        </div>
                        <div className="grid gap-3 md:grid-cols-3">
                          {pendingChoices.map((img) => (
                            <div
                              key={img.id}
                              className="flex flex-col gap-1.5 overflow-hidden rounded-md border bg-background p-2"
                            >
                              <div className="relative overflow-hidden rounded">
                                <img
                                  src={media(img.url)}
                                  alt=""
                                  className="aspect-video w-full object-cover"
                                />
                                <SyntheticBadge />
                              </div>
                              <div className="text-xs font-medium">
                                {img.branch_label || "Alternatif"}
                              </div>
                              <Button
                                size="sm"
                                onClick={() => {
                                  setPicked(img.id)
                                  act(`select/${moment}`, { image_id: img.id })
                                }}
                              >
                                Bunu seç
                              </Button>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                    <div className="grid grid-cols-2 gap-2 md:grid-cols-3">
                      {images.map((img) => (
                        <button
                          key={img.id}
                          onClick={() => setPicked(img.id)}
                          className={`relative overflow-hidden rounded-md border-2 text-left ${effectivePicked === img.id ? "border-primary" : mem.selected?.[moment] === img.id ? "border-primary/40" : "border-transparent"}`}
                        >
                          <img
                            src={media(img.url)}
                            alt="Sentetik anı görseli"
                            className="aspect-video w-full object-cover"
                          />
                          <SyntheticBadge />
                          {img.branch_label && (
                            <div className="px-1.5 pt-1 text-[11px] font-medium">
                              {img.branch_label}
                            </div>
                          )}
                          {img.feedback && (
                            <div className="p-1 text-xs text-muted-foreground">
                              “{img.feedback}”
                            </div>
                          )}
                        </button>
                      ))}
                    </div>
                    {effectivePicked && (
                      <div className="flex flex-col gap-2">
                        <Textarea
                          rows={2}
                          value={feedback}
                          onChange={(e) => setFeedback(e.target.value)}
                          placeholder="Düzeltmesi: “Ceketi deriydi, yanımızda sırt çantası vardı…”"
                        />
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs text-muted-foreground">
                            Dallanma:
                          </span>
                          {(
                            [
                              ["auto", "Otomatik"],
                              ["single", "Tek"],
                              ["divergent", "Alternatifler"],
                            ] as const
                          ).map(([mKey, mLabel]) => (
                            <Button
                              key={mKey}
                              size="sm"
                              variant={
                                refineMode === mKey ? "secondary" : "ghost"
                              }
                              onClick={() => setRefineMode(mKey)}
                            >
                              {mLabel}
                            </Button>
                          ))}
                          {mem.inputs.some(
                            (i) => i.kind === "image" && i.safe_file
                          ) && (
                            <Button
                              type="button"
                              size="sm"
                              variant={useRefsInRefine ? "secondary" : "ghost"}
                              disabled={selectedRefIds.length === 0}
                              onClick={() => setUseRefsInRefine((v) => !v)}
                            >
                              {useRefsInRefine
                                ? `Referans fotoğraflar ekli (${selectedRefIds.length})`
                                : "Referans fotoğrafları düzeltmeye ekle"}
                            </Button>
                          )}
                        </div>
                        <Input
                          value={motionHint}
                          onChange={(e) => setMotionHint(e.target.value)}
                          placeholder="Video hareket notu (isteğe bağlı): ör. rüzgar yaprakları sallasın…"
                        />
                        <div className="flex flex-wrap gap-2">
                          <Button
                            variant="outline"
                            disabled={
                              !feedback.trim() || job("duzeltme") === "running"
                            }
                            onClick={() => {
                              act("refine", {
                                image_id: effectivePicked,
                                moment,
                                feedback,
                                blur_level: blurLevel,
                                mode: refineMode,
                                ref_input_ids: useRefsInRefine
                                  ? selectedRefIds
                                  : [],
                              })
                              setPicked(undefined)
                              setFeedback("")
                            }}
                          >
                            {job("duzeltme") === "running"
                              ? "Düzeltiliyor…"
                              : "Düzelt"}
                          </Button>
                          <Button
                            variant="outline"
                            onClick={() =>
                              act(`select/${moment}`, {
                                image_id: effectivePicked,
                              })
                            }
                          >
                            Bu anı için seç
                          </Button>
                          <Button
                            disabled={job("video") === "running"}
                            onClick={() =>
                              act("animate", {
                                image_id: effectivePicked,
                                moment,
                                motion_hint: motionHint,
                                blur_level: blurLevel,
                              })
                            }
                          >
                            {job("video") === "running"
                              ? "Canlanıyor… (~1 dk)"
                              : "Canlandır"}
                          </Button>
                        </div>
                      </div>
                    )}
                    {treeRows.length > 0 && (
                      <details className="rounded-md bg-muted/30 p-2 text-xs">
                        <summary className="cursor-pointer font-medium">
                          Zihin akışı ağacı ({treeRows.length} düğüm)
                        </summary>
                        <div className="mt-2 flex flex-col gap-1">
                          {treeRows.map(({ img, level }) => (
                            <button
                              key={img.id}
                              type="button"
                              onClick={() => setPicked(img.id)}
                              style={{ paddingLeft: `${level * 14 + 6}px` }}
                              className={`flex items-center gap-2 rounded py-1 pr-2 text-left hover:bg-muted ${
                                effectivePicked === img.id
                                  ? "bg-muted font-medium"
                                  : ""
                              } ${
                                activePathIds.has(img.id)
                                  ? "border-l-2 border-primary"
                                  : ""
                              }`}
                            >
                              <span>
                                {img.kind === "draft"
                                  ? "Taslak"
                                  : img.branch_label || "Düzeltme"}
                              </span>
                              {img.feedback && (
                                <span className="truncate text-muted-foreground">
                                  · “{img.feedback}”
                                </span>
                              )}
                              {selectedId === img.id ? (
                                <Badge variant="secondary">Seçili</Badge>
                              ) : (
                                activePathIds.has(img.id) && (
                                  <Badge variant="outline">Aktif yol</Badge>
                                )
                              )}
                            </button>
                          ))}
                        </div>
                      </details>
                    )}
                  </CardContent>
                </Card>
              )}

              {card && (
                <Card>
                  <CardHeader className="flex flex-row items-center justify-between gap-2">
                    <StepTitle n={4}>Anı filmi</StepTitle>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        variant="outline"
                        disabled={!mem.inputs.length || job("video") === "running"}
                        onClick={() =>
                          act("videos/direct", {
                            moment,
                            style,
                            blur_level: blurLevel,
                            motion_hint: motionHint,
                            ref_input_ids: selectedRefIds,
                          })
                        }
                      >
                        {job("video") === "running"
                          ? "Video üretiliyor…"
                          : "Doğrudan video üret"}
                      </Button>
                      <Button
                        disabled={!mem.videos.length || job("film") === "running"}
                        onClick={() => act("film")}
                      >
                        {job("film") === "running"
                          ? "Birleştiriliyor…"
                          : "Filmi oluştur"}
                      </Button>
                    </div>
                  </CardHeader>
                  <CardContent className="flex flex-col gap-3 text-sm">
                    {mem.film?.url && (
                      <div className="relative">
                        <video
                          key={mem.film.url}
                          src={media(mem.film.url)}
                          controls
                          className="w-full rounded-md"
                        />
                        <SyntheticBadge />
                      </div>
                    )}
                    <div className="grid grid-cols-2 gap-2 md:grid-cols-3">
                      {mem.videos.map((v) => (
                        <div key={v.id} className="relative flex flex-col gap-1">
                          <video
                            src={media(v.url)}
                            controls
                            className="w-full rounded-md"
                          />
                          <SyntheticBadge />
                          {v.source === "direct" && (
                            <Badge variant="secondary" className="w-fit text-[10px]">
                              Doğrudan
                            </Badge>
                          )}
                        </div>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              )}
              {Object.entries(mem.jobs ?? {})
                .filter(([, j]) => j.status === "error")
                .map(([k, j]) => (
                  <p key={k} className="text-sm text-destructive">
                    {k}: {j.error}
                  </p>
                ))}
            </>
          )}
        </section>

        {/* ---------- Dışarı giden veri ---------- */}
        <aside className="flex flex-col gap-4">
          {mem && (
            <Card>
              <CardHeader>
                <CardTitle className="font-heading text-lg">
                  Dışarı giden veri
                </CardTitle>
                <p className="text-xs text-muted-foreground">
                  Toplam maliyet ${mem.cost_usd.toFixed(3)} ·{" "}
                  {mem.egress.length} gönderim
                </p>
              </CardHeader>
              <CardContent className="flex max-h-[70vh] flex-col gap-2 overflow-auto text-xs">
                {[...mem.egress].reverse().map((e, i) => (
                  <details key={i} className="rounded bg-muted/40 p-2">
                    <summary className="cursor-pointer">
                      <span className="font-medium">{e.purpose}</span> ·{" "}
                      <span className="text-muted-foreground">
                        {e.endpoint}
                      </span>
                    </summary>
                    <pre className="mt-1 break-words whitespace-pre-wrap">
                      {e.preview}
                    </pre>
                    {e.files.length > 0 && (
                      <div>Dosya: {e.files.join(", ")}</div>
                    )}
                  </details>
                ))}
              </CardContent>
            </Card>
          )}
        </aside>
      </div>
    </main>
  )
}

/** Görsel ve filmlerin gerçek fotoğraf olmadığını her zaman gösterir. */
function SyntheticBadge() {
  return (
    <span className="pointer-events-none absolute top-1.5 left-1.5 rounded bg-black/55 px-1.5 py-0.5 text-[10px] font-medium tracking-wide text-white">
      Sentetik anı
    </span>
  )
}

/** Numaralı adım başlığı. */
function StepTitle({ n, children }: { n: number; children: React.ReactNode }) {
  return (
    <CardTitle className="flex items-center gap-3 font-heading text-xl">
      <span className="grid size-8 shrink-0 place-items-center rounded-full bg-primary/12 font-sans text-sm font-semibold text-primary">
        {n}
      </span>
      {children}
    </CardTitle>
  )
}
