"use client"

import { useLayoutEffect, useRef, useState } from "react"
import { IconVolume, IconVolumeOff } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"

export function PhotoAmbience({
  src,
  autoStart = false,
  onMuteChange,
}: {
  src: string
  autoStart?: boolean
  onMuteChange: (muted: boolean) => void
}) {
  const ref = useRef<HTMLAudioElement>(null)
  const [playing, setPlaying] = useState(false)

  useLayoutEffect(() => {
    const audio = ref.current
    if (!audio) return
    audio.volume = 0.55
    if (autoStart) void audio.play().catch(() => {})
    // Pause the captured element even when React has already cleared its ref.
    return () => audio.pause()
  }, [src, autoStart])

  return (
    <>
      <audio
        ref={ref}
        src={src}
        loop
        playsInline
        preload="none"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
      />
      <Button
        size="sm"
        variant="secondary"
        className="rounded-full"
        aria-label="Ortam sesi"
        aria-pressed={playing}
        onClick={() => {
          const audio = ref.current
          if (!audio) return
          if (audio.paused) {
            onMuteChange(false)
            void audio.play().catch(() => {})
          } else {
            audio.pause()
            onMuteChange(true)
          }
        }}
      >
        {playing ? <IconVolume /> : <IconVolumeOff />} Ortam
      </Button>
    </>
  )
}
