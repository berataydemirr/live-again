"use client"

import { IconCloud, IconMovie, IconPhoto, IconPlus } from "@tabler/icons-react"

import { MistPanel } from "@/components/sky/mist-panel"
import type { Memory, Person } from "@/lib/api/client"
import { Button } from "@workspace/ui/components/button"

export function MemoriesPanel({
  persons,
  person,
  memories,
  activeMemoryId,
  gathered,
  onSelectPerson,
  onOpenMemory,
  onNewMemory,
  onClose,
}: {
  persons: Person[]
  person?: Person
  memories: Memory[]
  activeMemoryId?: string
  gathered: Set<string>
  onSelectPerson: (p: Person) => void
  onOpenMemory: (m: Memory) => void
  onNewMemory: () => void
  onClose: () => void
}) {
  return (
    <MistPanel
      title="Anılarım"
      subtitle={
        person
          ? `${person.display_name} · ${memories.length} anı`
          : "Bir aile büyüğü seçin"
      }
      onClose={onClose}
    >
      <div className="flex flex-col gap-4">
        {persons.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {persons.map((p) => (
              <Button
                key={p.id}
                size="sm"
                variant={p.id === person?.id ? "default" : "outline"}
                className="rounded-full"
                onClick={() => onSelectPerson(p)}
              >
                {p.display_name}
              </Button>
            ))}
          </div>
        )}

        {!person ? (
          <div className="flex flex-col items-center gap-3 rounded-2xl bg-white/50 p-6 text-center">
            <p className="text-sm text-muted-foreground">
              {persons.length > 0
                ? "Anılarını görmek için yukarıdan bir kişi seçin."
                : "Henüz kayıtlı kişi yok."}
            </p>
            <Button size="sm" className="rounded-full" onClick={onNewMemory}>
              <IconPlus className="mr-1 size-4" />
              Yeni anı yarat
            </Button>
          </div>
        ) : memories.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-2xl bg-white/50 p-6 text-center">
            <p className="text-sm text-muted-foreground">
              {person.display_name} için henüz anı yok.
            </p>
            <Button size="sm" className="rounded-full" onClick={onNewMemory}>
              <IconPlus className="mr-1 size-4" />
              Yeni anı yarat
            </Button>
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            {memories.map((m) => {
              const isActive = m.id === activeMemoryId
              const isGathered = gathered.has(m.id)
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => onOpenMemory(m)}
                  className={`flex items-center justify-between gap-3 rounded-2xl border p-3.5 text-left transition-colors ${
                    isActive
                      ? "border-primary/60 bg-primary/10"
                      : "border-border/60 bg-white/55 hover:bg-white/85"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="truncate font-heading text-lg text-foreground">
                      {m.card?.title || m.title}
                    </div>
                    <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                      {m.card?.era_label && <span>{m.card.era_label}</span>}
                      <span className="inline-flex items-center gap-1">
                        <IconPhoto className="size-3.5" />
                        {m.images.length}
                      </span>
                      {m.film?.url && (
                        <span className="inline-flex items-center gap-1">
                          <IconMovie className="size-3.5" />
                          Film hazır
                        </span>
                      )}
                      {isGathered && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-secondary px-2 py-0.5 text-[10px]">
                          <IconCloud className="size-3" />
                          Ufukta
                        </span>
                      )}
                    </div>
                  </div>
                  <span className="shrink-0 text-xs font-medium text-foreground/70">
                    Aç →
                  </span>
                </button>
              )
            })}
          </div>
        )}
      </div>
    </MistPanel>
  )
}
