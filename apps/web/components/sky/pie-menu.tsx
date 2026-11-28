"use client"

import { IconCloud, IconShieldLock, IconSparkles } from "@tabler/icons-react"

import { cn } from "@workspace/ui/lib/utils"

export type PieAction = "new" | "memories" | "transparency"

const ITEMS: {
  id: PieAction
  label: string
  angle: number
  primary?: boolean
  delay: string
  Icon: typeof IconSparkles
}[] = [
  {
    id: "new",
    label: "Yeni anı yarat",
    angle: 90,
    primary: true,
    delay: "0s",
    Icon: IconSparkles,
  },
  {
    id: "memories",
    label: "Anılarım",
    angle: 210,
    delay: "-2.3s",
    Icon: IconCloud,
  },
  {
    id: "transparency",
    label: "Dışarı giden veri",
    angle: 330,
    delay: "-4.6s",
    Icon: IconShieldLock,
  },
]

export function PieMenu({
  radius,
  onSelect,
}: {
  radius: number
  onSelect: (action: PieAction) => void
}) {
  return (
    <div
      className="pointer-events-none absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2"
      role="navigation"
      aria-label="Ana eylemler"
    >
      {ITEMS.map(({ id, label, angle, primary, delay, Icon }) => {
        const size = primary ? 92 : 74
        return (
          <div
            key={id}
            className="absolute top-0 left-0"
            style={{
              transform: `rotate(${angle}deg) translate(${radius}px) rotate(-${angle}deg)`,
            }}
          >
            <div
              className="sky-float pointer-events-auto -translate-x-1/2 -translate-y-1/2"
              style={{ "--float-delay": delay } as React.CSSProperties}
            >
              <button
                type="button"
                onClick={() => onSelect(id)}
                className="group flex flex-col items-center gap-2 focus-visible:outline-none"
              >
                <span
                  style={{
                    width: size,
                    height: size,
                    background: primary
                      ? "radial-gradient(circle at 35% 30%, rgba(255,255,255,0.98) 0%, oklch(0.92 0.08 85 / 0.85) 55%, oklch(0.86 0.09 85 / 0.45) 100%)"
                      : "radial-gradient(circle at 35% 30%, rgba(255,255,255,0.96) 0%, oklch(0.95 0.03 290 / 0.82) 60%, oklch(0.92 0.03 290 / 0.35) 100%)",
                  }}
                  className={cn(
                    "grid place-items-center rounded-full shadow-[0_12px_32px_rgba(140,120,180,0.2)] ring-1 ring-white/80 backdrop-blur-md transition-all duration-300",
                    "group-hover:scale-108 group-hover:shadow-[0_16px_40px_oklch(0.84_0.1_85/0.35)]",
                    "group-focus-visible:ring-2 group-focus-visible:ring-ring"
                  )}
                >
                  <Icon
                    className={cn(
                      "transition-transform duration-300 group-hover:scale-110",
                      primary
                        ? "size-7 text-primary-foreground"
                        : "size-6 text-foreground/80"
                    )}
                    stroke={1.6}
                  />
                </span>
                <span className="rounded-full bg-white/75 px-2.5 py-0.5 text-[11px] font-medium tracking-wide whitespace-nowrap text-foreground/85 shadow-2xs backdrop-blur-xs">
                  {label}
                </span>
              </button>
            </div>
          </div>
        )
      })}
    </div>
  )
}
