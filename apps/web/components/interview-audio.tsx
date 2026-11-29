"use client"

import { useEffect, useRef, useState } from "react"
import { Button } from "@workspace/ui/components/button"
import type { components } from "@/lib/api/schema"

type Speaker = NonNullable<components["schemas"]["MemoryInput"]["speaker"]>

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

function formatDuration(sec: number): string {
  const m = Math.floor(sec / 60)
  const s = sec % 60
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
}

export function InterviewAudio({
  cloudAllowed,
  busy,
  onEnableAudioConsent,
  onSubmit,
}: {
  cloudAllowed: boolean
  busy: boolean
  onEnableAudioConsent?: () => Promise<void>
  onSubmit: (file: File, speaker: Speaker, local: boolean) => Promise<void>
}) {
  const filePicker = useRef<HTMLInputElement>(null)
  const [phase, setPhase] = useState<
    "idle" | "starting" | "recording" | "sending"
  >("idle")
  const [seconds, setSeconds] = useState(0)
  const [clip, setClip] = useState<File>()
  const [savedNotice, setSavedNotice] = useState(false)
  const [enablingConsent, setEnablingConsent] = useState(false)
  const [error, setError] = useState("")
  const recorder = useRef<MediaRecorder | null>(null)
  const alive = useRef(false)

  const cloudAllowedRef = useRef(cloudAllowed)
  cloudAllowedRef.current = cloudAllowed

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
      const active = recorder.current
      if (active && active.state !== "inactive") active.stop()
      active?.stream.getTracks().forEach((track) => track.stop())
    }
  }, [])

  useEffect(() => {
    if (phase !== "recording") {
      setSeconds(0)
      return
    }
    const id = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(id)
  }, [phase])

  async function submit(file: File, forceCloud?: boolean) {
    setPhase("sending")
    setError("")
    setSavedNotice(false)
    try {
      const useLocal = forceCloud ? false : !cloudAllowedRef.current
      await onSubmit(file, "narrator", useLocal)
      if (alive.current) {
        setClip(undefined)
        setSavedNotice(true)
      }
    } catch (e) {
      if (alive.current) {
        setClip(file)
        setError(e instanceof Error ? e.message : "Ses eklenemedi.")
      }
    } finally {
      if (alive.current) setPhase("idle")
    }
  }

  const submitRef = useRef(submit)
  submitRef.current = submit

  async function start() {
    setError("")
    setSavedNotice(false)
    if (
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setError(
        "Mikrofon kaydı için HTTPS veya localhost üzerinden desteklenen bir tarayıcı kullanın. Ses dosyası da seçebilirsiniz."
      )
      return
    }
    setPhase("starting")
    let stream: MediaStream | undefined
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (!alive.current) {
        stream.getTracks().forEach((track) => track.stop())
        return
      }
      const mimeType = pickRecorderMime()
      const active = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream)
      recorder.current = active
      const chunks: Blob[] = []
      let failed = false
      active.ondataavailable = ({ data }) => {
        if (data.size) chunks.push(data)
      }
      active.onerror = () => {
        failed = true
        active.stream.getTracks().forEach((track) => track.stop())
        if (alive.current)
          setError("Kayıt kesildi. Mikrofonu kontrol edip tekrar deneyin.")
      }
      active.onstop = () => {
        active.stream.getTracks().forEach((track) => track.stop())
        recorder.current = null
        if (!alive.current) return
        setPhase("idle")
        if (failed) return
        if (!chunks.length) {
          setError("Kayıtta ses bulunamadı.")
          return
        }
        const type = active.mimeType || chunks[0]!.type || "audio/webm"
        const ext = type.includes("mp4")
          ? "m4a"
          : type.includes("ogg")
            ? "ogg"
            : "webm"
        const file = new File(chunks, `konusma.${ext}`, { type })
        if (!cloudAllowedRef.current) {
          setClip(file)
          return
        }
        void submitRef.current(file)
      }
      active.start(250)
      setPhase("recording")
    } catch {
      stream?.getTracks().forEach((track) => track.stop())
      if (alive.current) {
        setError(
          "Mikrofon açılamadı. Tarayıcının mikrofon iznini kontrol edin."
        )
        setPhase("idle")
      }
    }
  }

  async function handleConsent() {
    if (!onEnableAudioConsent || enablingConsent) return
    setEnablingConsent(true)
    setError("")
    try {
      await onEnableAudioConsent()
      if (clip && alive.current) {
        setEnablingConsent(false)
        await submit(clip, true)
      }
    } catch (e) {
      if (alive.current) {
        setError(e instanceof Error ? e.message : "Ses izni kaydedilemedi.")
      }
    } finally {
      if (alive.current) setEnablingConsent(false)
    }
  }

  return (
    <div
      role="group"
      aria-label="Ses ekle"
      className="flex flex-wrap items-center gap-2"
    >
      {phase === "recording" ? (
        <Button
          variant="destructive"
          onClick={() => {
            const active = recorder.current
            if (active?.state === "recording") {
              try {
                active.requestData()
              } catch {
                /* ignore */
              }
            }
            active?.stop()
          }}
          className="animate-pulse rounded-full"
        >
          Kaydı durdur ({formatDuration(seconds)})
        </Button>
      ) : (
        !clip && (
          <Button
            disabled={busy || phase !== "idle"}
            onClick={() => void start()}
            className="rounded-full"
          >
            {phase === "starting" ? "Mikrofon açılıyor…" : "Kaydı başlat"}
          </Button>
        )
      )}
      {!clip && phase === "idle" && (
        <Button
          variant="outline"
          disabled={busy}
          onClick={() => filePicker.current?.click()}
          className="rounded-full"
        >
          Ses kaydı seç
        </Button>
      )}
      <input
        hidden
        ref={filePicker}
        type="file"
        accept="audio/*"
        onChange={(e) => {
          const file = e.target.files?.[0]
          e.target.value = ""
          if (file) void submit(file)
        }}
      />
      {phase === "sending" && (
        <span role="status" className="text-xs text-muted-foreground">
          Ses ekleniyor…
        </span>
      )}
      {savedNotice && (
        <span role="status" className="text-xs text-emerald-700">
          Ses kaydı gönderildi ✓
        </span>
      )}
      {!cloudAllowed && onEnableAudioConsent && (
        <Button
          size="sm"
          variant="secondary"
          disabled={busy || enablingConsent || phase !== "idle"}
          onClick={() => void handleConsent()}
          className="rounded-full text-xs"
        >
          {enablingConsent
            ? "İzin veriliyor…"
            : clip
              ? "İzin ver ve gönder"
              : "Ses dökümüne izin ver"}
        </Button>
      )}
      {clip && (
        <>
          <span className="text-xs text-muted-foreground">{clip.name}</span>
          {cloudAllowed && (
            <Button
              disabled={busy || phase !== "idle"}
              onClick={() => void submit(clip)}
              className="rounded-full"
            >
              Kaydı ekle
            </Button>
          )}
          <Button
            variant="outline"
            disabled={phase !== "idle"}
            onClick={() => setClip(undefined)}
            className="rounded-full"
          >
            Vazgeç
          </Button>
        </>
      )}
      {error && (
        <p role="alert" className="w-full text-xs text-destructive">
          {error}
        </p>
      )}
    </div>
  )
}
