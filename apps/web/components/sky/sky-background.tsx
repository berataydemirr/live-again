"use client"

import type { Camera } from "@/lib/sky/types"

const DISTANT_CLOUDS = [
  {
    left: "4%",
    top: "10%",
    width: "28vw",
    opacity: 0.34,
    blur: 12,
    dur: "88s",
    delay: "-12s",
  },
  {
    left: "66%",
    top: "6%",
    width: "32vw",
    opacity: 0.28,
    blur: 16,
    dur: "110s",
    delay: "-34s",
  },
  {
    left: "22%",
    top: "56%",
    width: "26vw",
    opacity: 0.24,
    blur: 18,
    dur: "128s",
    delay: "-55s",
  },
  {
    left: "74%",
    top: "62%",
    width: "24vw",
    opacity: 0.3,
    blur: 14,
    dur: "96s",
    delay: "-20s",
  },
  {
    left: "-6%",
    top: "36%",
    width: "22vw",
    opacity: 0.22,
    blur: 20,
    dur: "136s",
    delay: "-72s",
  },
]

const MOTES = [
  { left: "16%", top: "24%", size: 5, delay: "0s", dur: "6.5s" },
  { left: "29%", top: "68%", size: 4, delay: "-1.8s", dur: "8.2s" },
  { left: "43%", top: "18%", size: 6, delay: "-3.1s", dur: "7.4s" },
  { left: "58%", top: "32%", size: 4, delay: "-2.4s", dur: "9.0s" },
  { left: "72%", top: "20%", size: 5, delay: "-4.2s", dur: "7.8s" },
  { left: "84%", top: "48%", size: 4, delay: "-1.1s", dur: "8.5s" },
  { left: "12%", top: "76%", size: 5, delay: "-5.0s", dur: "9.4s" },
  { left: "64%", top: "74%", size: 6, delay: "-2.9s", dur: "6.9s" },
  { left: "36%", top: "46%", size: 3, delay: "-3.7s", dur: "7.1s" },
]

export function SkyBackground({ camera }: { camera?: Camera }) {
  const px = camera ? camera.x * 0.12 : 0
  const py = camera ? camera.y * 0.12 : 0

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 overflow-hidden select-none"
    >
      {/* Hafif eğik ışık şeritleri */}
      <div
        className="absolute -top-32 left-1/4 h-[75vh] w-64 -rotate-18 rounded-full opacity-25 blur-3xl"
        style={{
          background:
            "linear-gradient(180deg, oklch(0.96 0.06 90 / 0.8), transparent 80%)",
        }}
      />
      <div
        className="absolute -top-24 right-1/5 h-[65vh] w-48 rotate-12 rounded-full opacity-20 blur-3xl"
        style={{
          background:
            "linear-gradient(180deg, oklch(0.95 0.04 295 / 0.7), transparent 80%)",
        }}
      />

      {/* Paralaks uzak bulutlar ve ışık zerreleri */}
      <div
        className="sky-parallax absolute inset-0 transition-transform duration-700 ease-out"
        style={{ transform: `translate3d(${px}px, ${py}px, 0)` }}
      >
        {DISTANT_CLOUDS.map((c, idx) => (
          <img
            key={idx}
            src="/clouds/white-cloud.png"
            alt=""
            className="sky-drift absolute h-auto max-w-none"
            style={
              {
                left: c.left,
                top: c.top,
                width: c.width,
                opacity: c.opacity,
                filter: `blur(${c.blur}px)`,
                "--drift-dur": c.dur,
                "--drift-delay": c.delay,
              } as React.CSSProperties
            }
          />
        ))}

        {MOTES.map((m, idx) => (
          <span
            key={idx}
            className="sky-float absolute rounded-full"
            style={
              {
                left: m.left,
                top: m.top,
                width: m.size,
                height: m.size,
                background:
                  "radial-gradient(circle, rgba(255,252,240,0.95) 0%, rgba(255,235,180,0.4) 60%, transparent 100%)",
                boxShadow: "0 0 12px 2px rgba(255, 240, 195, 0.5)",
                "--float-dur": m.dur,
                "--float-delay": m.delay,
              } as React.CSSProperties
            }
          />
        ))}
      </div>
    </div>
  )
}
