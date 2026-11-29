"use client"

import type * as React from "react"
import { useEffect, useMemo, useRef, useState } from "react"

import {
  type DissolveVariant,
  buildPixelEdgeMaskDataUrl,
  getInnerRectRatio,
} from "@/lib/sky/pixel-ascii-frame"
import { cn } from "@workspace/ui/lib/utils"

export interface PixelAsciiMediaProps {
  src: string
  alt?: string
  kind?: "image" | "video"
  variant?: DissolveVariant
  seed?: number
  controls?: boolean
  autoPlay?: boolean
  loop?: boolean
  muted?: boolean
  playsInline?: boolean
  className?: string
  mediaClassName?: string
  innerOverlay?: React.ReactNode
  children?: React.ReactNode
}

function fnv1a(input: string): number {
  let hash = 2166136261
  for (let i = 0; i < input.length; i++) {
    hash ^= input.charCodeAt(i)
    hash = Math.imul(hash, 16777619)
  }
  return hash >>> 0
}

export function PixelAsciiMedia({
  src,
  alt = "Sentetik anı",
  kind = "image",
  variant = "sky",
  seed = 0,
  controls,
  autoPlay = false,
  loop = false,
  muted = false,
  playsInline = true,
  className,
  mediaClassName,
  innerOverlay,
  children,
}: PixelAsciiMediaProps): React.JSX.Element {
  const containerRef = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState<{ w: number; h: number }>({ w: 0, h: 0 })

  useEffect(() => {
    const container = containerRef.current
    if (!container) return

    const updateSize = (width: number, height: number) => {
      const w = Math.round(width)
      const h = Math.round(height)
      setSize((prev) => (prev.w === w && prev.h === h ? prev : { w, h }))
    }

    updateSize(container.clientWidth, container.clientHeight)

    if (typeof ResizeObserver === "undefined") return
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0]
      if (!entry) return
      updateSize(entry.contentRect.width, entry.contentRect.height)
    })
    observer.observe(container)

    return () => {
      observer.disconnect()
    }
  }, [])

  const effectiveSeed = (Math.imul(Math.trunc(seed), 2654435761) ^ fnv1a(src)) >>> 0
  const maskUrl = useMemo(
    () =>
      size.w > 0 && size.h > 0
        ? buildPixelEdgeMaskDataUrl(size.w, size.h, effectiveSeed, variant)
        : "",
    [size.w, size.h, effectiveSeed, variant]
  )

  const maskStyle: React.CSSProperties | undefined = maskUrl
    ? {
        WebkitMaskImage: `url("${maskUrl}")`,
        maskImage: `url("${maskUrl}")`,
        WebkitMaskSize: "100% 100%",
        maskSize: "100% 100%",
        WebkitMaskRepeat: "no-repeat",
        maskRepeat: "no-repeat",
      }
    : undefined

  const { insetX, insetY } = getInnerRectRatio(variant)
  const insetStyle: React.CSSProperties = {
    left: `${insetX * 100}%`,
    right: `${insetX * 100}%`,
    top: `${insetY * 100}%`,
    bottom: `${insetY * 100}%`,
  }

  return (
    <div
      ref={containerRef}
      className={cn("relative h-full w-full overflow-visible", className)}
    >
      <div className="absolute inset-0 overflow-hidden" style={maskStyle}>
        {kind === "video" ? (
          <video
            src={src}
            controls={controls}
            autoPlay={autoPlay}
            loop={loop}
            muted={muted}
            playsInline={playsInline}
            className={cn("h-full w-full object-cover", mediaClassName)}
          />
        ) : (
          <img
            src={src}
            alt={alt}
            draggable={false}
            className={cn(
              "h-full w-full select-none object-cover",
              mediaClassName
            )}
          />
        )}
      </div>

      {innerOverlay != null && (
        <div
          className="pointer-events-none absolute z-[1]"
          style={insetStyle}
        >
          {innerOverlay}
        </div>
      )}

      {children}
    </div>
  )
}
