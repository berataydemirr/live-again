"use client"

import { useEffect, useId, useLayoutEffect, useRef, useState } from "react"
import { IconChevronDown } from "@tabler/icons-react"

import { api, type Memory, type Person } from "@/lib/api/client"
import { Button } from "@workspace/ui/components/button"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@workspace/ui/components/popover"

type WheelProps = {
  memories: Memory[]
  activeId: string
  onPick: (memory: Memory) => void
}

function pickerTitle(memory: Memory) {
  const title = memory.card?.title || memory.title
  return title === "Yeni anı" ? "Yeni" : title
}

function Wheel({ memories, activeId, onPick }: WheelProps) {
  const initial = Math.max(
    0,
    memories.findIndex((memory) => memory.id === activeId)
  )
  const [index, setIndex] = useState(initial)
  const list = useRef<HTMLDivElement>(null)
  const id = useId()
  const selected = memories[index]

  useLayoutEffect(() => {
    const el = list.current
    if (el) el.scrollTop = initial * (el.clientHeight / 3)
  }, [initial])

  function moveTo(next: number) {
    const el = list.current
    if (!el) return
    const target = Math.max(0, Math.min(memories.length - 1, next))
    el.scrollTop = target * (el.clientHeight / 3)
    setIndex(target)
  }

  return (
    <>
      <div className="relative">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-1 top-1/3 h-1/3 rounded-xl border-y border-stone-300/75 bg-stone-200/55"
        />
        <div
          ref={list}
          role="listbox"
          aria-label="Anı seç"
          aria-activedescendant={selected ? id + selected.id : undefined}
          tabIndex={0}
          className="relative h-36 snap-y snap-mandatory [scrollbar-width:none] overflow-y-auto overscroll-contain rounded-xl py-12 text-center outline-none focus-visible:ring-2 focus-visible:ring-stone-400 focus-visible:ring-inset"
          onScroll={(event) => {
            const el = event.currentTarget
            setIndex(
              Math.min(
                memories.length - 1,
                Math.max(0, Math.round(el.scrollTop / (el.clientHeight / 3)))
              )
            )
          }}
          onKeyDown={(event) => {
            switch (event.key) {
              case "ArrowUp":
                moveTo(index - 1)
                break
              case "ArrowDown":
                moveTo(index + 1)
                break
              case "Home":
                moveTo(0)
                break
              case "End":
                moveTo(memories.length - 1)
                break
              case "Enter":
              case " ":
                if (selected) onPick(selected)
                break
              default:
                return
            }
            event.preventDefault()
          }}
        >
          {memories.map((memory, i) => (
            <div
              key={memory.id}
              id={id + memory.id}
              role="option"
              aria-selected={i === index}
              className={`flex h-12 cursor-pointer snap-center items-center justify-center px-4 font-heading transition-[opacity,scale] motion-reduce:transition-none ${i === index ? "text-2xl text-stone-950" : "scale-95 text-xl text-stone-500"}`}
              onClick={() => onPick(memory)}
            >
              <span className="truncate">{pickerTitle(memory)}</span>
            </div>
          ))}
        </div>
      </div>
      <Button
        type="button"
        className="mx-auto rounded-full px-5"
        size="sm"
        disabled={!selected}
        onClick={() => selected && onPick(selected)}
      >
        Anıyı aç
      </Button>
    </>
  )
}

type PickerProps = {
  current: Memory
  memories: Memory[]
  persons: Person[]
  onPick: (memory: Memory, owner: Person | undefined, list: Memory[]) => void
  onNew: (owner: Person) => void
}

function Picker({ current, memories, persons, onPick, onNew }: PickerProps) {
  const [ownerId, setOwnerId] = useState(current.person_id)
  const [result, setResult] = useState<{
    id: string
    list?: Memory[]
    error?: string
  }>()
  const owner = persons.find((p) => p.id === ownerId)
  const own = ownerId === current.person_id
  const list = own ? memories : result?.id === ownerId ? result.list : undefined

  useEffect(() => {
    if (own) return
    const controller = new AbortController()
    api<Memory[]>(`/api/memories?person_id=${encodeURIComponent(ownerId)}`, {
      signal: controller.signal,
    })
      .then((list) => {
        if (!controller.signal.aborted) setResult({ id: ownerId, list })
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setResult({ id: ownerId, error: "Anılar yüklenemedi." })
      })
    return () => controller.abort()
  }, [ownerId, own])

  return (
    <>
      {persons.length > 1 && (
        <select
          aria-label="Anı sahibi"
          className="mx-auto max-w-full rounded-lg px-2 py-1 text-sm"
          value={ownerId}
          onChange={(e) => setOwnerId(e.target.value)}
        >
          {persons.map((p) => (
            <option key={p.id} value={p.id}>
              {p.display_name}
            </option>
          ))}
        </select>
      )}
      {list?.length ? (
        <Wheel
          key={ownerId}
          memories={list}
          activeId={current.id}
          onPick={(memory) => onPick(memory, owner, list)}
        />
      ) : list ? (
        <div className="space-y-2 py-3 text-center">
          <p>Henüz anı yok.</p>
          {owner && (
            <Button size="sm" onClick={() => onNew(owner)}>
              Yeni
            </Button>
          )}
        </div>
      ) : (
        <p role="status" className="py-3 text-center">
          {(result?.id === ownerId && result.error) || "Anılar yükleniyor…"}
        </p>
      )}
    </>
  )
}

export function MemoryWheel({
  open,
  onOpenChange,
  ...props
}: PickerProps & {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  return (
    <Popover modal open={open} onOpenChange={onOpenChange}>
      <PopoverTrigger asChild>
        <button
          type="button"
          className="pointer-events-auto inline-flex max-w-full items-center gap-1 rounded-full bg-white/95 px-3 py-2 font-heading text-base shadow-sm sm:text-xl"
        >
          <span className="truncate">{pickerTitle(props.current)}</span>
          <IconChevronDown
            size={15}
            className={`shrink-0 transition-transform motion-reduce:transition-none ${open ? "rotate-180" : ""}`}
          />
        </button>
      </PopoverTrigger>
      <PopoverContent
        align="center"
        side="bottom"
        sideOffset={6}
        avoidCollisions={false}
        aria-label="Anılar arasında geçiş"
        className="max-h-[var(--radix-popover-content-available-height)] w-[min(20rem,calc(100vw-1.5rem))] gap-2 overflow-y-auto rounded-3xl bg-[#fbfaf7] p-3 shadow-xl motion-reduce:animate-none"
      >
        <Picker {...props} />
      </PopoverContent>
    </Popover>
  )
}
