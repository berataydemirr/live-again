"use client"

import { useCallback, useEffect, useMemo, useRef, useState } from "react"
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
  api,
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
  onPersonChange?: (next: Person) => void
  onMemoryChange: (next: Memory) => void
  onExitToSky: () => void
  onBackHome: () => void
}

type ActionMode = "idle" | "yes_choice" | "yes_detail" | "reason_no"

type AudioQueueItem = {
  id: string
  url: string
}

const MIME_CANDIDATES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/mp4",
] as const

const SPEECH_THRESHOLD = 0.025
const SILENCE_THRESHOLD = 0.015
const MIN_SPEECH_MS = 250
const SILENCE_STOP_MS = 1600
const NO_SPEECH_TIMEOUT_MS = 12000
const MAX_CLIP_MS = 45000
const AUTO_LISTEN_DELAY_MS = 350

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
  onPersonChange,
  onMemoryChange,
  onExitToSky,
  onBackHome,
}: VoiceInterviewProps) {
  const audioRef = useRef<HTMLAudioElement>(null)
  const seenTurnIdsRef = useRef<Set<string>>(new Set())
  const audioQueueRef = useRef<AudioQueueItem[]>([])
  const recorderRef = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const audioCtxRef = useRef<AudioContext | null>(null)
  const rafRef = useRef<number | null>(null)
  const autoListenTimerRef = useRef<number | null>(null)
  const discardRecordingRef = useRef(false)
  const abortRef = useRef<AbortController | null>(null)
  const aliveRef = useRef(true)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const chatEndRef = useRef<HTMLDivElement>(null)

  const [text, setText] = useState("")
  const [started, setStarted] = useState(
    () => (mem.interview?.turns?.length ?? 0) > 0
  )
  const [handsFree, setHandsFree] = useState(true)
  const [recording, setRecording] = useState(false)
  const [voiceLevel, setVoiceLevel] = useState(0)
  const [submitting, setSubmitting] = useState(false)
  const [resetting, setResetting] = useState(false)
  const [grantingConsent, setGrantingConsent] = useState(false)
  const [actionMode, setActionMode] = useState<ActionMode>("idle")
  const [isPlaying, setIsPlaying] = useState(false)
  const [autoplayBlocked, setAutoplayBlocked] = useState(false)
  const [error, setError] = useState("")

  const interview = mem.interview
  const attempts = interview?.attempts ?? []
  const turns: InterviewTurn[] = useMemo(
    () => interview?.turns ?? [],
    [interview?.turns]
  )
  const currentAttempt =
    attempts.find((a) => a.id === interview?.current_attempt_id) ?? null
  const latestAiTurn = [...turns].reverse().find((t) => t.role === "ai") ?? null

  const completed = Boolean(interview?.completed)
  const isGenerating = mem.jobs?.roportaj?.status === "running"
  const jobError =
    mem.jobs?.roportaj?.status === "error" ? mem.jobs.roportaj.error : ""
  const cloudAudioAllowed = Boolean(person?.consent?.audio)
  const audioMode: "auto" | "local" = cloudAudioAllowed ? "auto" : "local"
  const busy = submitting || resetting || isGenerating

  const handsFreeRef = useRef(handsFree)
  const startedRef = useRef(started)
  const cloudAudioAllowedRef = useRef(cloudAudioAllowed)
  const completedRef = useRef(completed)
  const busyRef = useRef(busy)
  const recordingRef = useRef(recording)
  const actionModeRef = useRef(actionMode)
  const currentAttemptIdRef = useRef(interview?.current_attempt_id)
  const audioModeRef = useRef(audioMode)
  const memIdRef = useRef(mem.id)

  useEffect(() => {
    handsFreeRef.current = handsFree
    startedRef.current = started
    cloudAudioAllowedRef.current = cloudAudioAllowed
    completedRef.current = completed
    busyRef.current = busy
    recordingRef.current = recording
    actionModeRef.current = actionMode
    currentAttemptIdRef.current = interview?.current_attempt_id
    audioModeRef.current = audioMode
    memIdRef.current = mem.id
  })

  const clearAutoListenTimer = useCallback(() => {
    if (autoListenTimerRef.current !== null) {
      window.clearTimeout(autoListenTimerRef.current)
      autoListenTimerRef.current = null
    }
  }, [])

  const cleanupAudioMonitor = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current)
      rafRef.current = null
    }
    const ctx = audioCtxRef.current
    audioCtxRef.current = null
    if (ctx && ctx.state !== "closed") {
      void ctx.close().catch(() => {})
    }
    setVoiceLevel(0)
  }, [])

  const stopActiveRecorder = useCallback(
    (discard: boolean) => {
      clearAutoListenTimer()
      discardRecordingRef.current = discard
      const active = recorderRef.current
      if (active && active.state !== "inactive") {
        try {
          active.stop()
        } catch {
          /* ignore inactive stop */
        }
      } else {
        cleanupAudioMonitor()
        stopMediaStream(streamRef.current)
        streamRef.current = null
        recorderRef.current = null
        if (aliveRef.current) setRecording(false)
      }
    },
    [cleanupAudioMonitor, clearAutoListenTimer]
  )

  useEffect(() => {
    aliveRef.current = true
    const audio = audioRef.current
    const seenIds = seenTurnIdsRef.current
    const queue = audioQueueRef.current
    return () => {
      aliveRef.current = false
      clearAutoListenTimer()
      abortRef.current?.abort()
      stopActiveRecorder(true)
      queue.length = 0
      seenIds.clear()
      audio?.pause()
    }
  }, [mem.id, clearAutoListenTimer, stopActiveRecorder])

  const playAudioItem = useCallback((item: AudioQueueItem) => {
    const audio = audioRef.current
    if (!audio || !item.url) return
    audio.src = media(item.url)
    audio.play().catch((err: unknown) => {
      if (err instanceof DOMException && err.name === "NotAllowedError") {
        if (aliveRef.current) setAutoplayBlocked(true)
        return
      }
      if (isAbortError(err)) return
    })
  }, [])

  useEffect(() => {
    const audio = audioRef.current
    if (!audio) return

    const newClips: AudioQueueItem[] = []
    for (const turn of turns) {
      if (
        turn.role === "ai" &&
        turn.audio_url &&
        !seenTurnIdsRef.current.has(turn.id)
      ) {
        seenTurnIdsRef.current.add(turn.id)
        newClips.push({ id: turn.id, url: turn.audio_url })
      }
    }
    if (newClips.length === 0) return

    const activelyPlaying = !audio.paused && !audio.ended && Boolean(audio.src)
    if (activelyPlaying) {
      audioQueueRef.current.push(...newClips)
      return
    }

    const [first, ...rest] = newClips
    if (rest.length > 0) {
      audioQueueRef.current.push(...rest)
    }
    if (first) {
      playAudioItem(first)
    }
  }, [turns, playAudioItem])

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" })
  }, [turns.length, isGenerating])

  function stopPlayback() {
    audioQueueRef.current = []
    const audio = audioRef.current
    if (audio && !audio.paused) {
      audio.pause()
    }
    setIsPlaying(false)
  }

  async function handleReplayAudio(turnUrl?: string) {
    const audio = audioRef.current
    const url = turnUrl ?? latestAiTurn?.audio_url
    if (!audio || !url) return
    clearAutoListenTimer()
    audioQueueRef.current = []
    const nextSrc = media(url)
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

  const submitTurn = useCallback(
    async (payload: {
      text?: string
      audio?: Blob
      filename?: string
      verdictHint?: "auto" | "yes" | "no" | "force_retry" | "done"
    }) => {
      if (submitting || resetting || isGenerating) return
      clearAutoListenTimer()
      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller

      setSubmitting(true)
      setError("")
      try {
        const hasAttempt = Boolean(currentAttemptIdRef.current)
        const res = hasAttempt
          ? await replyVoiceInterview(
              memIdRef.current,
              {
                text: payload.text,
                audio: payload.audio,
                filename: payload.filename,
                verdictHint: payload.verdictHint ?? "auto",
                audioMode: audioModeRef.current,
              },
              controller.signal
            )
          : await startVoiceInterview(
              memIdRef.current,
              {
                text: payload.text,
                audio: payload.audio,
                filename: payload.filename,
                audioMode: audioModeRef.current,
              },
              controller.signal
            )

        if (!aliveRef.current || controller.signal.aborted) return
        setStarted(true)
        onMemoryChange(res.memory)
        if (payload.text !== undefined) setText("")
        setActionMode("idle")
      } catch (err) {
        if (
          isAbortError(err) ||
          controller.signal.aborted ||
          !aliveRef.current
        ) {
          return
        }
        setError(err instanceof Error ? err.message : "Yanıt gönderilemedi.")
      } finally {
        if (aliveRef.current && !controller.signal.aborted) {
          setSubmitting(false)
        }
      }
    },
    [clearAutoListenTimer, isGenerating, onMemoryChange, resetting, submitting]
  )

  const submitTurnRef = useRef(submitTurn)
  useEffect(() => {
    submitTurnRef.current = submitTurn
  })

  function currentVerdictHint(): "auto" | "yes" | "no" {
    const mode = actionModeRef.current
    if (mode === "reason_no") return "no"
    if (mode === "yes_detail") return "yes"
    return "auto"
  }

  const startRecording = useCallback(
    async (autoArmed: boolean) => {
      if (recordingRef.current || busyRef.current) return
      clearAutoListenTimer()
      stopPlayback()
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
        discardRecordingRef.current = false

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
          cleanupAudioMonitor()
          stopMediaStream(recorder.stream)
          streamRef.current = null
          recorderRef.current = null
          if (aliveRef.current) {
            setRecording(false)
            setError("Kayıt sırasında bir sorun oluştu. Tekrar deneyin.")
          }
        }

        recorder.onstop = () => {
          cleanupAudioMonitor()
          stopMediaStream(recorder.stream)
          streamRef.current = null
          recorderRef.current = null
          const discarded = discardRecordingRef.current
          discardRecordingRef.current = false
          if (!aliveRef.current) return
          setRecording(false)
          if (failed || discarded) return
          if (chunks.length === 0) {
            if (!autoArmed) {
              setError(
                "Ses kaydı boş görünüyor; biraz daha uzun konuşmayı deneyin."
              )
            }
            return
          }
          const resolvedType =
            recorder.mimeType || chunks[0]?.type || "audio/webm"
          const ext = resolvedType.includes("mp4") ? "m4a" : "webm"
          const blob = new Blob(chunks, { type: resolvedType })
          void submitTurnRef.current({
            audio: blob,
            filename: `roportaj.${ext}`,
            verdictHint: currentVerdictHint(),
          })
        }

        // Live VAD & voice pulse meter
        if (typeof AudioContext !== "undefined") {
          try {
            const ctx = new AudioContext()
            audioCtxRef.current = ctx
            const source = ctx.createMediaStreamSource(stream)
            const analyser = ctx.createAnalyser()
            analyser.fftSize = 1024
            source.connect(analyser)
            const data = new Float32Array(analyser.fftSize)

            const recordStart = performance.now()
            let speechStartedAt: number | null = null
            let speechDetected = false
            let silenceStartedAt: number | null = null

            const tick = () => {
              if (
                !aliveRef.current ||
                recorderRef.current !== recorder ||
                recorder.state !== "recording"
              ) {
                return
              }
              analyser.getFloatTimeDomainData(data)
              let sum = 0
              for (let i = 0; i < data.length; i += 1) {
                const sample = data[i] ?? 0
                sum += sample * sample
              }
              const rms = Math.sqrt(sum / data.length)
              setVoiceLevel(Math.min(1, rms * 8))

              const now = performance.now()
              if (rms > SPEECH_THRESHOLD) {
                if (speechStartedAt === null) speechStartedAt = now
                if (now - speechStartedAt >= MIN_SPEECH_MS) {
                  speechDetected = true
                }
                silenceStartedAt = null
              } else if (rms < SILENCE_THRESHOLD) {
                speechStartedAt = null
                if (speechDetected) {
                  if (silenceStartedAt === null) silenceStartedAt = now
                  if (
                    handsFreeRef.current &&
                    now - silenceStartedAt >= SILENCE_STOP_MS
                  ) {
                    stopActiveRecorder(false)
                    return
                  }
                } else if (
                  autoArmed &&
                  now - recordStart >= NO_SPEECH_TIMEOUT_MS
                ) {
                  stopActiveRecorder(true)
                  return
                }
              }

              if (now - recordStart >= MAX_CLIP_MS) {
                stopActiveRecorder(false)
                return
              }

              rafRef.current = requestAnimationFrame(tick)
            }

            rafRef.current = requestAnimationFrame(tick)
          } catch {
            /* AudioContext optional; manual stop still works */
          }
        }

        recorder.start(250)
        setRecording(true)
        setStarted(true)
      } catch {
        cleanupAudioMonitor()
        stopMediaStream(stream)
        streamRef.current = null
        if (aliveRef.current) {
          setRecording(false)
          setError("Mikrofon izni alınamadı. Tarayıcı ayarlarını kontrol edin.")
        }
      }
    },
    [cleanupAudioMonitor, clearAutoListenTimer, stopActiveRecorder]
  )

  function handleAudioEnded() {
    const nextItem = audioQueueRef.current.shift()
    if (nextItem) {
      playAudioItem(nextItem)
      return
    }
    setIsPlaying(false)
    if (
      handsFreeRef.current &&
      startedRef.current &&
      cloudAudioAllowedRef.current &&
      !completedRef.current &&
      !busyRef.current &&
      !recordingRef.current
    ) {
      clearAutoListenTimer()
      autoListenTimerRef.current = window.setTimeout(() => {
        autoListenTimerRef.current = null
        if (
          aliveRef.current &&
          handsFreeRef.current &&
          !completedRef.current &&
          !busyRef.current &&
          !recordingRef.current
        ) {
          void startRecording(true)
        }
      }, AUTO_LISTEN_DELAY_MS)
    }
  }

  async function handleStartConversation() {
    if (busy || recording) return
    setStarted(true)
    setError("")
    // Unlock audio element synchronously inside user gesture
    const audio = audioRef.current
    if (audio && !audio.src) {
      try {
        audio.load()
      } catch {
        /* ignore */
      }
    }
    if (turns.length === 0 && !currentAttempt) {
      await submitTurn({})
    } else if (latestAiTurn?.audio_url) {
      await handleReplayAudio(latestAiTurn.audio_url)
    }
  }

  async function handleGrantAudioConsent() {
    if (!person || grantingConsent) return
    setGrantingConsent(true)
    setError("")
    try {
      const updated = await api<Person>(`/api/persons/${person.id}`, {
        method: "PUT",
        body: JSON.stringify({
          display_name: person.display_name,
          birth_year: person.birth_year ?? null,
          hometown: person.hometown ?? null,
          relatives: person.relatives ?? [],
          sensitive_terms: person.sensitive_terms ?? [],
          consent: {
            audio: true,
            likeness: Boolean(person.consent?.likeness),
            research: person.consent?.research ?? true,
          },
        }),
      })
      if (aliveRef.current) {
        onPersonChange?.(updated)
      }
    } catch (err) {
      if (aliveRef.current) {
        setError(
          err instanceof Error
            ? err.message
            : "Ses izni kaydedilemedi, lütfen tekrar deneyin."
        )
      }
    } finally {
      if (aliveRef.current) setGrantingConsent(false)
    }
  }

  async function handleTextSubmit() {
    const trimmed = text.trim()
    if (!trimmed || busy || recording) return
    stopPlayback()
    await submitTurn({
      text: trimmed,
      verdictHint: currentVerdictHint(),
    })
  }

  async function handleMicToggle() {
    if (recording) {
      stopActiveRecorder(false)
      return
    }
    if (isPlaying && busy) {
      stopPlayback()
      return
    }
    await startRecording(false)
  }

  async function handleReset() {
    if (busy || recording) return
    clearAutoListenTimer()
    stopPlayback()
    abortRef.current?.abort()
    setResetting(true)
    setError("")
    try {
      const next = await resetVoiceInterview(mem.id)
      if (!aliveRef.current) return
      seenTurnIdsRef.current.clear()
      audioQueueRef.current = []
      setActionMode("idle")
      setStarted(false)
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
  const proposals = latestAiTurn?.proposals ?? []

  const micStatusLabel = recording
    ? handsFree
      ? "Seni dinliyorum… (durunca otomatik gönderilir)"
      : "Kaydediliyor… bitince dokun"
    : submitting
      ? "Yanıtın dinleniyor…"
      : isGenerating
        ? "Yeni sahne çiziliyor…"
        : isPlaying
          ? "Asistan konuşuyor… (bölmek için dokun)"
          : "Konuşmak için dokun"

  return (
    <div className="relative mx-auto flex min-h-[calc(100dvh-2rem)] w-full max-w-6xl flex-col gap-4 px-4 py-5 md:px-6">
      <audio
        ref={audioRef}
        className="hidden"
        onPlay={() => {
          setIsPlaying(true)
          setAutoplayBlocked(false)
        }}
        onPause={() => setIsPlaying(false)}
        onEnded={handleAudioEnded}
        onError={handleAudioEnded}
      />

      {/* Top sky navigation */}
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => {
              stopPlayback()
              stopActiveRecorder(true)
              onBackHome()
            }}
            className="rounded-full bg-white/65 backdrop-blur-sm hover:bg-white/90"
          >
            <IconArrowLeft className="size-4" />
            Ana ekran
          </Button>
          <span className="font-heading text-lg text-foreground/90 md:text-xl">
            {displayTitle}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant={handsFree ? "default" : "outline"}
            onClick={() => {
              clearAutoListenTimer()
              setHandsFree((prev) => !prev)
            }}
            className="rounded-full"
          >
            {handsFree ? "Kesintisiz sesli mod: Açık" : "Manuel mod"}
          </Button>

          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => {
              stopPlayback()
              stopActiveRecorder(true)
              onExitToSky()
            }}
            className="rounded-full bg-white/75 shadow-xs backdrop-blur-sm hover:bg-white"
          >
            <IconCloud className="size-4" />
            Gökyüzü
          </Button>
        </div>
      </header>

      {/* Main 2-column stage: Visual on left, live back-and-forth voice convo on right */}
      <div className="grid flex-1 items-start gap-5 lg:grid-cols-[1.15fr_0.85fr]">
        {/* Left: Single-image Visual Stage */}
        <section aria-label="Anı sahnesi" className="flex flex-col gap-3">
          {currentAttempt && currentAttempt.url ? (
            <PixelAsciiMedia
              variant="sky"
              className="mx-auto aspect-[4/3] w-full"
              src={media(currentAttempt.url)}
              alt={restore(
                currentAttempt.summary_tr || displayTitle,
                mem.tokens
              )}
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
            <div className="mist-panel relative mx-auto flex aspect-[4/3] w-full flex-col items-center justify-center gap-3 p-8 text-center">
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
                    Sesli Anı Sohbeti
                  </h2>
                  <p className="max-w-md text-sm text-muted-foreground">
                    Asistan sizinle sesli konuşarak anıyı dinleyecek, sahneyi
                    çizecek ve birlikte adım adım iyileştireceksiniz.
                  </p>
                  {!started && turns.length === 0 && (
                    <Button
                      type="button"
                      size="lg"
                      disabled={busy}
                      onClick={() => void handleStartConversation()}
                      className="mt-2 rounded-full px-6"
                    >
                      <IconVolume className="size-4" />
                      Sesli sohbete başla
                    </Button>
                  )}
                </>
              )}
            </div>
          )}

          {/* Quick image verdict buttons when an image is visible */}
          {!completed && currentAttempt && (
            <div className="mist-panel flex flex-col gap-2.5 p-3.5">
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

          {completed && (
            <div className="mist-panel flex flex-wrap items-center justify-between gap-3 p-4">
              <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                <IconCheck className="size-4 text-primary" />
                <span>Bu anı sahnesi kaydedildi ve gökyüzüne eklendi.</span>
              </div>
              <Button
                type="button"
                size="sm"
                onClick={() => {
                  stopPlayback()
                  onExitToSky()
                }}
                className="rounded-full"
              >
                <IconCloud className="size-4" />
                Gökyüzünde gör
              </Button>
            </div>
          )}
        </section>

        {/* Right: Live Back-and-Forth Voice Conversation */}
        <section
          aria-label="Sesli sohbet akışı"
          className="mist-panel flex flex-col gap-3.5 p-4 md:p-5"
        >
          <div className="flex items-center justify-between gap-2 border-b border-border/50 pb-2.5">
            <div>
              <h3 className="font-heading text-base text-foreground">
                Karşılıklı Konuşma
              </h3>
              <p className="text-xs text-muted-foreground">{micStatusLabel}</p>
            </div>

            {latestAiTurn?.audio_url && (
              <Button
                type="button"
                size="xs"
                variant={autoplayBlocked ? "default" : "outline"}
                onClick={() => void handleReplayAudio()}
                className="rounded-full bg-white/80"
              >
                <IconVolume className="size-3.5" />
                {isPlaying
                  ? "Dinleniyor"
                  : autoplayBlocked
                    ? "Sesi aç"
                    : "Tekrar dinle"}
              </Button>
            )}
          </div>

          {/* Inline consent grant if audio upload isn't enabled yet */}
          {!cloudAudioAllowed && person && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-primary/25 bg-accent/45 px-3.5 py-2.5 text-xs">
              <span className="text-foreground/90">
                Sesle cevap verebilmek için ses dökümü izni gerekiyor.
              </span>
              <Button
                type="button"
                size="xs"
                disabled={grantingConsent}
                onClick={() => void handleGrantAudioConsent()}
                className="rounded-full"
              >
                {grantingConsent ? "Açılıyor…" : "Sesli yanıtı aç"}
              </Button>
            </div>
          )}

          {/* Chronological chat bubbles (AI + User transcripts) */}
          <div className="mist-scroll flex max-h-[320px] min-h-[180px] flex-col gap-2.5 overflow-y-auto pr-1">
            {turns.length === 0 ? (
              <div className="flex flex-1 flex-col items-center justify-center gap-2 py-8 text-center">
                <p className="text-sm text-muted-foreground">
                  {started
                    ? "Asistan hazırlanıyor…"
                    : "Başlamak için 'Sesli sohbete başla' tuşuna dokunun veya mikrofonla anıyı anlatın."}
                </p>
                {!started && (
                  <Button
                    type="button"
                    size="sm"
                    disabled={busy}
                    onClick={() => void handleStartConversation()}
                    className="rounded-full"
                  >
                    <IconVolume className="size-3.5" />
                    Sesli sohbete başla
                  </Button>
                )}
              </div>
            ) : (
              turns.map((turn) => (
                <div
                  key={turn.id}
                  className={cn(
                    "flex flex-col gap-1 rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed",
                    turn.role === "ai"
                      ? "self-start bg-secondary/75 text-foreground"
                      : "self-end bg-primary/12 text-foreground"
                  )}
                >
                  <div className="flex items-center justify-between gap-2 text-[11px] font-semibold text-primary">
                    <span>{turn.role === "ai" ? "Asistan" : "Siz"}</span>
                    {turn.role === "ai" && turn.audio_url && (
                      <button
                        type="button"
                        onClick={() => void handleReplayAudio(turn.audio_url)}
                        className="inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[10px] font-medium text-foreground/75 hover:bg-white/70"
                      >
                        <IconVolume className="size-3" />
                        Dinle
                      </button>
                    )}
                  </div>
                  <p>{restore(turn.text, mem.tokens)}</p>
                </div>
              ))
            )}
            <div ref={chatEndRef} />
          </div>

          {/* Clickable AI proposals */}
          {proposals.length > 0 && !completed && (
            <div className="flex flex-wrap items-center gap-1.5">
              {proposals.map((proposal, index) => (
                <button
                  key={`${index}-${proposal}`}
                  type="button"
                  disabled={busy || recording}
                  onClick={() => {
                    stopPlayback()
                    void submitTurn({
                      text: proposal,
                      verdictHint: currentAttempt ? "yes" : "auto",
                    })
                  }}
                  className="rounded-full border border-border/80 bg-white/80 px-3 py-1 text-xs font-medium text-foreground transition-colors hover:bg-accent disabled:opacity-50"
                >
                  {restore(proposal, mem.tokens)}
                </button>
              ))}
            </div>
          )}

          {/* Voice Mic Orb + Text fallback — her zaman ekranda kalır */}
          <div className="flex flex-col gap-3 border-t border-border/50 pt-3">
            <div className="flex items-center justify-center gap-3">
              <div className="relative flex items-center justify-center">
                {recording && (
                  <span
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-0 rounded-full bg-destructive/25 transition-transform duration-75"
                    style={{
                      transform: `scale(${1 + voiceLevel * 0.45})`,
                    }}
                  />
                )}
                <Button
                  type="button"
                  size="lg"
                  variant={recording ? "destructive" : "default"}
                  disabled={busy && !isPlaying}
                  onClick={() => void handleMicToggle()}
                  className="relative z-10 rounded-full px-6"
                >
                  {recording ? (
                    <>
                      <IconPlayerStop className="size-4" />
                      Durdur ve gönder
                    </>
                  ) : isPlaying ? (
                    <>
                      <IconMicrophone className="size-4" />
                      {busy ? "Sesi sustur" : "Böl ve konuş"}
                    </>
                  ) : submitting ? (
                    <>
                      <IconLoader2 className="size-4 animate-spin" />
                      İşleniyor…
                    </>
                  ) : (
                    <>
                      <IconMicrophone className="size-4" />
                      {completed ? "Konuşmaya devam et" : "Konuş"}
                    </>
                  )}
                </Button>
              </div>
            </div>

            <div className="flex items-end gap-2">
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
                    : "İsterseniz yazarak da yanıt verebilirsiniz…"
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

          {(error || jobError) && (
            <div
              role="alert"
              className="rounded-2xl border border-destructive/30 bg-destructive/10 px-3.5 py-2 text-xs text-destructive"
            >
              {error || jobError}
            </div>
          )}

          <div className="flex justify-end">
            <Button
              type="button"
              size="xs"
              variant="outline"
              disabled={busy || recording}
              onClick={() => void handleReset()}
              className="rounded-full bg-white/75"
            >
              <IconRotateClockwise className="size-3.5" />
              {resetting ? "Sıfırlanıyor…" : "Baştan başla"}
            </Button>
          </div>
        </section>
      </div>
    </div>
  )
}
