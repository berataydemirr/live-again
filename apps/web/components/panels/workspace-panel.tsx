"use client"

import { type CSSProperties, type FormEvent, useRef, useState } from "react"
import {
  IconArrowUp,
  IconX,
  IconMaximize,
  IconMicrophone,
  IconMovie,
  IconPhoto,
  IconSparkles,
  IconVideo,
  IconVolume,
} from "@tabler/icons-react"

import { PhotoAmbience } from "@/components/photo-ambience"
import { CardSpeech } from "@/components/card-speech"
import { InterviewAudio } from "@/components/interview-audio"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogTitle,
} from "@workspace/ui/components/dialog"
import { PixelAsciiMedia } from "@/components/sky/pixel-ascii-media"
import {
  media,
  type GenImage,
  type Memory,
  type Person,
} from "@/lib/api/client"
import { Button } from "@workspace/ui/components/button"
import { Textarea } from "@workspace/ui/components/textarea"

function hashSeed(value: string): number {
  let hash = 2166136261
  for (let i = 0; i < value.length; i += 1) {
    hash ^= value.charCodeAt(i)
    hash = Math.imul(hash, 16777619)
  }
  return hash >>> 0
}

const JOB_LABELS: Record<string, string> = {
  girdi: "Ekleme",
  kart: "Sahne",
  taslak: "Görsel",
  duzelt: "Düzeltme",
  video: "Canlandırma",
  film: "Film",
  ambient: "Ortam sesi",
}

export function WorkspacePanel({
  origin,
  onReturnFocus,
  error,
  mem,
  person,
  text,
  onTextChange,
  moment,
  onMomentChange,
  picked,
  onPick,
  feedback,
  onFeedbackChange,
  selectedRefIds,
  onToggleRefId,
  useRefsInRefine,
  onToggleUseRefsInRefine,
  onAddText,
  onUploadVideo,
  onUploadImages,
  onUploadAudio,
  onBuildCard,
  onGenerateDrafts,
  onRefine,
  onSelectImage,
  onAnimate,
  onMakeAmbient,
  previewOpen,
  onMuteChange,
  onMakeFilm,
  onPreviewImage,
  onRefresh,
  onClose,
}: {
  origin: { x: number; y: number }
  onReturnFocus: () => void
  error: string
  mem: Memory
  person?: Person
  text: string
  onTextChange: (val: string) => void
  moment: number
  onMomentChange: (val: number) => void
  picked?: string
  onPick: (id?: string) => void
  feedback: string
  onFeedbackChange: (val: string) => void
  selectedRefIds: string[]
  onToggleRefId: (id: string) => void
  useRefsInRefine: boolean
  onToggleUseRefsInRefine: () => void
  onAddText: () => Promise<void>
  onUploadVideo: (file: File) => Promise<void>
  onUploadImages: (files: File[]) => Promise<void>
  onUploadAudio: (
    file: File,
    speaker: "narrator" | "facilitator",
    local: boolean
  ) => Promise<void>
  onBuildCard: () => Promise<void>
  onGenerateDrafts: () => Promise<void>
  onRefine: (imageId: string, imgMoment: number) => Promise<void>
  onSelectImage: (imageId: string, imgMoment: number) => Promise<void>
  onAnimate: (imageId: string, imgMoment: number) => Promise<void>
  onMakeAmbient: () => Promise<void>
  previewOpen: boolean
  onMuteChange: (muted: boolean) => void
  onMakeFilm: () => Promise<void>
  onPreviewImage?: (img: GenImage) => void
  onRefresh: () => void
  onClose: () => void
}) {
  const [audioOpen, setAudioOpen] = useState(false)
  const [sendingText, setSendingText] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState("")
  const photoPicker = useRef<HTMLInputElement>(null)
  const videoPicker = useRef<HTMLInputElement>(null)

  async function importFiles(files: File[], kind: "image" | "video") {
    if (!files.length) return
    if (
      kind === "image" &&
      (files.length > 6 || files.some((file) => file.size > 15 * 1024 * 1024))
    ) {
      setUploadError(
        "En fazla 6 fotoğraf seçin. Her fotoğraf en fazla 15 MB olabilir."
      )
      return
    }
    setUploading(true)
    setUploadError("")
    try {
      if (kind === "image") await onUploadImages(files)
      else await onUploadVideo(files[0]!)
    } catch (e) {
      setUploadError(e instanceof Error ? e.message : "Dosya eklenemedi.")
    } finally {
      setUploading(false)
    }
  }
  const job = (name: string) => mem.jobs?.[name]?.status
  const [dismissed, setDismissed] = useState<Set<string>>(new Set())

  const card = mem.card
  const tok = mem.tokens ?? {}
  const images = (mem.images ?? []).filter((i) => i.moment === moment)
  const selectedId = mem.selected?.[moment] ?? mem.selected?.[String(moment)]
  const effectivePicked =
    (picked && images.some((i) => i.id === picked) ? picked : undefined) ??
    (selectedId && images.some((i) => i.id === selectedId)
      ? selectedId
      : undefined)
  const activeImg =
    images.find((i) => i.id === effectivePicked) ?? images[images.length - 1]
  const photoSound = activeImg?.ambient_id
    ? mem.ambient_sounds?.find((s) => s.id === activeImg.ambient_id)
    : undefined
  const activeSound =
    photoSound ?? mem.ambient_sounds?.[mem.ambient_sounds.length - 1]

  const latestRoundId =
    [...images].reverse().find((i) => i.kind === "refine" && i.round_id)
      ?.round_id ?? ""
  const latestSiblings = latestRoundId
    ? images.filter((i) => i.kind === "refine" && i.round_id === latestRoundId)
    : []
  const latestSiblingIds = new Set(latestSiblings.map((s) => s.id))
  const pendingChoices =
    latestSiblings.length >= 2 &&
    !latestSiblings.some((s) => s.id === selectedId) &&
    !images.some((i) => i.parent_id && latestSiblingIds.has(i.parent_id))
      ? latestSiblings
      : []

  const imageRefs = mem.inputs.filter((i) => i.kind === "image" && i.safe_file)
  const errorJobs = Object.entries(mem.jobs ?? {}).filter(
    ([k, j]) => j.status === "error" && !dismissed.has(`${k}:${j.error}`)
  )

  const inputBusy = uploading || sendingText || job("girdi") === "running"
  async function sendText(event: FormEvent) {
    event.preventDefault()
    if (!text.trim() || inputBusy) return
    setSendingText(true)
    try {
      await onAddText()
    } finally {
      setSendingText(false)
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
    >
      <DialogContent
        aria-describedby={undefined}
        showCloseButton={false}
        onCloseAutoFocus={(event) => {
          event.preventDefault()
          onReturnFocus()
        }}
        style={
          {
            "--editor-x": origin.x + "px",
            "--editor-y": origin.y + "px",
          } as CSSProperties
        }
        className="memory-editor flex max-h-[88dvh] w-[calc(100%-1.5rem)] max-w-3xl flex-col gap-0 overflow-hidden rounded-[1.75rem] bg-[#fbfaf7] p-0 shadow-2xl sm:max-w-3xl"
      >
        <header className="flex shrink-0 items-center justify-between gap-4 px-5 pt-5 pb-3 sm:px-8 sm:pt-7">
          <DialogTitle className="font-heading text-3xl sm:text-4xl">
            Anıyı düzenle
          </DialogTitle>
          <DialogClose asChild>
            <Button
              variant="ghost"
              size="icon"
              className="rounded-full"
              aria-label="Kapat"
            >
              <IconX />
            </Button>
          </DialogClose>
        </header>
        <div className="mist-scroll min-h-0 overflow-y-auto overscroll-contain px-5 pb-5 sm:px-8 sm:pb-8">
          {error && (
            <p role="alert" className="mb-3 text-sm text-destructive">
              {error}
            </p>
          )}
          {errorJobs.length > 0 && (
            <div className="flex flex-col gap-1 text-xs text-destructive">
              {errorJobs.map(([k, j]) => (
                <div key={k} className="flex items-start gap-2">
                  <span className="flex-1">
                    {JOB_LABELS[k] ?? k}: {j.error}
                  </span>
                  <button
                    type="button"
                    aria-label="Uyarıyı kapat"
                    className="rounded-full px-1 text-foreground/50 hover:text-foreground"
                    onClick={() =>
                      setDismissed((prev) =>
                        new Set(prev).add(`${k}:${j.error}`)
                      )
                    }
                  >
                    ×
                  </button>
                </div>
              ))}
            </div>
          )}
          <div className="flex flex-col gap-5">
            <div className="flex flex-col gap-3">
              <form
                onSubmit={sendText}
                className="rounded-3xl border border-stone-300 bg-white p-2 shadow-sm focus-within:border-stone-500 sm:p-3"
              >
                <Textarea
                  aria-label="Anı metni"
                  value={text}
                  onChange={(event) => onTextChange(event.target.value)}
                  readOnly={sendingText}
                  placeholder="Anını anlat…"
                  rows={4}
                  className="min-h-32 resize-none rounded-none border-0 px-3 py-3 text-base shadow-none focus-visible:ring-0 sm:min-h-40 md:text-lg"
                />
                <div className="flex items-center gap-1 pt-2">
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    className="rounded-full"
                    aria-label="Fotoğraf"
                    title="Fotoğraf ekle"
                    disabled={inputBusy}
                    onClick={() => photoPicker.current?.click()}
                  >
                    <IconPhoto />
                  </Button>
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    className="rounded-full"
                    aria-label="Video"
                    title="Video ekle"
                    disabled={inputBusy}
                    onClick={() => videoPicker.current?.click()}
                  >
                    <IconVideo />
                  </Button>
                  <Button
                    type="button"
                    size="icon"
                    variant={audioOpen ? "secondary" : "ghost"}
                    className="ml-auto rounded-full"
                    aria-label="Ses"
                    title="Ses ekle"
                    aria-expanded={audioOpen}
                    aria-controls="editor-audio"
                    onClick={() => setAudioOpen(!audioOpen)}
                  >
                    <IconMicrophone />
                  </Button>
                  <Button
                    type="submit"
                    size="sm"
                    className="h-9 rounded-full px-4"
                    disabled={!text.trim() || inputBusy}
                  >
                    <IconArrowUp />
                    Gönder
                  </Button>
                </div>
              </form>
              <div
                id="editor-audio"
                hidden={!audioOpen}
                className="justify-items-end"
              >
                {audioOpen && (
                  <InterviewAudio
                    cloudAllowed={!!person?.consent.audio}
                    busy={inputBusy}
                    onSubmit={onUploadAudio}
                  />
                )}
              </div>
              <input
                ref={photoPicker}
                hidden
                type="file"
                multiple
                accept="image/jpeg,image/png,image/webp,image/gif,image/bmp,image/tiff"
                onChange={(e) => {
                  const files = Array.from(e.target.files ?? [])
                  e.target.value = ""
                  void importFiles(files, "image")
                }}
              />
              <input
                ref={videoPicker}
                hidden
                type="file"
                accept="video/*"
                onChange={(e) => {
                  const files = Array.from(e.target.files ?? [])
                  e.target.value = ""
                  void importFiles(files, "video")
                }}
              />
              {(uploading || job("girdi") === "running") && (
                <p role="status" className="text-xs text-muted-foreground">
                  Girdi işleniyor…
                </p>
              )}
              {uploadError && (
                <p role="alert" className="text-xs text-destructive">
                  {uploadError}
                </p>
              )}
              {/* Sahne hazırlığı (Anı kutusu duvarı yok, tek net aksiyon) */}
              <div className="flex flex-col gap-2.5 rounded-2xl bg-secondary/45 p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-foreground">
                      {card ? "Sahne hazır" : "Sahneyi hazırla"}
                    </div>
                    <div className="truncate text-[11px] text-muted-foreground">
                      {card
                        ? `${card.moments.length} an · ${card.emotion || "Rüyamsı sahne"}`
                        : "Girdilerden görsel sahneleri çıkarır"}
                    </div>
                  </div>
                  <Button
                    size="sm"
                    disabled={
                      (!mem.inputs.length && !text.trim()) ||
                      job("kart") === "running"
                    }
                    onClick={onBuildCard}
                    className="shrink-0 rounded-full"
                  >
                    <IconSparkles className="mr-1 size-3.5" />
                    {job("kart") === "running"
                      ? "Hazırlanıyor…"
                      : card
                        ? "Yenile"
                        : "Hazırla"}
                  </Button>
                </div>

                {card && (
                  <details className="rounded-xl bg-white/50 px-3 py-2 text-xs">
                    <summary className="cursor-pointer font-medium text-foreground/80">
                      Sesli anlatım ve ortam sesi
                    </summary>
                    <div className="mt-2.5 flex flex-col gap-3">
                      <CardSpeech
                        key={JSON.stringify([
                          mem.id,
                          card.narration,
                          card.follow_up_questions,
                        ])}
                        memoryId={mem.id}
                        card={card}
                        tokens={tok}
                        onSettled={onRefresh}
                      />
                      <div className="flex items-center justify-between gap-2 border-t border-border/40 pt-2">
                        <span className="text-muted-foreground">
                          Dönem ortam sesi
                        </span>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={job("ortam_sesi") === "running"}
                          onClick={onMakeAmbient}
                          className="rounded-full"
                        >
                          <IconVolume className="mr-1 size-3.5" />
                          {job("ortam_sesi") === "running"
                            ? "Üretiliyor…"
                            : "Ortam sesi üret"}
                        </Button>
                      </div>
                      {activeSound && (
                        <audio
                          key={activeSound.id}
                          src={media(activeSound.url)}
                          controls
                          loop
                          className="w-full"
                        />
                      )}
                    </div>
                  </details>
                )}
              </div>
            </div>
            {card && (
              <>
                {/* An seçici: taşmayan kısa sekmeler + tam açıklama kartı */}
                {card.moments.length > 0 && (
                  <div className="flex flex-col gap-2">
                    {card.moments.length > 1 && (
                      <div
                        className="grid gap-1 rounded-xl bg-foreground/[0.06] p-1"
                        style={{
                          gridTemplateColumns: `repeat(${card.moments.length}, minmax(0, 1fr))`,
                        }}
                      >
                        {card.moments.map((_, idx) => {
                          const hasImg = mem.images.some(
                            (i) => i.moment === idx
                          )
                          const isActive = idx === moment
                          return (
                            <button
                              key={idx}
                              type="button"
                              onClick={() => {
                                onMomentChange(idx)
                                onPick(undefined)
                              }}
                              className={`flex items-center justify-center gap-1.5 rounded-lg px-2 py-1.5 text-xs font-medium transition-all ${
                                isActive
                                  ? "bg-primary text-primary-foreground shadow-xs"
                                  : "text-foreground/75 hover:bg-white/60 hover:text-foreground"
                              }`}
                            >
                              <span>An {idx + 1}</span>
                              {hasImg && (
                                <span
                                  className={`size-1.5 rounded-full ${
                                    isActive
                                      ? "bg-primary-foreground/80"
                                      : "bg-primary/65"
                                  }`}
                                />
                              )}
                            </button>
                          )
                        })}
                      </div>
                    )}

                    {card.moments[moment]?.caption && (
                      <div className="flex items-start justify-between gap-2 rounded-2xl border border-border/60 bg-white/75 px-3.5 py-2.5 text-xs leading-relaxed text-foreground/90">
                        <p>{card.moments[moment]!.caption}</p>
                        {moment + 1 < card.moments.length &&
                          images.length > 0 && (
                            <button
                              type="button"
                              onClick={() => {
                                onMomentChange(moment + 1)
                                onPick(undefined)
                              }}
                              className="shrink-0 rounded-full bg-secondary px-2.5 py-1 text-[11px] font-medium text-secondary-foreground hover:bg-secondary/80"
                            >
                              Sonraki an →
                            </button>
                          )}
                      </div>
                    )}
                  </div>
                )}

                {/* Tek Görsel Üretimi */}
                <div className="flex flex-col gap-2.5 rounded-2xl border border-border/50 bg-white/70 p-3">
                  {imageRefs.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {imageRefs.map((ref) => {
                        const active = selectedRefIds.includes(ref.id)
                        return (
                          <button
                            key={ref.id}
                            type="button"
                            onClick={() => onToggleRefId(ref.id)}
                            className={`overflow-hidden rounded-lg border-2 transition-opacity ${
                              active
                                ? "border-primary opacity-100"
                                : "border-transparent opacity-45"
                            }`}
                            title={ref.caption_local || "Referans"}
                          >
                            <img
                              src={media(ref.safe_file!)}
                              alt=""
                              className="h-10 w-14 object-cover"
                            />
                          </button>
                        )
                      })}
                    </div>
                  )}

                  <Button
                    size="sm"
                    variant={images.length > 0 ? "outline" : "default"}
                    disabled={job("taslak") === "running"}
                    onClick={onGenerateDrafts}
                    className="w-full rounded-full"
                  >
                    <IconSparkles className="mr-1.5 size-4" />
                    {job("taslak") === "running"
                      ? "Görsel üretiliyor…"
                      : images.length > 0
                        ? "Yeni varyasyon üret"
                        : "Görsel üret"}
                  </Button>
                </div>

                {/* Bekleyen dallanma seçimi */}
                {pendingChoices.length >= 2 && (
                  <div className="flex flex-col gap-2 rounded-2xl border border-primary/40 bg-primary/10 p-3">
                    <span className="text-xs font-medium">
                      Hangisi hatıranıza daha yakın?
                    </span>
                    <div
                      className={`grid gap-2 ${
                        pendingChoices.length === 3
                          ? "grid-cols-3"
                          : "grid-cols-2"
                      }`}
                    >
                      {pendingChoices.map((img) => (
                        <div
                          key={img.id}
                          className="flex flex-col gap-1.5 rounded-xl bg-white/80 p-1.5"
                        >
                          <button
                            type="button"
                            onClick={() => {
                              onPick(img.id)
                              void onSelectImage(img.id, img.moment)
                            }}
                            className="group relative w-full cursor-pointer overflow-visible text-left focus-visible:outline-none"
                          >
                            <PixelAsciiMedia
                              src={media(img.url)}
                              kind="image"
                              variant="panel"
                              seed={hashSeed(
                                `${mem.id}:${img.moment}:${img.id || img.url}`
                              )}
                              alt="Sentetik anı"
                              className="aspect-video w-full transition-transform duration-300 group-hover:scale-[1.02]"
                              innerOverlay={
                                <span className="pointer-events-none absolute top-1.5 left-1.5 z-10 rounded bg-black/55 px-1.5 py-0.5 text-[9px] text-white">
                                  Sentetik anı
                                </span>
                              }
                            />
                          </button>
                          <Button
                            size="sm"
                            variant="secondary"
                            className="h-7 rounded-full px-2 text-[11px]"
                            title={img.branch_label || "Bunu seç"}
                            onClick={() => {
                              onPick(img.id)
                              void onSelectImage(img.id, img.moment)
                            }}
                          >
                            <span className="truncate">
                              {img.branch_label || "Bunu seç"}
                            </span>
                          </Button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Odaklanan görsel eylemleri */}
                {activeImg && (
                  <div className="flex flex-col gap-2.5 rounded-2xl bg-white/60 p-3">
                    <button
                      type="button"
                      onClick={() => onPreviewImage?.(activeImg)}
                      className="group relative w-full cursor-zoom-in overflow-visible text-left focus-visible:outline-none"
                      title="Tam ekran görüntüle"
                    >
                      <PixelAsciiMedia
                        src={media(activeImg.url)}
                        kind="image"
                        variant="panel"
                        seed={hashSeed(
                          `${mem.id}:${activeImg.moment}:${activeImg.id || activeImg.url}`
                        )}
                        alt="Sentetik anı"
                        className="aspect-video w-full transition-transform duration-300 group-hover:scale-[1.02]"
                        innerOverlay={
                          <>
                            <span className="pointer-events-none absolute top-2 left-2 z-10 rounded-full bg-black/55 px-2 py-0.5 text-[10px] text-white">
                              Sentetik anı
                            </span>
                            <span className="pointer-events-none absolute right-2 bottom-2 z-10 grid size-7 place-items-center rounded-full bg-black/50 text-white opacity-80 transition-opacity group-hover:opacity-100">
                              <IconMaximize className="size-3.5" />
                            </span>
                          </>
                        }
                      />
                    </button>

                    {photoSound?.url && !previewOpen && (
                      <PhotoAmbience
                        key={activeImg.id}
                        src={media(photoSound.url)}
                        onMuteChange={onMuteChange}
                      />
                    )}

                    <div className="flex flex-wrap items-center gap-1.5">
                      {selectedId === activeImg.id ? (
                        <span className="inline-flex h-8 flex-1 items-center justify-center rounded-full bg-accent px-3 text-xs font-medium text-accent-foreground">
                          Seçili ✓
                        </span>
                      ) : (
                        <Button
                          size="sm"
                          variant="outline"
                          className="flex-1 rounded-full text-xs"
                          onClick={() =>
                            void onSelectImage(activeImg.id, activeImg.moment)
                          }
                        >
                          Bu an için seç
                        </Button>
                      )}
                      <Button
                        size="sm"
                        disabled={job("video") === "running"}
                        className="flex-1 rounded-full text-xs"
                        onClick={() =>
                          void onAnimate(activeImg.id, activeImg.moment)
                        }
                      >
                        <IconMovie className="mr-1 size-3.5" />
                        {job("video") === "running"
                          ? "Canlanıyor…"
                          : "Canlandır"}
                      </Button>
                    </div>

                    <Textarea
                      rows={2}
                      value={feedback}
                      onChange={(e) => onFeedbackChange(e.target.value)}
                      placeholder="Neyi değiştirelim? Örn. “Ceketi deriydi, ışık daha sıcaktı…”"
                      className="bg-white/85 text-xs"
                    />

                    {imageRefs.length > 0 && (
                      <div className="flex justify-end">
                        <Button
                          type="button"
                          size="sm"
                          variant={useRefsInRefine ? "secondary" : "ghost"}
                          disabled={selectedRefIds.length === 0}
                          className="h-7 rounded-full text-[11px]"
                          onClick={onToggleUseRefsInRefine}
                        >
                          {useRefsInRefine
                            ? `Ref (${selectedRefIds.length})`
                            : "+ Ref"}
                        </Button>
                      </div>
                    )}

                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={
                        !feedback.trim() || job("duzeltme") === "running"
                      }
                      onClick={() =>
                        void onRefine(activeImg.id, activeImg.moment)
                      }
                      className="w-full rounded-full"
                    >
                      {job("duzeltme") === "running"
                        ? "Düzeltiliyor…"
                        : "Görseli düzelt"}
                    </Button>
                  </div>
                )}
              </>
            )}
            {(mem.videos.length > 0 || mem.film?.url) && (
              <section aria-label="Anı filmi" className="flex flex-col gap-3">
                <Button
                  disabled={!mem.videos.length || job("film") === "running"}
                  onClick={() => void onMakeFilm()}
                  className="w-full rounded-full"
                >
                  <IconMovie className="mr-1.5 size-4" />
                  {job("film") === "running"
                    ? "Film birleştiriliyor…"
                    : mem.film?.url
                      ? "Filmi yeniden oluştur"
                      : "Filmi oluştur"}
                </Button>

                {mem.film?.url && (
                  <div className="relative overflow-hidden rounded-2xl bg-black/5">
                    <video
                      key={mem.film.url}
                      src={media(mem.film.url)}
                      controls
                      className="w-full rounded-2xl"
                    />
                    <span className="pointer-events-none absolute top-2 left-2 rounded-full bg-black/55 px-2 py-0.5 text-[10px] text-white">
                      Sentetik anı
                    </span>
                  </div>
                )}

                {mem.videos.length > 0 && (
                  <div className="grid grid-cols-2 gap-2">
                    {mem.videos.map((v) => (
                      <div
                        key={v.id}
                        className="relative overflow-hidden rounded-xl bg-white/60"
                      >
                        <video
                          src={media(v.url)}
                          controls
                          className="aspect-video w-full object-cover"
                        />
                        <span className="pointer-events-none absolute top-1.5 left-1.5 rounded bg-black/55 px-1.5 py-0.5 text-[9px] text-white">
                          Sentetik anı
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
