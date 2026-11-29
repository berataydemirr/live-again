"use client"

import { IconArrowUpRight, IconMicrophone, IconPlus } from "@tabler/icons-react"
import {
  ImageStreamHero,
  type StreamImage,
} from "@/components/ui/image-stream-hero"
import { Wordmark } from "@/components/wordmark"

// Albümdeki örnek aile fotoğrafları: koridorda akan kartlar (dış istek yok)
const STREAM: StreamImage[] = [
  { src: "/album/guverte.png", alt: "Vapur güvertesi" },
  { src: "/album/galata.jpg", alt: "Galata" },
  { src: "/album/sofra.webp", alt: "Aile sofrası" },
  { src: "/album/halic.jpg", alt: "Haliç" },
  { src: "/album/bisiklet.webp", alt: "Bisiklet" },
  { src: "/album/cesme.jpg", alt: "Çeşme" },
  { src: "/album/vapur.webp", alt: "Vapur" },
  { src: "/album/tophane.jpg", alt: "Tophane" },
]

export function Home({
  onOpenArchive,
  onCreate,
  onResume,
  onInterview,
}: {
  onOpenArchive: () => void
  onCreate: () => void
  onResume?: () => void
  onInterview?: () => void
}) {
  return (
    <ImageStreamHero
      images={STREAM}
      axis={42}
      speed={38}
      className="min-h-svh w-full bg-[#191712] text-stone-50"
    >
      {/* Üst ve alt yazının okunması için dengeli sinematik örtü; orta koridor açık kalır */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[linear-gradient(180deg,#191712e8_0%,#19171270_18%,transparent_40%,transparent_58%,#19171285_78%,#191712f2_100%)]"
      />
      <section className="relative z-10 flex min-h-svh flex-col items-center justify-between px-5 pt-10 pb-8 text-center sm:px-8 sm:pt-12 sm:pb-12">
        <header className="album-cover-content flex flex-col items-center">
          <h1 className="text-[clamp(2.5rem,6.5vw,5.25rem)] leading-none text-stone-50 drop-shadow-[0_6px_28px_rgba(0,0,0,0.45)]">
            <Wordmark />
          </h1>
          <p className="mt-2.5 text-[11px] tracking-[0.22em] text-stone-200/80 uppercase sm:text-xs">
            Sözden sahneye, aile anıları
          </p>
        </header>

        <nav
          aria-label="Aile arşivi"
          className="album-cover-content flex flex-col items-center gap-3"
        >
          <div className="flex flex-wrap items-center justify-center gap-2 rounded-3xl border border-white/20 bg-[#191712]/55 p-2 shadow-[0_18px_50px_rgba(0,0,0,0.45)] backdrop-blur-xl sm:gap-2.5 sm:rounded-full sm:p-2.5">
            <button
              type="button"
              onClick={onCreate}
              className="inline-flex items-center gap-2 rounded-full bg-stone-50 px-5 py-2.5 text-sm font-medium text-stone-900 transition-colors hover:bg-white"
            >
              <IconPlus size={16} /> Yeni anı
            </button>
            {onInterview && (
              <button
                type="button"
                onClick={onInterview}
                className="inline-flex items-center gap-2 rounded-full bg-amber-100/95 px-5 py-2.5 text-sm font-medium text-stone-900 transition-colors hover:bg-amber-50"
              >
                <IconMicrophone size={16} /> Sesli anlat
              </button>
            )}
            <button
              type="button"
              onClick={onOpenArchive}
              className="inline-flex items-center gap-2.5 rounded-full border border-white/25 bg-white/10 px-5 py-2.5 text-sm font-medium text-stone-50 transition-colors hover:bg-white/20"
            >
              Anılarım <IconArrowUpRight size={17} />
            </button>
          </div>

          {onResume && (
            <button
              type="button"
              onClick={onResume}
              className="px-3 py-1 text-xs text-stone-200/85 underline underline-offset-4 transition-colors hover:text-white"
            >
              Son anıya dön
            </button>
          )}
        </nav>
      </section>
    </ImageStreamHero>
  )
}
