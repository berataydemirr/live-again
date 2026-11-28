"use client"

import { IconLock } from "@tabler/icons-react"
import { type FormEvent, type ReactNode, useEffect, useState } from "react"

import { AUTH_EVENT, hasAccessKey, login } from "@/lib/api/client"
import { Button } from "@workspace/ui/components/button"
import { Input } from "@workspace/ui/components/input"

/**
 * Aile erişim anahtarı sorulmadan uygulama açılmaz. Anahtar bu tarayıcıda saklanır;
 * API 401 dönerse (anahtar değişti) form yeniden gösterilir.
 */
export function AccessGate({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState<boolean | null>(null)
  const [key, setKey] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    // Giriş linki: https://site/#k=<anahtar>. Adresteki # kısmı sunucuya gitmez;
    // anahtar okunup saklanır ve adres çubuğundan hemen silinir.
    const fromLink = new URLSearchParams(window.location.hash.slice(1)).get("k")
    if (fromLink) {
      history.replaceState(
        null,
        "",
        window.location.pathname + window.location.search
      )
      login(fromLink)
        .then(() => setReady(true))
        .catch((err) => {
          setReady(false)
          setError(err instanceof Error ? err.message : String(err))
        })
    } else {
      setReady(hasAccessKey())
    }
    const reset = () => {
      setReady(false)
      setError("Oturum geçersiz; anahtarı yeniden girin.")
    }
    window.addEventListener(AUTH_EVENT, reset)
    return () => window.removeEventListener(AUTH_EVENT, reset)
  }, [])

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!key.trim()) return
    setBusy(true)
    setError("")
    try {
      await login(key.trim())
      setKey("")
      setReady(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  if (ready === null) return null
  if (ready) return <>{children}</>

  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4">
      <form
        onSubmit={submit}
        className="w-full max-w-sm space-y-4 rounded-3xl bg-white/80 p-6 shadow-sm backdrop-blur-md"
      >
        <div className="flex items-center gap-2">
          <IconLock className="size-5 text-foreground/70" />
          <h1 className="font-heading text-2xl">Live Again</h1>
        </div>
        <p className="text-sm text-muted-foreground">
          Aile albümüne girmek için size verilen erişim anahtarını yazın.
        </p>
        <Input
          type="password"
          autoComplete="current-password"
          placeholder="Erişim anahtarı"
          value={key}
          onChange={(e) => setKey(e.target.value)}
          autoFocus
        />
        {error && <p className="text-sm text-destructive">{error}</p>}
        <Button
          type="submit"
          className="w-full rounded-full"
          disabled={busy || !key.trim()}
        >
          {busy ? "Kontrol ediliyor…" : "Gir"}
        </Button>
      </form>
    </main>
  )
}
