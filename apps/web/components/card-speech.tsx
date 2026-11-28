"use client"

import { useEffect, useRef, useState } from "react"

import { Button } from "@workspace/ui/components/button"

import {
  api,
  media,
  type Memory,
  restore,
  type VoiceClip,
} from "@/lib/api/client"

type Playback = {
  index?: number
  phase: "loading" | "ready" | "error"
  message?: string
}

export function CardSpeech({
  memoryId,
  card,
  tokens,
  onSettled,
}: {
  memoryId: string
  card: NonNullable<Memory["card"]>
  tokens: Record<string, string>
  onSettled: () => void
}) {
  const player = useRef<HTMLAudioElement>(null)
  const pending = useRef<AbortController | null>(null)
  const [playback, setPlayback] = useState<Playback>()

  useEffect(() => {
    const audio = player.current
    return () => {
      pending.current?.abort()
      audio?.pause()
    }
  }, [])

  async function listen(index?: number) {
    const audio = player.current
    if (!audio) return
    pending.current?.abort()
    const request = new AbortController()
    pending.current = request
    audio.pause()
    audio.removeAttribute("src")
    audio.load()
    setPlayback({ index, phase: "loading" })
    const query = index === undefined ? "" : `?question_index=${index}`
    try {
      const clip = await api<VoiceClip>(
        `/api/memories/${memoryId}/speech${query}`,
        {
          method: "POST",
          signal: request.signal,
        }
      )
      if (request.signal.aborted) return
      audio.src = media(clip.url)
      setPlayback({ index, phase: "ready" })
      try {
        await audio.play()
      } catch (error) {
        // Bazı tarayıcılar hazırlık sonrası oynatmak için denetimlere bir dokunuş daha ister.
        if (
          !(error instanceof DOMException && error.name === "NotAllowedError")
        )
          throw error
      }
    } catch (error) {
      if (!request.signal.aborted) {
        setPlayback({
          index,
          phase: "error",
          message:
            error instanceof Error &&
            !(error instanceof TypeError || error instanceof DOMException)
              ? error.message
              : "Ses oynatılamadı. Yeniden deneyin.",
        })
      }
    } finally {
      if (!request.signal.aborted) onSettled()
    }
  }

  function listenButton(index?: number) {
    const selected = playback && playback.index === index
    const label =
      index === undefined ? "Anlatımı dinle" : `${index + 1}. soruyu dinle`
    return (
      <Button
        size="sm"
        variant="outline"
        aria-label={
          selected && playback.phase === "error"
            ? `${label}, yeniden dene`
            : label
        }
        disabled={selected && playback.phase === "loading"}
        onClick={() => listen(index)}
      >
        {selected && playback.phase === "error"
          ? "Yeniden dene"
          : index === undefined
            ? "Anlatımı dinle"
            : "Dinle"}
      </Button>
    )
  }

  const questions = card.follow_up_questions ?? []
  const clipLabel =
    playback?.index === undefined ? "Anlatım" : `${playback.index + 1}. soru`
  return (
    <div className="grid gap-3">
      {card.narration?.trim() && (
        <div className="grid justify-items-start gap-1">
          <h3 className="font-medium">Anlatım</h3>
          <p>{restore(card.narration, tokens)}</p>
          {listenButton()}
        </div>
      )}
      {questions.some((q) => q.trim()) && (
        <div>
          <h3 className="font-medium">Bir sonraki sohbette sorun</h3>
          <ul className="grid gap-1">
            {questions.map(
              (question, index) =>
                question.trim() && (
                  <li
                    key={index}
                    className="flex items-center justify-between gap-2"
                  >
                    <span>{restore(question, tokens)}</span>
                    {listenButton(index)}
                  </li>
                )
            )}
          </ul>
        </div>
      )}
      <div role="status" className="empty:hidden">
        {playback?.phase === "loading" && "Ses hazırlanıyor…"}
        {playback?.phase === "ready" && clipLabel}
        {playback?.phase === "error" && (
          <span className="text-destructive">{playback.message}</span>
        )}
      </div>
      <audio
        ref={player}
        controls
        hidden={playback?.phase !== "ready"}
        className="w-full"
        aria-label={clipLabel}
        onError={() => {
          if (player.current?.error && playback?.phase === "ready") {
            setPlayback({
              ...playback,
              phase: "error",
              message: "Ses oynatılamadı. Yeniden deneyin.",
            })
          }
        }}
      />
    </div>
  )
}
