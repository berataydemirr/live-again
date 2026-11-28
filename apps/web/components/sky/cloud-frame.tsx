"use client"

import { cn } from "@workspace/ui/lib/utils"

export type CloudFrameVariant = "image" | "card" | "film" | "video" | "ghost"

export function CloudFrame({
  variant,
  src,
  selected,
  focused,
  pendingChoice,
  label,
  sublabel,
  seed = 0,
  width,
  onClick,
  onDoubleClick,
  ariaLabel,
  className,
}: {
  variant: CloudFrameVariant
  src?: string
  selected?: boolean
  focused?: boolean
  pendingChoice?: boolean
  label: string
  sublabel?: string
  seed?: number
  width?: number | string
  onClick?: () => void
  onDoubleClick?: () => void
  ariaLabel?: string
  className?: string
}) {
  const tilt = ((seed % 5) - 2) * 0.6
  const flipCloud = seed % 2 === 1
  const floatDelay = `-${((seed % 60) / 10).toFixed(1)}s`

  return (
    <button
      type="button"
      onClick={onClick}
      onDoubleClick={onDoubleClick}
      aria-label={ariaLabel ?? label}
      style={
        {
          width: width ?? "var(--cf-w, 320px)",
          transform: `rotate(${tilt}deg)`,
        } as React.CSSProperties
      }
      className={cn(
        "group relative flex aspect-[578/432] flex-col items-center justify-center text-left transition-transform duration-300 focus-visible:outline-none",
        "hover:scale-[1.03]",
        focused && "scale-[1.04]",
        className
      )}
    >
      <div
        className="sky-float cloud-frame-shadow relative h-full w-full"
        style={{ "--float-delay": floatDelay } as React.CSSProperties}
      >
        {/* 1. Aura */}
        <img
          src="/clouds/white-cloud.png"
          alt=""
          aria-hidden="true"
          className={cn(
            "pointer-events-none absolute inset-0 h-full w-full object-contain blur-lg transition-opacity duration-300",
            selected || focused
              ? "sky-pulse-glow opacity-95"
              : "scale-[1.06] opacity-65 group-hover:opacity-85",
            flipCloud && "-scale-x-100"
          )}
          style={
            selected
              ? {
                  filter:
                    "blur(18px) drop-shadow(0 0 28px oklch(0.84 0.14 85 / 0.85))",
                }
              : focused
                ? {
                    filter:
                      "blur(16px) drop-shadow(0 0 20px oklch(0.84 0.1 85 / 0.55))",
                  }
                : undefined
          }
        />

        {/* 2. Taban bulut */}
        <img
          src="/clouds/white-cloud.png"
          alt=""
          aria-hidden="true"
          className={cn(
            "pointer-events-none relative h-full w-full object-contain transition-opacity",
            variant === "ghost" ? "opacity-70" : "opacity-100",
            flipCloud && "-scale-x-100"
          )}
        />

        {/* 3. İç pencere */}
        <div
          className={cn(
            "cloud-window-mask absolute top-[22%] left-[15%] flex h-[54%] w-[70%] items-center justify-center overflow-hidden rounded-[999px]",
            variant === "ghost" && "bg-white/50"
          )}
        >
          {variant === "image" && src && (
            <img
              src={src}
              alt="Sentetik anı görseli"
              className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
            />
          )}

          {variant === "film" && src && (
            <video
              src={src}
              controls={focused}
              playsInline
              muted={!focused}
              preload="metadata"
              className="h-full w-full object-cover"
            />
          )}

          {variant === "video" && src && (
            <video
              src={src}
              autoPlay
              loop
              muted
              playsInline
              className="h-full w-full object-cover"
            />
          )}

          {variant === "card" && (
            <div className="flex h-full w-full flex-col items-center justify-center px-5 text-center">
              <span className="line-clamp-2 font-heading text-lg leading-tight text-foreground md:text-xl">
                {label}
              </span>
              {sublabel && (
                <span className="mt-1 line-clamp-1 text-[11px] text-muted-foreground">
                  {sublabel}
                </span>
              )}
            </div>
          )}

          {variant === "ghost" && (
            <div className="flex h-full w-full flex-col items-center justify-center rounded-full border border-dashed border-foreground/20 px-4 text-center">
              <span className="text-xs font-medium text-foreground/75">
                {label}
              </span>
              {sublabel && (
                <span className="mt-0.5 text-[10px] text-muted-foreground">
                  {sublabel}
                </span>
              )}
            </div>
          )}
        </div>

        {/* 4. Bulut kenar perdesi */}
        {variant !== "card" && variant !== "ghost" && (
          <img
            src="/clouds/white-cloud.png"
            alt=""
            aria-hidden="true"
            className={cn(
              "cloud-veil-mask pointer-events-none absolute inset-0 h-full w-full object-contain opacity-75 blur-[2px]",
              flipCloud && "-scale-x-100"
            )}
          />
        )}

        {/* Sentetik anı etiketi (Kural #7) */}
        {(variant === "image" || variant === "film" || variant === "video") && (
          <span className="pointer-events-none absolute bottom-[22%] left-1/2 -translate-x-1/2 rounded-full bg-black/55 px-2 py-0.5 text-[9px] font-medium tracking-wide text-white shadow-xs backdrop-blur-xs">
            Sentetik anı
          </span>
        )}
      </div>

      {/* Alt etiket */}
      {variant !== "card" && (
        <div className="pointer-events-none -mt-3 flex max-w-[90%] items-center gap-1.5 rounded-full bg-white/90 px-2.5 py-0.5 text-[11px] font-medium text-foreground shadow-xs backdrop-blur-xs">
          <span className="truncate">{label}</span>
          {selected && (
            <span className="shrink-0 rounded-full bg-primary px-1.5 py-0 text-[10px] font-medium text-primary-foreground">
              Seçili
            </span>
          )}
          {pendingChoice && !selected && (
            <span className="shrink-0 rounded-full bg-secondary px-1.5 py-0 text-[10px] font-medium">
              Alternatif
            </span>
          )}
        </div>
      )}
    </button>
  )
}
