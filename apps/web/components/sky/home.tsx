"use client"

import { IconArrowUpRight, IconPlus } from "@tabler/icons-react"
import { Wordmark } from "@/components/wordmark"

export function Home({
  onOpenArchive,
  onCreate,
  onResume,
}: {
  onOpenArchive: () => void
  onCreate: () => void
  onResume?: () => void
}) {
  return (
    <section className="album-cover flex min-h-svh items-end px-7 py-14 text-stone-50 sm:px-[9vw] sm:pb-[13vh]">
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
  )
}
