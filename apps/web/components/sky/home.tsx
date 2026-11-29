"use client"

import { useEffect, useState } from "react"
import { IconMicrophone } from "@tabler/icons-react"

import { PieMenu, type PieAction } from "@/components/sky/pie-menu"
import { Button } from "@workspace/ui/components/button"

export function Home({
  heroRef,
  hasSky,
  onAction,
  onEnterSky,
  onOpenInterview,
}: {
  heroRef: React.RefObject<HTMLDivElement | null>
  hasSky: boolean
  onAction: (action: PieAction) => void
  onEnterSky: () => void
  onOpenInterview?: () => void
}) {
  const [cloudW, setCloudW] = useState(520)

  useEffect(() => {
    const update = () => {
      const vw = window.innerWidth
      const vh = window.innerHeight
      setCloudW(Math.round(Math.min(vw * 0.64, vh * 0.42, 480)))
    }
    update()
    window.addEventListener("resize", update)
    return () => window.removeEventListener("resize", update)
  }, [])

  const radius = Math.round(
    Math.min(cloudW * 0.5, Math.max(135, cloudW * 0.48))
  )

  return (
    <div className="relative flex min-h-screen flex-col items-center justify-between px-4 pt-8 pb-36">
      <header className="relative z-10 flex max-w-xl flex-col items-center text-center">
        <h1 className="font-heading text-4xl tracking-tight text-foreground md:text-5xl">
          Live Again
        </h1>
        <p className="mt-2 text-sm text-foreground/75 md:text-base">
          Aileler için rüyamsı sentetik anılar. Kişisel veriler bu cihazda
          kalır; dışarıya yalnızca maskelenmiş içerik gider.
        </p>
        <p className="mt-1 text-[11px] text-muted-foreground">
          Üretilen görseller sentetik anıdır, belge değildir.
        </p>
      </header>

      <div
        ref={heroRef}
        className="relative z-10 my-auto flex items-center justify-center"
        style={{ width: cloudW, height: Math.round(cloudW * (432 / 578)) }}
      >
        <div className="sky-float cloud-frame-shadow relative h-full w-full">
          <img
            src="/clouds/white-cloud.png"
            alt=""
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 h-full w-full scale-105 object-contain opacity-75 blur-xl"
          />
          <img
            src="/clouds/white-cloud.png"
            alt="Ana bulut"
            className="pointer-events-none relative h-full w-full object-contain"
          />
          {(hasSky || onOpenInterview) && (
            <div className="absolute inset-0 flex flex-wrap items-center justify-center gap-2 px-4">
              {hasSky && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={onEnterSky}
                  className="rounded-full bg-white/80 shadow-xs backdrop-blur-xs hover:bg-white"
                >
                  Anıya dön
                </Button>
              )}
              {onOpenInterview && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={onOpenInterview}
                  className="rounded-full bg-white/80 shadow-xs backdrop-blur-xs hover:bg-white"
                >
                  <IconMicrophone className="mr-1.5 size-3.5" />
                  Sesli Röportaj
                </Button>
              )}
            </div>
          )}
        </div>

        <PieMenu radius={radius} onSelect={onAction} />
      </div>

      <div className="h-8" aria-hidden="true" />
    </div>
  )
}
