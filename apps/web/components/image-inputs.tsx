"use client"

import { useEffect, useRef, useState } from "react"
import { Badge } from "@workspace/ui/components/badge"
import { Button } from "@workspace/ui/components/button"
import { Input } from "@workspace/ui/components/input"

export type ImageRole = "atmosphere" | "place" | "person" | "object"

export type StagedImageUpload = {
  file: File
  caption: string
}

const MAX_FILES = 6
const MAX_BYTES = 15 * 1024 * 1024
const IMAGE_EXT_RE = /\.(jpe?g|png|webp|gif|bmp|tiff?)$/i

export const IMAGE_ROLE_LABELS: Record<ImageRole, string> = {
  atmosphere: "Ortam / dönem",
  place: "Mekân",
  person: "Kişi / giysi",
  object: "Eşya",
}

type StagedFile = {
  id: string
  file: File
  previewUrl: string
  caption: string
}

function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function isSupportedImage(file: File): boolean {
  if (file.type.startsWith("image/")) return true
  return IMAGE_EXT_RE.test(file.name)
}

export function ImageInputs({
  likenessAllowed,
  busy,
  onSubmit,
}: {
  likenessAllowed: boolean
  busy: boolean
  onSubmit: (items: StagedImageUpload[], role: ImageRole) => Promise<void>
}) {
  const [staged, setStaged] = useState<StagedFile[]>([])
  const [role, setRole] = useState<ImageRole>("atmosphere")
  const [dragging, setDragging] = useState(false)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState("")
  const inputRef = useRef<HTMLInputElement | null>(null)
  const stagedRef = useRef<StagedFile[]>([])

  useEffect(() => {
    stagedRef.current = staged
  }, [staged])

  useEffect(() => {
    return () => {
      stagedRef.current.forEach((s) => URL.revokeObjectURL(s.previewUrl))
    }
  }, [])

  function stageFiles(incoming: FileList | File[]) {
    setError("")
    const list = Array.from(incoming)
    if (!list.length) return

    const next: StagedFile[] = []
    for (const file of list) {
      if (!isSupportedImage(file)) {
        setError(`Desteklenmeyen dosya türü: ${file.name}`)
        continue
      }
      if (file.size === 0) {
        setError(`Boş dosya yüklenemez: ${file.name}`)
        continue
      }
      if (file.size > MAX_BYTES) {
        setError(`15 MB sınırını aşıyor: ${file.name}`)
        continue
      }
      next.push({
        id: `${file.name}-${file.size}-${file.lastModified}-${Math.random().toString(36).slice(2, 7)}`,
        file,
        previewUrl: URL.createObjectURL(file),
        caption: "",
      })
    }

    if (!next.length) return

    setStaged((prev) => {
      const combined = [...prev, ...next]
      if (combined.length > MAX_FILES) {
        setError(`Tek seferde en fazla ${MAX_FILES} fotoğraf seçilebilir.`)
        const overflow = combined.slice(MAX_FILES)
        overflow.forEach((o) => URL.revokeObjectURL(o.previewUrl))
        return combined.slice(0, MAX_FILES)
      }
      return combined
    })
  }

  function updateCaption(id: string, caption: string) {
    setError("")
    setStaged((prev) =>
      prev.map((item) => (item.id === id ? { ...item, caption } : item))
    )
  }

  function removeStaged(id: string) {
    setStaged((prev) => {
      const target = prev.find((item) => item.id === id)
      if (target) URL.revokeObjectURL(target.previewUrl)
      return prev.filter((item) => item.id !== id)
    })
  }

  const missingCaptions = staged.some((s) => !s.caption.trim())

  async function submit() {
    if (!staged.length || busy || sending) return
    if (missingCaptions) {
      setError(
        'Her fotoğraf için kısa bir açıklama yazın (ör. "Arkadaşım Mehmet").'
      )
      return
    }
    setError("")
    setSending(true)
    try {
      await onSubmit(
        staged.map((s) => ({ file: s.file, caption: s.caption.trim() })),
        role
      )
      setStaged((prev) => {
        prev.forEach((s) => URL.revokeObjectURL(s.previewUrl))
        return []
      })
      if (inputRef.current) inputRef.current.value = ""
    } catch (e) {
      setError(e instanceof Error ? e.message : "Fotoğraflar yüklenemedi")
    } finally {
      setSending(false)
    }
  }

  const disabled = busy || sending

  return (
    <fieldset className="flex flex-col gap-3 rounded-md border p-3">
      <legend className="px-1 text-sm">Fotoğraf girdisi</legend>
      <div
        onDragOver={(e) => {
          e.preventDefault()
          if (!disabled) setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          if (!disabled && e.dataTransfer.files?.length) {
            stageFiles(e.dataTransfer.files)
          }
        }}
        className={`flex flex-wrap items-center justify-between gap-2 rounded-md border border-dashed p-3 text-xs transition-colors ${
          dragging ? "border-primary bg-primary/5" : "border-input bg-muted/20"
        }`}
      >
        <div className="flex flex-col gap-1">
          <span className="font-medium text-foreground">
            Fotoğrafları sürükleyip bırakın veya seçin (en fazla {MAX_FILES}{" "}
            adet)
          </span>
          <span className="text-muted-foreground">
            {likenessAllowed
              ? "EXIF silinir · benzerlik onayı açık"
              : "EXIF silinir · yüzler yerelde bulanıklaştırılır"}
          </span>
        </div>
        <label className="cursor-pointer rounded-md border border-input bg-background px-3 py-1.5 text-sm hover:bg-muted">
          Fotoğraf seç
          <input
            ref={inputRef}
            type="file"
            multiple
            disabled={disabled}
            className="hidden"
            accept="image/jpeg,image/png,image/webp,image/gif,image/bmp,image/tiff"
            onChange={(e) => {
              if (e.target.files?.length) stageFiles(e.target.files)
              e.target.value = ""
            }}
          />
        </label>
      </div>

      {staged.length > 0 && (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 md:grid-cols-3">
          {staged.map((s) => (
            <div
              key={s.id}
              className="relative flex flex-col gap-1.5 overflow-hidden rounded-md border bg-background p-2"
            >
              <img
                src={s.previewUrl}
                alt={s.file.name}
                className="aspect-video w-full rounded object-cover"
              />
              <button
                type="button"
                aria-label={`${s.file.name} kaldır`}
                disabled={disabled}
                onClick={() => removeStaged(s.id)}
                className="hover:text-destructive-foreground absolute top-3 right-3 flex h-5 w-5 items-center justify-center rounded-full bg-background/90 text-xs font-semibold shadow hover:bg-destructive"
              >
                ×
              </button>
              <div className="flex items-center justify-between gap-2 text-[11px]">
                <span className="truncate font-medium" title={s.file.name}>
                  {s.file.name}
                </span>
                <span className="shrink-0 text-[10px] text-muted-foreground">
                  {formatBytes(s.file.size)}
                </span>
              </div>
              <Input
                value={s.caption}
                disabled={disabled}
                aria-label={`${s.file.name} açıklaması`}
                onChange={(e) => updateCaption(s.id, e.target.value)}
                placeholder='Açıklama (zorunlu): ör. "Arkadaşım Mehmet"'
                className={
                  s.caption.trim()
                    ? "h-8 text-xs"
                    : "h-8 border-amber-500/60 text-xs"
                }
              />
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs text-muted-foreground">Fotoğraf rolü:</span>
          {(Object.entries(IMAGE_ROLE_LABELS) as [ImageRole, string][]).map(
            ([key, label]) => (
              <Button
                key={key}
                type="button"
                size="sm"
                variant={role === key ? "secondary" : "ghost"}
                disabled={disabled}
                onClick={() => setRole(key)}
              >
                {label}
              </Button>
            )
          )}
        </div>
        <Button
          type="button"
          disabled={disabled || staged.length === 0 || missingCaptions}
          onClick={submit}
        >
          {sending
            ? "Yükleniyor…"
            : `Fotoğrafları ekle${staged.length > 0 ? ` (${staged.length})` : ""}`}
        </Button>
      </div>

      {staged.length > 0 && missingCaptions && (
        <p className="text-xs text-amber-600 dark:text-amber-400">
          Her fotoğraf için kısa bir açıklama yazın (ör. &quot;Arkadaşım
          Mehmet&quot;).
        </p>
      )}

      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        <Badge variant="outline">
          {likenessAllowed ? "Yüzler açık (onaylı)" : "Yüzler bulanık"}
        </Badge>
        <span>Ham dosya asla buluta gönderilmez.</span>
      </div>

      {error && (
        <p role="alert" className="text-xs text-destructive">
          {error}
        </p>
      )}
    </fieldset>
  )
}
