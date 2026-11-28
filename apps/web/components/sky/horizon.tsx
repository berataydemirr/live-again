"use client"

import type { Memory } from "@/lib/api/client"

export function Horizon({
  memories,
  itemRefs,
  onRelease,
}: {
  memories: Memory[]
  itemRefs: React.MutableRefObject<Record<string, HTMLButtonElement | null>>
  onRelease: (memoryId: string) => void
}) {
  if (memories.length === 0) return null

  return (
    <aside
      aria-label="Toplanmış anılar"
      className="pointer-events-none fixed inset-x-0 bottom-3 z-20 flex flex-col items-center gap-1.5 px-4"
    >
      <span className="rounded-full bg-white/65 px-2.5 py-0.5 text-[10px] tracking-wide text-muted-foreground backdrop-blur-xs">
        Toplanmış anılar · açmak için tıkla
      </span>
      <div className="pointer-events-auto flex max-w-full items-center gap-3 overflow-x-auto px-2 py-1">
        {memories.map((m) => (
          <button
            key={m.id}
            ref={(el) => {
              itemRefs.current[m.id] = el
            }}
            type="button"
            onClick={() => onRelease(m.id)}
            className="group relative flex w-28 shrink-0 flex-col items-center focus-visible:outline-none"
          >
            <div className="relative aspect-[578/432] w-full transition-transform duration-300 group-hover:-translate-y-1">
              <img
                src="/clouds/white-cloud.png"
                alt=""
                aria-hidden="true"
                className="h-full w-full object-contain drop-shadow-[0_8px_16px_rgba(140,120,180,0.2)]"
              />
              <span className="absolute inset-x-3 top-1/2 -translate-y-1/2 truncate text-center font-heading text-xs text-foreground">
                {m.card?.title || m.title}
              </span>
            </div>
          </button>
        ))}
      </div>
    </aside>
  )
}
