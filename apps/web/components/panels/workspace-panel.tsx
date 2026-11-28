"use client"

import { useState } from "react"
import {
  IconAlignLeft,
  IconMaximize,
  IconMicrophone,
  IconMovie,
  IconPhoto,
  IconSparkles,
  IconTrash,
  IconVideo,
  IconVolume,
} from "@tabler/icons-react"

import { CardSpeech } from "@/components/card-speech"
import {
  IMAGE_ROLE_LABELS,
  ImageInputs,
  type ImageRole,
  type StagedImageUpload,
} from "@/components/image-inputs"
import { InterviewAudio } from "@/components/interview-audio"
import { MistPanel } from "@/components/sky/mist-panel"
import { media, type Config, type Memory, type Person } from "@/lib/api/client"
import { Badge } from "@workspace/ui/components/badge"
import { Button } from "@workspace/ui/components/button"
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@workspace/ui/components/tabs"
import { Textarea } from "@workspace/ui/components/textarea"

export type WorkspaceTab = "ekle" | "gorseller" | "film"
type InputMode = "text" | "image" | "audio" | "video"

export function WorkspacePanel({
  mem,
  person,
  config,
  tab,
  onTabChange,
  text,
  onTextChange,
  style,
  onStyleChange,
  blurLevel,
  onBlurLevelChange,
  moment,
  onMomentChange,
  picked,
  onPick,
  feedback,
  onFeedbackChange,
  refineMode,
  onRefineModeChange,
  selectedRefIds,
  onToggleRefId,
  useRefsInRefine,
  onToggleUseRefsInRefine,
  videoMode,
  onVideoModeChange,
  onAddText,
  onUploadVideo,
  onUploadImages,
  onUploadAudio,
  onDeleteInput,
  onBuildCard,
  onGenerateDrafts,
  onRefine,
  onSelectImage,
  onAnimate,
  onMakeAmbient,
  onMakeFilm,
  onPreviewImage,
  onRefresh,
  onClose,
}: {
  mem: Memory
  person?: Person
  config?: Config
  tab: WorkspaceTab
  onTabChange: (tab: WorkspaceTab) => void
  text: string
  onTextChange: (val: string) => void
  style: string
  onStyleChange: (val: string) => void
  blurLevel: "light" | "medium" | "heavy"
  onBlurLevelChange: (val: "light" | "medium" | "heavy") => void
  moment: number
  onMomentChange: (val: number) => void
  picked?: string
  onPick: (id?: string) => void
  feedback: string
  onFeedbackChange: (val: string) => void
  refineMode: "auto" | "single" | "divergent"
  onRefineModeChange: (val: "auto" | "single" | "divergent") => void
  selectedRefIds: string[]
  onToggleRefId: (id: string) => void
  useRefsInRefine: boolean
  onToggleUseRefsInRefine: () => void
  onAddText: () => Promise<void>
  onUploadVideo: (file: File) => Promise<void>
  onUploadImages: (items: StagedImageUpload[], role: ImageRole) => Promise<void>
  onUploadAudio: (
    file: File,
    speaker: "narrator" | "facilitator",
    local: boolean
  ) => Promise<void>
  onDeleteInput: (inputId: string) => Promise<void>
  onBuildCard: () => Promise<void>
  onGenerateDrafts: () => Promise<void>
  onRefine: (imageId: string, imgMoment: number) => Promise<void>
  onSelectImage: (imageId: string, imgMoment: number) => Promise<void>
  onAnimate: (imageId: string, imgMoment: number) => Promise<void>
  videoMode: "short" | "story30"
  onVideoModeChange: (mode: "short" | "story30") => void
  onMakeAmbient: () => Promise<void>
  onMakeFilm: () => Promise<void>
  onPreviewImage?: (src: string) => void
  onRefresh: () => void
  onClose: () => void
}) {
  const [inputMode, setInputMode] = useState<InputMode>("text")
  const job = (name: string) => mem.jobs?.[name]?.status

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
  const activeSound =
    mem.ambient_sounds?.find((s) => s.id === activeImg?.ambient_id) ??
    mem.ambient_sounds?.[mem.ambient_sounds.length - 1]

  const latestRoundId =
    [...images].reverse().find((i) => i.kind === "refine" && i.round_id)
      ?.round_id ?? ""
  const latestSiblings = latestRoundId
    ? images.filter((i) => i.kind === "refine" && i.round_id === latestRoundId)
    : []
  const pendingChoices =
    latestSiblings.length >= 2 &&
    !latestSiblings.some((s) => s.id === selectedId)
      ? latestSiblings
      : []

  const imageRefs = mem.inputs.filter((i) => i.kind === "image" && i.safe_file)
  const errorJobs = Object.entries(mem.jobs ?? {}).filter(
    ([, j]) => j.status === "error"
  )

  return (
    <MistPanel
      title={card?.title || mem.title}
      subtitle={
        card
          ? [card.era_label, card.place].filter(Boolean).join(" · ")
          : `${mem.inputs.length} girdi`
      }
      onClose={onClose}
      footer={
        errorJobs.length > 0 ? (
          <div className="flex flex-col gap-1 text-xs text-destructive">
            {errorJobs.map(([k, j]) => (
              <span key={k}>
                {k}: {j.error}
              </span>
            ))}
          </div>
        ) : undefined
      }
    >
      <Tabs
        value={tab}
        onValueChange={(v) => onTabChange(v as WorkspaceTab)}
        className="w-full"
      >
        <TabsList className="mb-3 grid w-full grid-cols-3 rounded-full bg-secondary/70 p-1">
          <TabsTrigger value="ekle" className="rounded-full text-xs">
            1. Ekle
          </TabsTrigger>
          <TabsTrigger
            value="gorseller"
            disabled={!card}
            className="rounded-full text-xs"
          >
            2. Görsel
          </TabsTrigger>
          <TabsTrigger
            value="film"
            disabled={!card}
            className="rounded-full text-xs"
          >
            3. Film
          </TabsTrigger>
        </TabsList>

        {/* ---------------- SEKME 1: EKLE ---------------- */}
        <TabsContent value="ekle" className="flex flex-col gap-4">
          {/* Girdi türü seçici */}
          <div className="grid grid-cols-4 gap-1.5">
            {(
              [
                ["text", "Metin", IconAlignLeft],
                ["image", "Fotoğraf", IconPhoto],
                ["audio", "Ses", IconMicrophone],
                ["video", "Video", IconVideo],
              ] as const
            ).map(([mode, label, Icon]) => (
              <Button
                key={mode}
                type="button"
                size="sm"
                variant={inputMode === mode ? "default" : "outline"}
                onClick={() => setInputMode(mode)}
                className="h-9 gap-1 rounded-xl text-xs"
              >
                <Icon className="size-3.5 shrink-0" />
                {label}
              </Button>
            ))}
          </div>

          {inputMode === "text" && (
            <div className="flex flex-col gap-2">
              <Textarea
                rows={3}
                value={text}
                onChange={(e) => onTextChange(e.target.value)}
                placeholder="Anıyı anlat: yer, yıl, kimler vardı, sesler, kokular…"
                className="bg-white/70"
              />
              <Button
                size="sm"
                disabled={!text.trim() || job("girdi") === "running"}
                onClick={onAddText}
                className="self-end rounded-full"
              >
                Metni ekle
              </Button>
            </div>
          )}

          {inputMode === "image" && (
            <ImageInputs
              key={`img-${mem.id}`}
              likenessAllowed={!!person?.consent.likeness}
              busy={job("girdi") === "running"}
              onSubmit={onUploadImages}
            />
          )}

          {inputMode === "audio" && (
            <InterviewAudio
              key={mem.id}
              cloudAllowed={!!person?.consent.audio}
              busy={job("girdi") === "running"}
              onSubmit={onUploadAudio}
            />
          )}

          {inputMode === "video" && (
            <label className="flex cursor-pointer flex-col items-center gap-1.5 rounded-2xl border border-dashed border-border bg-white/50 p-5 text-center text-xs transition-colors hover:bg-white/75">
              <IconVideo className="size-6 text-muted-foreground" />
              <span className="font-medium text-foreground">
                Video dosyası seç (yerelde kareler ayrılır, video buluta çıkmaz)
              </span>
              <input
                type="file"
                className="hidden"
                accept="video/*"
                onChange={(e) => {
                  const file = e.target.files?.[0]
                  if (file) void onUploadVideo(file)
                  e.target.value = ""
                }}
              />
            </label>
          )}

          {/* Eklenen girdiler (sade liste) */}
          {mem.inputs.length === 0 ? (
            <p className="rounded-2xl bg-white/50 px-3.5 py-2.5 text-center text-[11px] text-muted-foreground">
              Metin, fotoğraf, ses veya video ekleyip ardından{" "}
              <strong className="font-medium text-foreground">
                Sahneyi hazırla
              </strong>{" "}
              düğmesine basın.
            </p>
          ) : (
            <div className="flex flex-col gap-2">
              <div className="text-[11px] font-medium tracking-wide text-muted-foreground uppercase">
                Eklenenler ({mem.inputs.length})
              </div>
              {mem.inputs.map((i) => (
                <div
                  key={i.id}
                  className="flex items-start justify-between gap-2.5 rounded-2xl bg-white/55 p-2.5 text-xs"
                >
                  <div className="flex min-w-0 flex-1 items-start gap-2.5">
                    {i.safe_file && (
                      <img
                        src={media(i.safe_file)}
                        alt=""
                        className="size-11 shrink-0 rounded-lg object-cover"
                      />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1">
                        <Badge variant="outline" className="text-[10px]">
                          {i.kind}
                        </Badge>
                        {i.image_role && (
                          <Badge variant="secondary" className="text-[10px]">
                            {IMAGE_ROLE_LABELS[i.image_role as ImageRole] ??
                              i.image_role}
                          </Badge>
                        )}
                        {i.findings.length > 0 && (
                          <Badge variant="outline" className="text-[10px]">
                            {i.findings.reduce((s, f) => s + f.count, 0)} maske
                          </Badge>
                        )}
                      </div>
                      <p className="mt-1 line-clamp-2 text-foreground/85">
                        {i.local_text || i.caption_local || i.note || "Medya"}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    aria-label="Girdiyi kaldır"
                    onClick={() => void onDeleteInput(i.id)}
                    className="grid size-7 shrink-0 place-items-center rounded-full text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                  >
                    <IconTrash className="size-3.5" />
                  </button>
                </div>
              ))}
            </div>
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
        </TabsContent>

        {/* ---------------- SEKME 2: GÖRSELLER ---------------- */}
        <TabsContent value="gorseller" className="flex flex-col gap-3.5">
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
                        const hasImg = mem.images.some((i) => i.moment === idx)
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

              {/* Stil & Bulanıklık + Tek Görsel Üretimi */}
              <div className="flex flex-col gap-2.5 rounded-2xl border border-border/50 bg-white/70 p-3">
                <div className="flex flex-col gap-1">
                  <span className="text-[11px] font-medium text-muted-foreground">
                    Görsel stili
                  </span>
                  <div className="grid grid-cols-3 gap-1 rounded-xl bg-foreground/[0.06] p-1">
                    {Object.entries(config?.styles ?? {}).map(([k, label]) => (
                      <button
                        key={k}
                        type="button"
                        onClick={() => onStyleChange(k)}
                        className={`truncate rounded-lg px-2 py-1.5 text-xs font-medium transition-all ${
                          k === style
                            ? "bg-primary text-primary-foreground shadow-xs"
                            : "text-foreground/75 hover:bg-white/60 hover:text-foreground"
                        }`}
                      >
                        {label.split(":")[0]}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="flex flex-col gap-1">
                  <span className="text-[11px] font-medium text-muted-foreground">
                    Yumuşatma
                  </span>
                  <div className="grid grid-cols-3 gap-1 rounded-xl bg-foreground/[0.06] p-1">
                    {Object.entries(config?.blur_levels ?? {}).map(
                      ([k, label]) => (
                        <button
                          key={k}
                          type="button"
                          onClick={() =>
                            onBlurLevelChange(k as "light" | "medium" | "heavy")
                          }
                          className={`truncate rounded-lg px-2 py-1.5 text-xs font-medium transition-all ${
                            k === blurLevel
                              ? "bg-primary text-primary-foreground shadow-xs"
                              : "text-foreground/75 hover:bg-white/60 hover:text-foreground"
                          }`}
                        >
                          {label.split(":")[0]}
                        </button>
                      )
                    )}
                  </div>
                </div>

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
                  <div className="grid grid-cols-2 gap-2">
                    {pendingChoices.map((img) => (
                      <div
                        key={img.id}
                        className="flex flex-col gap-1.5 rounded-xl bg-white/80 p-1.5"
                      >
                        <div className="relative overflow-hidden rounded-lg">
                          <img
                            src={media(img.url)}
                            alt="Sentetik anı görseli"
                            className="aspect-video w-full object-cover"
                          />
                          <span className="absolute top-1 left-1 rounded bg-black/55 px-1.5 py-0.5 text-[9px] text-white">
                            Sentetik anı
                          </span>
                        </div>
                        <Button
                          size="sm"
                          variant="secondary"
                          className="h-7 rounded-full text-xs"
                          onClick={() => {
                            onPick(img.id)
                            void onSelectImage(img.id, img.moment)
                          }}
                        >
                          {img.branch_label || "Bunu seç"}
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
                    onClick={() => onPreviewImage?.(media(activeImg.url))}
                    className="group relative overflow-hidden rounded-xl text-left focus-visible:outline-none"
                    title="Tam ekran görüntüle"
                  >
                    <img
                      src={media(activeImg.url)}
                      alt="Sentetik anı görseli"
                      className="aspect-video w-full cursor-zoom-in object-cover transition-transform duration-300 group-hover:scale-[1.02]"
                    />
                    <span className="absolute top-2 left-2 rounded-full bg-black/55 px-2 py-0.5 text-[10px] text-white">
                      Sentetik anı
                    </span>
                    <span className="absolute right-2 bottom-2 grid size-7 place-items-center rounded-full bg-black/50 text-white opacity-80 transition-opacity group-hover:opacity-100">
                      <IconMaximize className="size-3.5" />
                    </span>
                  </button>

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
                    <div className="flex rounded-full bg-foreground/[0.06] p-0.5">
                      {(
                        [
                          ["short", "6 sn"],
                          ["story30", "28 sn"],
                        ] as const
                      ).map(([vm, vLabel]) => (
                        <button
                          key={vm}
                          type="button"
                          onClick={() => onVideoModeChange(vm)}
                          className={`rounded-full px-2 py-1 text-[11px] font-medium transition-colors ${
                            videoMode === vm
                              ? "bg-primary text-primary-foreground shadow-2xs"
                              : "text-foreground/70 hover:text-foreground"
                          }`}
                        >
                          {vLabel}
                        </button>
                      ))}
                    </div>
                    <Button
                      size="sm"
                      disabled={job("video") === "running"}
                      className="flex-1 rounded-full text-xs"
                      onClick={() =>
                        void onAnimate(activeImg.id, activeImg.moment)
                      }
                    >
                      <IconMovie className="mr-1 size-3.5" />
                      {job("video") === "running" ? "Canlanıyor…" : "Canlandır"}
                    </Button>
                  </div>

                  <Textarea
                    rows={2}
                    value={feedback}
                    onChange={(e) => onFeedbackChange(e.target.value)}
                    placeholder="Neyi değiştirelim? Örn. “Ceketi deriydi, ışık daha sıcaktı…”"
                    className="bg-white/85 text-xs"
                  />

                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <button
                      type="button"
                      onClick={() =>
                        onRefineModeChange(
                          refineMode === "divergent" ? "single" : "divergent"
                        )
                      }
                      className={`rounded-full px-2.5 py-1 text-[11px] font-medium transition-colors ${
                        refineMode === "divergent"
                          ? "bg-primary text-primary-foreground"
                          : "bg-foreground/[0.06] text-foreground/75 hover:bg-foreground/[0.1]"
                      }`}
                    >
                      {refineMode === "divergent"
                        ? "2 alternatif üret ✓"
                        : "2 alternatif üret"}
                    </button>

                    {imageRefs.length > 0 && (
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
                    )}
                  </div>

                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={!feedback.trim() || job("duzeltme") === "running"}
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
        </TabsContent>

        {/* ---------------- SEKME 3: FİLM ---------------- */}
        <TabsContent value="film" className="flex flex-col gap-4">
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

          {mem.videos.length > 0 ? (
            <div className="grid grid-cols-2 gap-2">
              {mem.videos.map((v) => (
                <div
                  key={v.id}
                  className="relative overflow-hidden rounded-xl bg-white/60"
                >
                  <video
                    src={media(v.url)}
                    controls
                    muted
                    className="aspect-video w-full object-cover"
                  />
                  <span className="pointer-events-none absolute top-1.5 left-1.5 rounded bg-black/55 px-1.5 py-0.5 text-[9px] text-white">
                    Sentetik anı
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="rounded-2xl bg-white/55 p-4 text-center text-xs text-muted-foreground">
              Film oluşturmak için önce Görseller sekmesinden en az bir görseli
              canlandırın.
            </p>
          )}
        </TabsContent>
      </Tabs>
    </MistPanel>
  )
}
