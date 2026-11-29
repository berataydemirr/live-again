"use client"

import { useEffect, useRef, useState } from "react"
import { Button } from "@workspace/ui/components/button"
import type { components } from "@/lib/api/schema"

type Speaker = NonNullable<components["schemas"]["MemoryInput"]["speaker"]>

export function InterviewAudio({
  cloudAllowed,
  busy,
  onSubmit,
}: {
  cloudAllowed: boolean
  busy: boolean
  onSubmit: (file: File, speaker: Speaker, local: boolean) => Promise<void>
}) {
  const filePicker = useRef<HTMLInputElement>(null)
  const [phase, setPhase] = useState<
    "idle" | "starting" | "recording" | "sending"
  >("idle")
  const [clip, setClip] = useState<File>()
  const [error, setError] = useState("")
  const recorder = useRef<MediaRecorder | null>(null)
  const alive = useRef(false)

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
      const active = recorder.current
      if (active && active.state !== "inactive") active.stop()
      active?.stream.getTracks().forEach((track) => track.stop())
    }
  }, [])

  async function start() {
    setError("")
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
      const active = new MediaRecorder(stream)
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
        const type = active.mimeType || chunks[0]!.type
        const ext = type.includes("mp4")
          ? "m4a"
          : type.includes("ogg")
            ? "ogg"
            : "webm"
        setClip(new File(chunks, `konusma.${ext}`, { type }))
      }
      active.start()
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

  async function submit(file: File) {
    setPhase("sending")
    setError("")
    try {
      await onSubmit(file, "narrator", !cloudAllowed)
      if (alive.current) setClip(undefined)
    } catch (e) {
      if (alive.current) {
        setClip(file)
        setError(e instanceof Error ? e.message : "Ses eklenemedi.")
      }
    } finally {
      if (alive.current) setPhase("idle")
    }
  }

  return (
    <div
      role="group"
      aria-label="Ses ekle"
      className="flex flex-wrap items-center gap-2"
    >
      {phase === "recording" ? (
        <Button onClick={() => recorder.current?.stop()}>Kaydı durdur</Button>
      ) : (
        !clip && (
          <Button disabled={busy || phase !== "idle"} onClick={start}>
            {phase === "starting" ? "Mikrofon açılıyor…" : "Kaydı başlat"}
          </Button>
        )
      )}
      {!clip && phase === "idle" && (
        <Button
          variant="outline"
          disabled={busy}
          onClick={() => filePicker.current?.click()}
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
      {phase === "sending" && <span role="status">Ses ekleniyor…</span>}
      {clip && (
        <>
          <span>{clip.name}</span>
          <Button
            disabled={busy || phase !== "idle"}
            onClick={() => void submit(clip)}
          >
            Kaydı ekle
          </Button>
          <Button
            variant="outline"
            disabled={phase !== "idle"}
            onClick={() => setClip(undefined)}
          >
            Vazgeç
          </Button>
        </>
      )}
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
    </div>
  )
}
