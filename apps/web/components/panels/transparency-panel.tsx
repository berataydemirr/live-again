"use client"

import { MistPanel } from "@/components/sky/mist-panel"
import type { Config, Memory } from "@/lib/api/client"

export function TransparencyPanel({
  memory,
  config,
  onClose,
}: {
  memory?: Memory
  config?: Config
  onClose: () => void
}) {
  return (
    <MistPanel
      title="Dışarı giden veri"
      subtitle={
        memory
          ? `Toplam $${memory.cost_usd.toFixed(3)} · ${memory.egress.length} gönderim`
          : "Kişisel veriler yerelde maskelenir; dışarıya yalnız güvenli özet gider."
      }
      onClose={onClose}
    >
      <div className="flex flex-col gap-5 text-xs">
        {memory ? (
          memory.egress.length === 0 ? (
            <p className="rounded-2xl bg-white/55 p-4 text-muted-foreground">
              Bu anı için henüz dışarı giden bir istek yok.
            </p>
          ) : (
            <div className="flex flex-col gap-2">
              {[...memory.egress].reverse().map((e, i) => (
                <details
                  key={i}
                  className="rounded-2xl border border-border/50 bg-white/60 p-3"
                >
                  <summary className="cursor-pointer font-medium text-foreground">
                    {e.purpose}{" "}
                    <span className="font-normal text-muted-foreground">
                      · {e.endpoint}
                    </span>
                  </summary>
                  <pre className="mt-2 text-[11px] break-words whitespace-pre-wrap text-foreground/80">
                    {e.preview}
                  </pre>
                  {e.files.length > 0 && (
                    <div className="mt-1 text-muted-foreground">
                      Dosya: {e.files.join(", ")}
                    </div>
                  )}
                </details>
              ))}
            </div>
          )
        ) : (
          <p className="rounded-2xl bg-white/55 p-4 text-muted-foreground">
            Bir anı seçildiğinde fal ve web araştırmasına giden tüm maskelenmiş
            çağrılar burada anlık listelenir.
          </p>
        )}

        {config && config.models.length > 0 && (
          <div className="flex flex-col gap-2">
            <h3 className="text-[11px] font-medium tracking-wide text-muted-foreground uppercase">
              Kullanılan modeller
            </h3>
            <div className="flex flex-col gap-1.5">
              {config.models.map((m) => (
                <div
                  key={`${m.role}-${m.endpoint}`}
                  className="flex items-center justify-between gap-2 rounded-xl bg-white/50 px-3 py-2"
                >
                  <div className="min-w-0">
                    <div className="font-medium text-foreground">{m.role}</div>
                    <div className="truncate text-[11px] text-muted-foreground">
                      {m.endpoint}
                    </div>
                  </div>
                  <span className="shrink-0 text-[11px] text-muted-foreground">
                    {m.price}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </MistPanel>
  )
}
