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
  onEnableAudioConsent?: () => Promise<void>
  onMemoryChange: (next: Memory) => void
  onExitToSky: () => void
  onBackHome: () => void
}

type ActionMode = "idle" | "yes_choice" | "yes_detail" | "reason_no"

type PendingAudio = {
  blob: Blob
  filename: string
  verdictHint: "auto" | "yes" | "no"
}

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

function formatDuration(sec: number): string {
  const m = Math.floor(sec / 60)
  const s = sec % 60
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
}

export function VoiceInterview({
  mem,
  person,
  onEnableAudioConsent,
  onMemoryChange,
  onExitToSky,
  onBackHome,
}: VoiceInterviewProps) {
  const audioRef = useRef<HTMLAudioElement>(null)
  const lastPlayedTurnIdRef = useRef<string | null>(null)
  const greetedMemIdRef = useRef<string | null>(null)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const aliveRef = useRef(true)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const chatEndRef = useRef<HTMLDivElement>(null)
  const audioCtxRef = useRef<AudioContext | null>(null)
  const rafRef = useRef<number | null>(null)
  const autoListenTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const [text, setText] = useState("")
  const [recording, setRecording] = useState(false)
  const [recordingSeconds, setRecordingSeconds] = useState(0)
  const [micLevel, setMicLevel] = useState(0)
  const [submitting, setSubmitting] = useState(false)
  const [greetingLoading, setGreetingLoading] = useState(false)
  const [resetting, setResetting] = useState(false)
  const [enablingConsent, setEnablingConsent] = useState(false)
  const [handsFree, setHandsFree] = useState(false)
  const [pendingAudio, setPendingAudio] = useState<PendingAudio | null>(null)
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
  const busy = submitting || resetting || greetingLoading || enablingConsent

  function cleanupMeter() {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current)
      rafRef.current = null
    }
    if (audioCtxRef.current) {
      void audioCtxRef.current.close().catch(() => {})
      audioCtxRef.current = null
    }
    setMicLevel(0)
  }

  useEffect(() => {
    aliveRef.current = true
    const audio = audioRef.current
    return () => {
      aliveRef.current = false
      abortRef.current?.abort()
      if (autoListenTimerRef.current) {
        clearTimeout(autoListenTimerRef.current)
        autoListenTimerRef.current = null
      }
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
      cleanupMeter()
      audio?.pause()
    }
  }, [mem.id])

  useEffect(() => {
    if (!recording) {
      setRecordingSeconds(0)
      return
    }
    const id = setInterval(() => {
      setRecordingSeconds((s) => s + 1)
    }, 1000)
    return () => clearInterval(id)
  }, [recording])

  const onMemoryChangeRef = useRef(onMemoryChange)
  useEffect(() => {
    onMemoryChangeRef.current = onMemoryChange
  }, [onMemoryChange])

  // Auto-greet on entry when there are no turns yet
  useEffect(() => {
    if (
      turns.length > 0 ||
      currentAttempt ||
      isGenerating ||
      completed ||
      greetedMemIdRef.current === mem.id
    ) {
      return
    }
    greetedMemIdRef.current = mem.id
    let finished = false
    const controller = new AbortController()
    setGreetingLoading(true)
    setError("")
    startVoiceInterview(mem.id, {}, controller.signal)
      .then((res) => {
        finished = true
        if (!aliveRef.current || controller.signal.aborted) return
        onMemoryChangeRef.current(res.memory)
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted || !aliveRef.current)
          return
        greetedMemIdRef.current = null
        setError(err instanceof Error ? err.message : "Asistan başlatılamadı.")
      })
      .finally(() => {
        if (aliveRef.current) {
          setGreetingLoading(false)
        }
      })
    return () => {
      controller.abort()
      if (!finished) {
        greetedMemIdRef.current = null
      }
    }
  }, [mem.id, turns.length, currentAttempt, isGenerating, completed])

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

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" })
  }, [turns.length])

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

  function currentVerdictHint(): "auto" | "yes" | "no" {
    if (actionMode === "reason_no") return "no"
    if (actionMode === "yes_detail") return "yes"
    return "auto"
  }

  async function submitTurn(payload: {
    text?: string
    audio?: Blob
    filename?: string
    verdictHint?: "auto" | "yes" | "no" | "force_retry" | "done"
    audioModeOverride?: "auto" | "local"
  }) {
    if (submitting || resetting) return
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller

    const resolvedMode = payload.audioModeOverride ?? audioMode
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
              audioMode: resolvedMode,
            },
            controller.signal
          )
        : await startVoiceInterview(
            mem.id,
            {
              text: payload.text,
              audio: payload.audio,
              filename: payload.filename,
              audioMode: resolvedMode,
            },
            controller.signal
          )

      if (!aliveRef.current || controller.signal.aborted) return
      onMemoryChange(res.memory)
      if (payload.text !== undefined) setText("")
      if (payload.audio) setPendingAudio(null)
      setActionMode("idle")
    } catch (err) {
      if (isAbortError(err) || controller.signal.aborted || !aliveRef.current) {
        return
      }
      if (payload.audio) {
        setPendingAudio({
          blob: payload.audio,
          filename: payload.filename ?? "roportaj.webm",
          verdictHint:
            payload.verdictHint === "yes" || payload.verdictHint === "no"
              ? payload.verdictHint
              : "auto",
        })
      }
      setError(err instanceof Error ? err.message : "Yanıt gönderilemedi.")
    } finally {
      if (aliveRef.current && !controller.signal.aborted) {
        setSubmitting(false)
      }
    }
  }

  const submitTurnRef = useRef(submitTurn)
  const verdictHintRef = useRef(currentVerdictHint)
  const cloudAudioAllowedRef = useRef(cloudAudioAllowed)
  useEffect(() => {
    submitTurnRef.current = submitTurn
    verdictHintRef.current = currentVerdictHint
    cloudAudioAllowedRef.current = cloudAudioAllowed
  })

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
        if (active.state === "recording") {
          try {
            active.requestData()
          } catch {
            /* ignore unsupported requestData */
          }
        }
        active.stop()
      }
      return
    }

    if (busy || completed) return
    if (autoListenTimerRef.current) {
      clearTimeout(autoListenTimerRef.current)
      autoListenTimerRef.current = null
    }
    audioRef.current?.pause()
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

      // Local-only audio level meter (no external egress)
      try {
        const AudioCtx =
          window.AudioContext ||
          (window as unknown as { webkitAudioContext: typeof AudioContext })
            .webkitAudioContext
        if (AudioCtx) {
          const ctx = new AudioCtx()
          audioCtxRef.current = ctx
          const src = ctx.createMediaStreamSource(stream)
          const analyser = ctx.createAnalyser()
          analyser.fftSize = 256
          src.connect(analyser)
          const data = new Uint8Array(analyser.frequencyBinCount)
          const tick = () => {
            if (!aliveRef.current || !audioCtxRef.current) return
            analyser.getByteFrequencyData(data)
            let sum = 0
            for (let i = 0; i < data.length; i += 1) sum += data[i] ?? 0
            const avg = sum / Math.max(1, data.length)
            setMicLevel(Math.min(1, avg / 75))
            rafRef.current = requestAnimationFrame(tick)
          }
          rafRef.current = requestAnimationFrame(tick)
        }
      } catch {
        /* meter is decorative only */
      }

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
        cleanupMeter()
        if (aliveRef.current) {
          setRecording(false)
          setError("Kayıt sırasında bir sorun oluştu. Tekrar deneyin.")
        }
      }

      recorder.onstop = () => {
        stopMediaStream(recorder.stream)
        streamRef.current = null
        recorderRef.current = null
        cleanupMeter()
        if (!aliveRef.current) return
        setRecording(false)
        if (failed) return

        const resolvedType =
          recorder.mimeType || chunks[0]?.type || "audio/webm"
        const ext = resolvedType.includes("mp4") ? "m4a" : "webm"
        const blob = new Blob(chunks, { type: resolvedType })

        if (chunks.length === 0 || blob.size < 256) {
          setError(
            "Ses kaydı çok kısa veya boş; mikrofona biraz daha uzun konuşun."
          )
          return
        }

        const hint = verdictHintRef.current()
        const filename = `roportaj.${ext}`

        if (!cloudAudioAllowedRef.current) {
          setPendingAudio({ blob, filename, verdictHint: hint })
          return
        }

        void submitTurnRef.current({
          audio: blob,
          filename,
          verdictHint: hint,
        })
      }

      recorder.start(250)
      setRecording(true)
    } catch {
      stopMediaStream(stream)
      streamRef.current = null
      cleanupMeter()
      if (aliveRef.current) {
        setRecording(false)
        setError("Mikrofon izni alınamadı. Tarayıcı ayarlarını kontrol edin.")
      }
    }
  }

  const micToggleRef = useRef(handleMicToggle)
  const handsFreeStateRef = useRef({
    handsFree,
    cloudAudioAllowed,
    completed,
    isGenerating,
    latestVerdict: latestAiTurn?.verdict,
    recording,
    busy,
  })
  useEffect(() => {
    micToggleRef.current = handleMicToggle
    handsFreeStateRef.current = {
      handsFree,
      cloudAudioAllowed,
      completed,
      isGenerating,
      latestVerdict: latestAiTurn?.verdict,
      recording,
      busy,
    }
  })

  async function handleEnableConsentAndSend() {
    if (!onEnableAudioConsent || enablingConsent) return
    setEnablingConsent(true)
    setError("")
    try {
      await onEnableAudioConsent()
      if (pendingAudio && aliveRef.current) {
        const clip = pendingAudio
        setEnablingConsent(false)
        await submitTurn({
          audio: clip.blob,
          filename: clip.filename,
          verdictHint: clip.verdictHint,
          audioModeOverride: "auto",
        })
      }
    } catch (err) {
      if (aliveRef.current) {
        setError(
          err instanceof Error ? err.message : "Ses izni güncellenemedi."
        )
      }
    } finally {
      if (aliveRef.current) setEnablingConsent(false)
    }
  }

  async function handleReset() {
    if (busy || recording) return
    abortRef.current?.abort()
    setResetting(true)
    setError("")
    setPendingAudio(null)
    try {
      const next = await resetVoiceInterview(mem.id)
      if (!aliveRef.current) return
      lastPlayedTurnIdRef.current = null
      greetedMemIdRef.current = null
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

  const agentStatusText = isPlaying
    ? "Asistan konuşuyor…"
    : recording
      ? `Sizi dinliyorum · ${formatDuration(recordingSeconds)}`
      : submitting
        ? "Konuşmanız yazıya dökülüp kaydediliyor…"
        : isGenerating
          ? "Anı sahnesi hazırlanıyor…"
          : greetingLoading
            ? "Asistan bağlanıyor…"
            : "Dinlemeye hazır — konuşmak için mikrofona dokunun"

  return (
    <div className="relative mx-auto flex min-h-[calc(100dvh-2rem)] w-full max-w-4xl flex-col gap-4 px-4 py-5 md:px-6">
      <audio
        ref={audioRef}
        className="hidden"
        onPlay={() => {
          setIsPlaying(true)
          setAutoplayBlocked(false)
        }}
        onPause={() => setIsPlaying(false)}
        onEnded={() => {
          setIsPlaying(false)
          const st = handsFreeStateRef.current
          if (
            st.handsFree &&
            st.cloudAudioAllowed &&
            !st.completed &&
            !st.isGenerating &&
            st.latestVerdict !== "yes_done" &&
            !st.recording &&
            !st.busy
          ) {
            autoListenTimerRef.current = setTimeout(() => {
              if (aliveRef.current) void micToggleRef.current()
            }, 350)
          }
        }}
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

        <div className="flex items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant="ghost"
            disabled={busy || recording || turns.length === 0}
            onClick={() => void handleReset()}
            className="rounded-full bg-white/60 text-xs backdrop-blur-sm hover:bg-white/90"
          >
            <IconRotateClockwise className="size-3.5" />
            {resetting ? "Sıfırlanıyor…" : "Baştan başla"}
          </Button>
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
        </div>
      </header>

      {/* Single-image stage */}
      <section aria-label="Anı sahnesi" className="w-full">
        {currentAttempt && currentAttempt.url ? (
          <PixelAsciiMedia
            variant="sky"
            className="mx-auto aspect-[16/10] w-full max-w-2xl"
            src={media(currentAttempt.url)}
            alt={restore(currentAttempt.summary_tr || displayTitle, mem.tokens)}
          >
            <div className="absolute top-3 left-3 z-10 flex items-center gap-1.5">
              <Badge
                variant="secondary"
                className="rounded-full bg-white/85 text-foreground shadow-xs backdrop-blur-md"
              >
                Deneme {currentAttempt.index}
              </Badge>
            </div>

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
          <div className="mist-panel relative mx-auto flex min-h-48 w-full max-w-2xl flex-col items-center justify-center gap-2.5 px-6 py-7 text-center">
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
                <div className="grid size-11 place-items-center rounded-full bg-accent/80 text-foreground shadow-xs">
                  <IconSparkles className="size-5" />
                </div>
                <h2 className="font-heading text-2xl text-foreground">
                  {subtitleText || "Selam, anıyı anlatın dinleyelim."}
                </h2>
                <p className="max-w-md text-xs text-muted-foreground sm:text-sm">
                  Mikrofona dokunup konuşmaya başlayın; söyledikleriniz otomatik
                  kaydedilir ve sahneye dönüşür.
                </p>
              </>
            )}
          </div>
        )}
      </section>

      {/* Live conversation stream + AI voice controls */}
      <section
        aria-label="Canlı sohbet"
        className="mist-panel relative mx-auto flex w-full max-w-2xl flex-col gap-3 p-4 md:p-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex items-center gap-2 rounded-full bg-white/80 px-3 py-1 text-xs font-medium text-foreground/85">
            <span
              className={cn(
                "size-2 rounded-full",
                recording
                  ? "animate-ping bg-destructive"
                  : isPlaying
                    ? "animate-pulse bg-primary"
                    : submitting || isGenerating || greetingLoading
                      ? "animate-pulse bg-amber-500"
                      : "bg-emerald-500"
              )}
            />
            <span>{agentStatusText}</span>
          </div>

          <div className="flex items-center gap-2">
            {latestAiTurn?.audio_url && (
              <Button
                type="button"
                size="sm"
                variant={autoplayBlocked ? "default" : "outline"}
                onClick={() => void handleReplayAudio()}
                className="h-8 rounded-full px-3 text-xs"
              >
                <IconVolume className="size-3.5" />
                {isPlaying
                  ? "Dinleniyor"
                  : autoplayBlocked
                    ? "Sesi dinle"
                    : "Tekrar dinle"}
              </Button>
            )}
          </div>
        </div>

        {/* Always-visible conversation feed */}
        {turns.length > 0 && (
          <ul
            aria-label="Konuşma akışı"
            className="mist-scroll flex max-h-56 flex-col gap-2 overflow-y-auto pr-1"
          >
            {turns.map((turn) => (
              <li
                key={turn.id}
                className={cn(
                  "flex flex-col gap-1 rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed",
                  turn.role === "ai"
                    ? "self-start bg-secondary/75 text-foreground"
                    : "self-end bg-white/90 text-foreground shadow-xs"
                )}
              >
                <div className="flex items-center justify-between gap-3 text-[11px] font-medium text-muted-foreground">
                  <span className="text-primary">
                    {turn.role === "ai" ? "Asistan" : "Siz"}
                  </span>
                  {turn.role === "user" && (
                    <span className="inline-flex items-center gap-0.5 text-emerald-700">
                      <IconCheck className="size-3" />
                      Kaydedildi
                    </span>
                  )}
                </div>
                <span>{restore(turn.text, mem.tokens)}</span>
              </li>
            ))}
            <div ref={chatEndRef} />
          </ul>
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
                className="rounded-full border border-border/80 bg-white/85 px-3 py-1 text-xs font-medium text-foreground transition-colors hover:bg-accent disabled:opacity-50"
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

      {/* Action dock & centered microphone */}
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

          {/* Pending recorded audio (waiting for consent or retry) */}
          {pendingAudio && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-amber-400/50 bg-amber-50/90 px-3.5 py-2.5 text-xs text-foreground">
              <span>
                {!cloudAudioAllowed
                  ? "Konuşmanız hazır — yazıya dökülmesi için izin verin."
                  : "Kaydınız hazır, tekrar gönderebilirsiniz."}
              </span>
              <div className="flex items-center gap-2">
                {!cloudAudioAllowed && onEnableAudioConsent ? (
                  <Button
                    type="button"
                    size="sm"
                    disabled={busy}
                    onClick={() => void handleEnableConsentAndSend()}
                    className="rounded-full"
                  >
                    {enablingConsent ? "İzin veriliyor…" : "İzin ver ve gönder"}
                  </Button>
                ) : (
                  <Button
                    type="button"
                    size="sm"
                    disabled={busy}
                    onClick={() =>
                      void submitTurn({
                        audio: pendingAudio.blob,
                        filename: pendingAudio.filename,
                        verdictHint: pendingAudio.verdictHint,
                      })
                    }
                    className="rounded-full"
                  >
                    Kaydı tekrar gönder
                  </Button>
                )}
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  disabled={busy}
                  onClick={() => setPendingAudio(null)}
                  className="rounded-full"
                >
                  Sil
                </Button>
              </div>
            </div>
          )}

          {/* One-click consent prompt before recording */}
          {!cloudAudioAllowed && !pendingAudio && onEnableAudioConsent && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-border/70 bg-white/75 px-3.5 py-2 text-xs text-foreground/85">
              <span>
                Sesli konuşmanızın yazıya dökülmesi için ses izni gerekir.
              </span>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={busy}
                onClick={() => void handleEnableConsentAndSend()}
                className="h-7 rounded-full bg-white text-xs"
              >
                {enablingConsent ? "Kaydediliyor…" : "Ses dökümüne izin ver"}
              </Button>
            </div>
          )}

          {/* Primary Microphone Orb + Hands-free toggle */}
          <div className="flex flex-col items-center gap-2.5 py-1">
            <div className="relative flex items-center justify-center">
              {recording && (
                <span
                  aria-hidden
                  style={{ transform: `scale(${1.15 + micLevel * 0.45})` }}
                  className="pointer-events-none absolute size-16 rounded-full bg-destructive/20 transition-transform duration-75"
                />
              )}
              <Button
                type="button"
                size="lg"
                variant={recording ? "destructive" : "default"}
                disabled={busy}
                onClick={() => void handleMicToggle()}
                className="relative z-10 h-12 rounded-full px-6 shadow-md"
              >
                {recording ? (
                  <>
                    <IconPlayerStop className="size-4" />
                    Durdur ve gönder ({formatDuration(recordingSeconds)})
                  </>
                ) : submitting ? (
                  <>
                    <IconLoader2 className="size-4 animate-spin" />
                    Yazıya dökülüyor…
                  </>
                ) : (
                  <>
                    <IconMicrophone className="size-4" />
                    Konuş
                  </>
                )}
              </Button>
            </div>

            <label className="flex cursor-pointer items-center gap-2 text-xs text-muted-foreground select-none">
              <input
                type="checkbox"
                checked={handsFree}
                onChange={(e) => setHandsFree(e.target.checked)}
                className="accent-primary"
              />
              <span>Asistan konuşunca otomatik dinle</span>
            </label>
          </div>

          {/* Secondary text fallback */}
          <div className="flex items-end gap-2 border-t border-border/40 pt-2.5">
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
              rows={1}
              placeholder={
                actionMode === "reason_no"
                  ? "Neresi farklıydı? Yazabilirsiniz…"
                  : "İsterseniz buraya yazarak da anlatabilirsiniz…"
              }
              className="min-h-10 resize-none rounded-2xl bg-white/80 text-sm"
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
    </div>
  )
}
