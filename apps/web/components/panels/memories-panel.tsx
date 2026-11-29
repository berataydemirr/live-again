"use client"

import {
  IconChevronRight,
  IconMovie,
  IconPhoto,
  IconPlus,
  IconX,
} from "@tabler/icons-react"

import type { Memory, Person } from "@/lib/api/client"
import { cn } from "@workspace/ui/lib/utils"

/**
 * Anı arşivi: önce kişi seçilir, sonra o kişinin anıları listelenir.
 * Sıcak kırık beyaz, hafif gölge: koyu kapakta parlamaz.
 */
export function MemoriesPanel({
  persons,
  person,
  memories,
  activeMemoryId,
  onSelectPerson,
  onOpenMemory,
  onNewMemory,
  onClose,
}: {
  persons: Person[]
  person?: Person
  memories: Memory[]
  activeMemoryId?: string
  onSelectPerson: (p: Person) => void
  onOpenMemory: (m: Memory) => void
  onNewMemory: () => void
  onClose: () => void
}) {
  return (
    <section
      role="dialog"
      aria-label="Anılarım"
      className={cn(
        "pointer-events-auto fixed z-30 flex flex-col overflow-hidden rounded-[28px]",
        "border border-black/5 bg-[#f6f2ea]/[0.94] text-stone-800 shadow-[0_18px_50px_rgba(0,0,0,0.28)] backdrop-blur-xl",
        "inset-x-3 bottom-3 max-h-[calc(100dvh-5.5rem)]",
        "md:inset-x-auto md:top-20 md:right-5 md:bottom-auto md:max-h-[min(78vh,760px)] md:w-[min(400px,44vw)]"
      )}
    >
      <header className="flex items-start justify-between gap-4 px-6 pt-6 pb-4">
        <h2 className="font-heading text-[1.6rem] leading-tight text-stone-900">
          Bugün kimin anılarına bakıyoruz?
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Kapat"
          className="grid size-8 shrink-0 place-items-center rounded-full text-stone-500 transition-colors hover:bg-black/5 hover:text-stone-900"
        >
          <IconX className="size-4" />
        </button>
      </header>

      <div className="mist-scroll flex-1 overflow-y-auto px-6 pb-6">
        {persons.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {persons.map((p) => {
              const selected = p.id === person?.id
              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => onSelectPerson(p)}
                  className={cn(
                    "rounded-full px-3.5 py-1.5 text-sm transition-colors",
                    selected
                      ? "bg-[#2b2d63] font-medium text-white"
                      : "bg-black/[0.05] text-stone-700 hover:bg-black/[0.09] hover:text-stone-900"
                  )}
                >
                  {p.display_name}
                </button>
              )
            })}
          </div>
        )}

        {person && memories.length > 0 && (
          <ul className="mt-5 flex flex-col divide-y divide-black/[0.07] border-t border-black/[0.07]">
            {memories.map((m) => {
              const active = m.id === activeMemoryId
              return (
                <li key={m.id}>
                  <button
                    type="button"
                    onClick={() => onOpenMemory(m)}
                    className={cn(
                      "group flex w-full items-center gap-3 py-3.5 text-left transition-colors",
                      active ? "text-[#2b2d63]" : "text-stone-800"
                    )}
                  >
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-heading text-lg">
                        {m.card?.title || m.title}
                      </div>
                      <div className="mt-0.5 flex items-center gap-2.5 text-xs text-stone-500">
                        {m.card?.era_label && <span>{m.card.era_label}</span>}
                        {m.images.length > 0 && (
                          <span className="inline-flex items-center gap-1">
                            <IconPhoto className="size-3.5" />
                            {m.images.length}
                          </span>
                        )}
                        {m.film?.url && (
                          <span className="inline-flex items-center gap-1">
                            <IconMovie className="size-3.5" />
                            Film
                          </span>
                        )}
                      </div>
                    </div>
                    <IconChevronRight className="size-4 shrink-0 text-stone-400 transition-transform group-hover:translate-x-0.5 group-hover:text-stone-800" />
                  </button>
                </li>
              )
            })}
          </ul>
        )}

        {(!person || memories.length === 0) && (
          <p className="mt-6 text-sm text-stone-500">
            {!persons.length
              ? "Henüz kimse yok. İlk anıyla başlayın."
              : !person
                ? "Bir isim seçin, anıları burada açılsın."
                : "Bu kişi için henüz anı yok."}
          </p>
        )}

        <button
          type="button"
          onClick={onNewMemory}
          className="mt-5 inline-flex items-center gap-2 rounded-full border border-black/10 px-4 py-2 text-sm text-stone-800 transition-colors hover:bg-black/[0.05]"
        >
          <IconPlus className="size-4" />
          Yeni anı
        </button>
      </div>
    </section>
  )
}
