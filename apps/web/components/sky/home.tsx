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
      speed={22}
      className="min-h-svh w-full bg-[#191712] text-stone-50"
    >
      {/* Yazının okunması için alttan ve soldan koyulaşan örtü */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[linear-gradient(0deg,#191712f0_8%,transparent_62%),linear-gradient(90deg,#17151199,transparent_65%)]"
      />
      <section className="relative z-10 flex min-h-svh items-end px-7 py-14 sm:px-[9vw] sm:pb-[13vh]">
        <div className="album-cover-content relative">
          <h1 className="text-[clamp(3.6rem,10vw,9.5rem)] leading-none">
            <Wordmark />
          </h1>
          <nav
            aria-label="Aile arşivi"
            className="mt-8 flex flex-wrap items-center gap-3"
          >
            <button
              onClick={onOpenArchive}
              className="inline-flex items-center gap-3 rounded-full bg-stone-50 px-5 py-3 text-sm font-medium text-stone-900 hover:bg-white"
            >
              Anılarım <IconArrowUpRight size={17} />
            </button>
            <button
              onClick={onCreate}
              className="inline-flex items-center gap-2 rounded-full border border-white/50 bg-black/20 px-5 py-3 text-sm hover:bg-black/35"
            >
              <IconPlus size={16} /> Yeni anı
            </button>
            {onInterview && (
              <button
                onClick={onInterview}
                className="inline-flex items-center gap-2 rounded-full border border-white/50 bg-black/20 px-5 py-3 text-sm hover:bg-black/35"
              >
                <IconMicrophone size={16} /> Sesli anlat
              </button>
            )}
            {onResume && (
              <button
                onClick={onResume}
                className="px-2 py-3 text-sm underline underline-offset-4"
              >
                Anıya dön
              </button>
            )}
          </nav>
        </div>
      </section>
    </ImageStreamHero>
  )
}
