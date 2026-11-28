"use client"

import { Button } from "@workspace/ui/components/button"
import { Input } from "@workspace/ui/components/input"
import { Textarea } from "@workspace/ui/components/textarea"

import type { PersonIn } from "@/lib/api/client"

export const EMPTY_PERSON: PersonIn = {
  display_name: "",
  birth_year: null,
  hometown: "",
  relatives: [],
  sensitive_terms: [],
  consent: { audio: false, likeness: false, research: true },
}

export function PersonForm({
  form,
  relText,
  onChangeForm,
  onChangeRelText,
  onSave,
  savingLabel = "Kaydet",
}: {
  form: PersonIn
  relText: string
  onChangeForm: (next: PersonIn) => void
  onChangeRelText: (next: string) => void
  onSave: () => void
  savingLabel?: string
}) {
  return (
    <div className="flex flex-col gap-2.5 rounded-2xl bg-white/55 p-3.5 text-sm">
      <Input
        placeholder="Adı soyadı (yalnız bu cihazda kalır)"
        value={form.display_name}
        onChange={(e) =>
          onChangeForm({ ...form, display_name: e.target.value })
        }
      />
      <div className="grid grid-cols-2 gap-2">
        <Input
          placeholder="Doğum yılı"
          value={form.birth_year ?? ""}
          onChange={(e) =>
            onChangeForm({
              ...form,
              birth_year: Number(e.target.value) || null,
            })
          }
        />
        <Input
          placeholder="Memleket (şehir)"
          value={form.hometown ?? ""}
          onChange={(e) => onChangeForm({ ...form, hometown: e.target.value })}
        />
      </div>

      <details className="rounded-xl bg-secondary/40 px-3 py-2 text-xs">
        <summary className="cursor-pointer font-medium text-foreground/80">
          Yakınlar ve gizlilik izinleri
        </summary>
        <div className="mt-2.5 flex flex-col gap-2">
          <Textarea
            rows={2}
            placeholder={"Yakınlar: isim=rol\nMehmet=babası"}
            value={relText}
            onChange={(e) => onChangeRelText(e.target.value)}
          />
          <Input
            placeholder="Gizlenecek kelimeler (virgülle)"
            value={(form.sensitive_terms ?? []).join(", ")}
            onChange={(e) =>
              onChangeForm({
                ...form,
                sensitive_terms: e.target.value
                  .split(",")
                  .map((s) => s.trim())
                  .filter(Boolean),
              })
            }
          />
          {(["audio", "likeness", "research"] as const).map((k) => (
            <label
              key={k}
              className="flex items-start gap-2 text-foreground/80"
            >
              <input
                type="checkbox"
                className="mt-0.5"
                checked={!!form.consent?.[k]}
                onChange={(e) =>
                  onChangeForm({
                    ...form,
                    consent: {
                      ...EMPTY_PERSON.consent!,
                      ...form.consent,
                      [k]: e.target.checked,
                    },
                  })
                }
              />
              <span>
                {k === "audio"
                  ? "Ses yazıya dökülmek üzere fal’a gönderilebilir"
                  : k === "likeness"
                    ? "Referans fotoğrafta yüzler korunsun (üretilen görseller her zaman yumuşatılır)"
                    : "Dönem bilgisi için web araştırması yapılabilir"}
              </span>
            </label>
          ))}
        </div>
      </details>

      <Button size="sm" disabled={!form.display_name.trim()} onClick={onSave}>
        {savingLabel}
      </Button>
    </div>
  )
}
