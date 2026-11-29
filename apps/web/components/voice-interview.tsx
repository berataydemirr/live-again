"use client"

import { useEffect, useRef, useState } from "react"
import {
  IconArrowLeft,
  IconCheck,
  IconCloud,
  IconLoader2,
  IconMicrophone,
  IconPlayerStop,
  IconRefresh,
  IconRotateClockwise,
  IconSend,
  IconSparkles,
  IconVolume,
  IconX,
} from "@tabler/icons-react"

import { PixelAsciiMedia } from "@/components/sky/pixel-ascii-media"
import {
  type InterviewTurn,
  type Memory,
  type Person,
  media,
  replyVoiceInterview,
  resetVoiceInterview,
  restore,
  startVoiceInterview,
} from "@/lib/api/client"
import { Badge } from "@workspace/ui/components/badge"
import { Button } from "@workspace/ui/components/button"
import { Textarea } from "@workspace/ui/components/textarea"
import { cn } from "@workspace/ui/lib/utils"

export type VoiceInterviewProps = {
  mem: Memory
  person?: Person
  onMemoryChange: (next: Memory) => void
  onExitToSky: () => void
  onBackHome: () => void
}

type ActionMode = "idle" | "yes_choice" | "yes_detail" | "reason_no"

const MIME_CANDIDATES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/mp4",
] as const

function pickRecorderMime(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined
  if (typeof MediaRecorder.isTypeSupported !== "function") return undefined
  return MIME_CANDIDATES.find((mime) => MediaRecorder.isTypeSupported(mime))
}

function stopMediaStream(stream: MediaStream | null | undefined) {
  stream?.getTracks().forEach((track) => track.stop())
}

function isAbortError(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError"
}

export function VoiceInterview({
  mem,
  person,
  onMemoryChange,
  onExitToSky,
  onBackHome,
}: VoiceInterviewProps) {
  const audioRef = useRef<HTMLAudioElement>(null)
  const lastPlayedTurnIdRef = useRef<string | null>(null)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const aliveRef = useRef(true)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  const [text, setText] = useState("")
  const [recording, setRecording] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [resetting, setResetting] = useState(false)
  const [actionMode, setActionMode] = useState<ActionMode>("idle")
  const [isPlaying, setIsPlaying] = useState(false)
  const [autoplayBlocked, setAutoplayBlocked] = useState(false)
  const [error, setError] = useState("")

  const interview = mem.interview
  const attempts = interview?.attempts ?? []
  const turns: InterviewTurn[] = interview?.turns ?? []
  const currentAttempt =
    attempts.find((a) => a.id === interview?.current_attempt_id) ?? null
  const latestAiTurn = [...turns].reverse().find((t) => t.role === "ai") ?? null

  const completed = Boolean(interview?.completed)
  const isGenerating = mem.jobs?.roportaj?.status === "running"
  const jobError =
    mem.jobs?.roportaj?.status === "error" ? mem.jobs.roportaj.error : ""
  const cloudAudioAllowed = Boolean(person?.consent?.audio)
  const audioMode: "auto" | "local" = cloudAudioAllowed ? "auto" : "local"
  const busy = submitting || resetting

  useEffect(() => {
    aliveRef.current = true
    const audio = audioRef.current
    return () => {
      aliveRef.current = false
      abortRef.current?.abort()
      const active = recorderRef.current
      if (active && active.state !== "inactive") {
        try {
          active.stop()
        } catch {
          /* ignore inactive stop */
        }
      }
      stopMediaStream(streamRef.current)
      streamRef.current = null
      recorderRef.current = null
      audio?.pause()
    }
  }, [mem.id])

  useEffect(() => {
    const audio = audioRef.current
    if (!audio || !latestAiTurn?.id || !latestAiTurn.audio_url) return
    if (lastPlayedTurnIdRef.current === latestAiTurn.id) return

    lastPlayedTurnIdRef.current = latestAiTurn.id
    audio.src = media(latestAiTurn.audio_url)
    audio.play().catch((err: unknown) => {
      if (err instanceof DOMException && err.name === "NotAllowedError") {
        if (aliveRef.current) setAutoplayBlocked(true)
        return
      }
      if (isAbortError(err)) return
    })
  }, [latestAiTurn?.id, latestAiTurn?.audio_url])

  async function handleReplayAudio() {
    const audio = audioRef.current
    if (!audio || !latestAiTurn?.audio_url) return
    const nextSrc = media(latestAiTurn.audio_url)
    if (!audio.src || audio.src !== nextSrc) {
      audio.src = nextSrc
    } else if (audio.ended) {
      audio.currentTime = 0
    }
    try {
      await audio.play()
      setAutoplayBlocked(false)
    } catch (err) {
      if (!isAbortError(err)) {
        setAutoplayBlocked(true)
      }
    }
  }

  async function submitTurn(payload: {
    text?: string
    audio?: Blob
    filename?: string
    verdictHint?: "auto" | "yes" | "no" | "force_retry" | "done"
  }) {
    if (submitting || resetting) return
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller

    setSubmitting(true)
    setError("")
    try {
      const hasAttempt = Boolean(interview?.current_attempt_id)
      const res = hasAttempt
        ? await replyVoiceInterview(
            mem.id,
            {
              text: payload.text,
              audio: payload.audio,
              filename: payload.filename,
              verdictHint: payload.verdictHint ?? "auto",
              audioMode,
            },
            controller.signal
          )
        : await startVoiceInterview(
            mem.id,
            {
              text: payload.text,
              audio: payload.audio,
              filename: payload.filename,
              audioMode,
            },
            controller.signal
          )

      if (!aliveRef.current || controller.signal.aborted) return
      onMemoryChange(res.memory)
      if (payload.text !== undefined) setText("")
      setActionMode("idle")
    } catch (err) {
      if (isAbortError(err) || controller.signal.aborted || !aliveRef.current) {
        return
      }
      setError(err instanceof Error ? err.message : "Yanıt gönderilemedi.")
    } finally {
      if (aliveRef.current && !controller.signal.aborted) {
        setSubmitting(false)
      }
    }
  }

  function currentVerdictHint(): "auto" | "yes" | "no" {
    if (actionMode === "reason_no") return "no"
    if (actionMode === "yes_detail") return "yes"
    return "auto"
  }

  async function handleTextSubmit() {
    const trimmed = text.trim()
    if (!trimmed || busy || recording || completed) return
    await submitTurn({
      text: trimmed,
      verdictHint: currentVerdictHint(),
    })
  }

  async function handleMicToggle() {
    if (recording) {
      const active = recorderRef.current
      if (active && active.state !== "inactive") {
        active.stop()
      }
      return
    }

    if (busy || completed) return
    setError("")

    if (
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setError(
        "Mikrofon bu tarayıcıda desteklenmiyor. Aşağıya yazarak devam edebilirsiniz."
      )
      return
    }

    let stream: MediaStream | undefined
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (!aliveRef.current) {
        stopMediaStream(stream)
        return
      }
      streamRef.current = stream
      const mimeType = pickRecorderMime()
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream)
      recorderRef.current = recorder

      const chunks: Blob[] = []
      let failed = false

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data)
      }

      recorder.onerror = () => {
        failed = true
        stopMediaStream(recorder.stream)
        streamRef.current = null
        recorderRef.current = null
        if (aliveRef.current) {
          setRecording(false)
          setError("Kayıt sırasında bir sorun oluştu. Tekrar deneyin.")
        }
      }

      recorder.onstop = () => {
        stopMediaStream(recorder.stream)
        streamRef.current = null
        recorderRef.current = null
        if (!aliveRef.current) return
        setRecording(false)
        if (failed) return
        if (chunks.length === 0) {
          setError(
            "Ses kaydı boş görünüyor; biraz daha uzun konuşmayı deneyin."
          )
          return
        }
        const resolvedType =
          recorder.mimeType || chunks[0]?.type || "audio/webm"
        const ext = resolvedType.includes("mp4") ? "m4a" : "webm"
        const blob = new Blob(chunks, { type: resolvedType })
        void submitTurn({
          audio: blob,
          filename: `roportaj.${ext}`,
          verdictHint: currentVerdictHint(),
        })
      }

      recorder.start(250)
      setRecording(true)
    } catch {
      stopMediaStream(stream)
      streamRef.current = null
      if (aliveRef.current) {
        setRecording(false)
        setError("Mikrofon izni alınamadı. Tarayıcı ayarlarını kontrol edin.")
      }
    }
  }

  async function handleReset() {
    if (busy || recording) return
    abortRef.current?.abort()
    setResetting(true)
    setError("")
    try {
      const next = await resetVoiceInterview(mem.id)
      if (!aliveRef.current) return
      lastPlayedTurnIdRef.current = null
      setActionMode("idle")
      setText("")
      onMemoryChange(next)
    } catch (err) {
      if (aliveRef.current) {
        setError(err instanceof Error ? err.message : "Röportaj sıfırlanamadı.")
      }
    } finally {
      if (aliveRef.current) setResetting(false)
    }
  }

  function focusInput() {
    requestAnimationFrame(() => textareaRef.current?.focus())
  }

  const displayTitle = restore(mem.title || "Sesli Anı Röportajı", mem.tokens)
  const subtitleText = latestAiTurn?.text
    ? restore(latestAiTurn.text, mem.tokens)
    : ""
  const proposals = latestAiTurn?.proposals ?? []

  return (
    <div className="relative mx-auto flex min-h-[calc(100dvh-2rem)] w-full max-w-4xl flex-col gap-5 px-4 py-6 md:px-6">
      <audio
        ref={audioRef}
        className="hidden"
        onPlay={() => {
          setIsPlaying(true)
          setAutoplayBlocked(false)
        }}
        onPause={() => setIsPlaying(false)}
        onEnded={() => setIsPlaying(false)}
        onError={() => setIsPlaying(false)}
      />

      {/* Top sky navigation */}
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onBackHome}
            className="rounded-full bg-white/65 backdrop-blur-sm hover:bg-white/90"
          >
            <IconArrowLeft className="size-4" />
            Ana ekran
          </Button>
          <span className="font-heading text-lg text-foreground/90 md:text-xl">
            {displayTitle}
          </span>
        </div>

        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={onExitToSky}
          className="rounded-full bg-white/75 shadow-xs backdrop-blur-sm hover:bg-white"
        >
          <IconCloud className="size-4" />
          Gökyüzü
        </Button>
      </header>

      {/* Single-image stage */}
      <section aria-label="Anı sahnesi" className="w-full">
        {currentAttempt && currentAttempt.url ? (
          <PixelAsciiMedia
            variant="sky"
            className="mx-auto aspect-[4/3] w-full max-w-2xl"
            src={media(currentAttempt.url)}
            alt={restore(currentAttempt.summary_tr || displayTitle, mem.tokens)}
          >
            <Badge
              variant="secondary"
              className="absolute top-3 left-3 z-10 rounded-full bg-white/80 text-foreground shadow-xs backdrop-blur-md"
            >
              Deneme {currentAttempt.index}
            </Badge>

            {isGenerating && (
              <div className="absolute inset-0 z-20 flex flex-col items-center justify-center gap-2 rounded-3xl bg-white/60 backdrop-blur-md">
                <IconLoader2 className="size-6 animate-spin text-primary" />
                <p className="font-heading text-base text-foreground">
                  Görsel hazırlanıyor…
                </p>
              </div>
            )}
          </PixelAsciiMedia>
        ) : (
          <div className="mist-panel relative mx-auto flex aspect-[4/3] w-full max-w-2xl flex-col items-center justify-center gap-3 p-8 text-center">
            {currentAttempt && (
              <Badge
                variant="secondary"
                className="absolute top-4 left-4 rounded-full bg-white/85"
              >
                Deneme {currentAttempt.index}
              </Badge>
            )}

            {isGenerating ? (
              <>
                <IconLoader2 className="size-7 animate-spin text-primary" />
                <p className="font-heading text-xl text-foreground">
                  Görsel hazırlanıyor…
                </p>
                <p className="max-w-sm text-sm text-muted-foreground">
                  Anlattığınız detaylar rüyamsı bir sahneye dönüştürülüyor.
                </p>
              </>
            ) : (
              <>
                <div className="grid size-12 place-items-center rounded-full bg-accent/80 text-foreground shadow-xs">
                  <IconSparkles className="size-5" />
                </div>
                <h2 className="font-heading text-2xl text-foreground">
                  Anıyı anlatın, sahneyi kuralım
                </h2>
                <p className="max-w-md text-sm text-muted-foreground">
                  Mikrofon tuşuna dokunup anıyı sesle paylaşın ya da aşağıya
                  kısaca yazın. İlk denemeyi birlikte şekillendireceğiz.
                </p>
              </>
            )}
          </div>
        )}
      </section>

      {/* AI Voice strip */}
      {(latestAiTurn || completed) && (
        <section
          aria-label="Asistan sesi ve öneriler"
          className="mist-panel relative mx-auto flex w-full max-w-2xl flex-col gap-3 p-4 md:p-5"
        >
          {latestAiTurn && (
            <div className="flex items-start justify-between gap-3">
              <p className="text-sm leading-relaxed text-foreground md:text-base">
                {subtitleText}
              </p>
              {latestAiTurn.audio_url && (
                <Button
                  type="button"
                  size="sm"
                  variant={autoplayBlocked ? "default" : "outline"}
                  onClick={handleReplayAudio}
                  className="shrink-0 rounded-full"
                >
                  <IconVolume className="size-4" />
                  {isPlaying
                    ? "Dinleniyor"
                    : autoplayBlocked
                      ? "Dinle"
                      : "Tekrar dinle"}
                </Button>
              )}
            </div>
          )}

          {proposals.length > 0 && !completed && (
            <div className="flex flex-wrap items-center gap-2">
              {proposals.map((proposal, index) => (
                <button
                  key={`${index}-${proposal}`}
                  type="button"
                  disabled={busy || recording}
                  onClick={() =>
                    void submitTurn({
                      text: proposal,
                      verdictHint: currentAttempt ? "yes" : "auto",
                    })
                  }
                  className="rounded-full border border-border/80 bg-white/80 px-3 py-1 text-xs font-medium text-foreground transition-colors hover:bg-accent disabled:opacity-50"
                >
                  {restore(proposal, mem.tokens)}
                </button>
              ))}
            </div>
          )}

          {completed && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-accent/55 px-4 py-3">
              <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                <IconCheck className="size-4 text-primary" />
                <span>Bu anı sahnesi kaydedildi ve gökyüzüne eklendi.</span>
              </div>
              <Button
                type="button"
                size="sm"
                onClick={onExitToSky}
                className="rounded-full"
              >
                <IconCloud className="size-4" />
                Gökyüzünde gör
              </Button>
            </div>
          )}
        </section>
      )}

      {/* Action dock & input controls */}
      {!completed && (
        <section
          aria-label="Yanıt ve mikrofon alanı"
          className="mist-panel relative mx-auto flex w-full max-w-2xl flex-col gap-3 p-4 md:p-5"
        >
          {currentAttempt && (
            <div className="flex flex-col gap-2.5">
              {actionMode === "idle" && (
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    disabled={busy || recording}
                    onClick={() => setActionMode("yes_choice")}
                    className="rounded-full"
                  >
                    <IconCheck className="size-4" />
                    Evet, benzedi
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    disabled={busy || recording}
                    onClick={() => {
                      setActionMode("reason_no")
                      focusInput()
                    }}
                    className="rounded-full bg-white/75"
                  >
                    <IconX className="size-4" />
                    Hayır, farklıydı
                  </Button>
                </div>
              )}

              {actionMode === "yes_choice" && (
                <div className="flex flex-wrap items-center gap-2 rounded-2xl bg-secondary/70 p-2.5">
                  <Button
                    type="button"
                    size="sm"
                    disabled={busy || recording}
                    onClick={() => void submitTurn({ verdictHint: "done" })}
                    className="rounded-full"
                  >
                    <IconCheck className="size-4" />
                    Kaydet &amp; Bitir
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={busy || recording}
                    onClick={() => {
                      setActionMode("yes_detail")
                      focusInput()
                    }}
                    className="rounded-full bg-white/80"
                  >
                    Detay ekle
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    disabled={busy || recording}
                    onClick={() => setActionMode("idle")}
                    className="ml-auto rounded-full"
                  >
                    Vazgeç
                  </Button>
                </div>
              )}

              {actionMode === "yes_detail" && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-secondary/70 px-3 py-2 text-xs text-foreground">
                  <span>Eklemek istediğiniz detayı söyleyin veya yazın.</span>
                  <Button
                    type="button"
                    size="xs"
                    variant="ghost"
                    onClick={() => setActionMode("idle")}
                  >
                    İptal
                  </Button>
                </div>
              )}

              {actionMode === "reason_no" && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-secondary/70 p-2.5">
                  <span className="px-1 text-xs font-medium text-foreground">
                    Neresi farklıydı? Söyle veya yaz
                  </span>
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={busy || recording}
                      onClick={() =>
                        void submitTurn({ verdictHint: "force_retry" })
                      }
                      className="rounded-full bg-white/80"
                    >
                      <IconRefresh className="size-3.5" />
                      Sebepsiz başka dene
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      disabled={busy || recording}
                      onClick={() => setActionMode("idle")}
                      className="rounded-full"
                    >
                      İptal
                    </Button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Mic + text fallback */}
          <div className="flex flex-col gap-2.5 sm:flex-row sm:items-end">
            <Button
              type="button"
              size="lg"
              variant={recording ? "destructive" : "default"}
              disabled={busy}
              onClick={() => void handleMicToggle()}
              className={cn(
                "shrink-0 rounded-full px-5",
                recording && "animate-pulse"
              )}
            >
              {recording ? (
                <>
                  <IconPlayerStop className="size-4" />
                  Durdur ve gönder
                </>
              ) : submitting ? (
                <>
                  <IconLoader2 className="size-4 animate-spin" />
                  İşleniyor…
                </>
              ) : (
                <>
                  <IconMicrophone className="size-4" />
                  Konuş
                </>
              )}
            </Button>

            <div className="flex flex-1 items-end gap-2">
              <Textarea
                ref={textareaRef}
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault()
                    void handleTextSubmit()
                  }
                }}
                disabled={busy || recording}
                rows={2}
                placeholder={
                  actionMode === "reason_no"
                    ? "Neresi farklıydı? Yazabilirsiniz…"
                    : "İsterseniz buraya yazarak da anlatabilirsiniz…"
                }
                className="min-h-11 resize-none rounded-2xl bg-white/80 text-sm"
              />
              <Button
                type="button"
                size="icon-lg"
                variant="secondary"
                disabled={busy || recording || !text.trim()}
                aria-label="Gönder"
                onClick={() => void handleTextSubmit()}
                className="shrink-0 rounded-full"
              >
                <IconSend className="size-4" />
              </Button>
            </div>
          </div>

          {!cloudAudioAllowed && (
            <p className="text-[11px] text-muted-foreground">
              Ses kaydını yazıya dökmek için kişi kartında ses gönderimine onay
              verin; o zamana kadar cevabınızı yazarak gönderebilirsiniz.
            </p>
          )}
        </section>
      )}

      {(error || jobError) && (
        <div
          role="alert"
          className="mx-auto w-full max-w-2xl rounded-2xl border border-destructive/30 bg-destructive/10 px-4 py-2.5 text-sm text-destructive"
        >
          {error || jobError}
        </div>
      )}

      {/* Collapsible history & reset */}
      <details className="mist-panel relative mx-auto w-full max-w-2xl px-5 py-3.5 text-sm">
        <summary className="flex cursor-pointer list-none items-center justify-between font-medium text-foreground/85 select-none">
          <span>Konuşma geçmişi ({turns.length})</span>
          <span className="text-xs text-muted-foreground">Aç / Kapat</span>
        </summary>

        <div className="mt-3 flex flex-col gap-2.5 border-t border-border/50 pt-3">
          {turns.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              Henüz konuşma kaydı yok.
            </p>
          ) : (
            <ul className="mist-scroll flex max-h-64 flex-col gap-2 overflow-y-auto pr-1">
              {turns.map((turn) => (
                <li
                  key={turn.id}
                  className={cn(
                    "rounded-2xl px-3.5 py-2 text-xs leading-relaxed",
                    turn.role === "ai"
                      ? "bg-secondary/65 text-foreground"
                      : "bg-white/80 text-foreground"
                  )}
                >
                  <span className="mr-1.5 font-semibold text-primary">
                    {turn.role === "ai" ? "Asistan:" : "Siz:"}
                  </span>
                  <span>{restore(turn.text, mem.tokens)}</span>
                </li>
              ))}
            </ul>
          )}

          <div className="flex justify-end pt-1">
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={busy || recording}
              onClick={() => void handleReset()}
              className="rounded-full bg-white/75"
            >
              <IconRotateClockwise className="size-3.5" />
              {resetting ? "Sıfırlanıyor…" : "Baştan başla"}
            </Button>
          </div>
        </div>
      </details>
    </div>
  )
}
