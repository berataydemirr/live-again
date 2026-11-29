"use client"

import { useState } from "react"
import { IconEye, IconEyeOff, IconLock, IconSparkles } from "@tabler/icons-react"

import {
  loginWithPassword,
  registerAccount,
  type AuthStatus,
  type UserRead,
} from "@/lib/api/client"
import { Button } from "@workspace/ui/components/button"
import { Input } from "@workspace/ui/components/input"

type TabMode = "login" | "register"

export function AuthScreen({
  status,
  notice,
  onAuthenticated,
}: {
  status: AuthStatus | null
  notice?: string
  onAuthenticated: (user: UserRead) => void
}) {
  const mode = status?.mode ?? "multi"
  const [tabOverride, setTabOverride] = useState<TabMode | null>(null)
  const tab: TabMode = mode === "setup" ? "register" : (tabOverride ?? "login")
  const [differentAccount, setDifferentAccount] = useState(false)

  const [displayName, setDisplayName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState("")

  const isSingleUnlock =
    mode === "single" &&
    tab === "login" &&
    !differentAccount &&
    Boolean(status?.single_user_email)

  const singleName =
    status?.single_user_display_name ||
    status?.single_user_email?.split("@")[0] ||
    ""

  const initial = (singleName.trim()[0] ?? "L").toUpperCase()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (submitting) return
    setError("")
    const targetEmail = (
      isSingleUnlock ? status?.single_user_email ?? email : email
    ).trim()
    if (!targetEmail) {
      setError("Lütfen e-posta adresinizi girin.")
      return
    }
    if (!password) {
      setError("Lütfen parolanızı girin.")
      return
    }
    if (tab === "register" && password.length < 6) {
      setError("Parola en az 6 karakter olmalı.")
      return
    }

    setSubmitting(true)
    try {
      const user =
        tab === "register"
          ? await registerAccount(targetEmail, password, displayName)
          : await loginWithPassword(targetEmail, password)
      onAuthenticated(user)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Giriş yapılamadı.")
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="relative z-10 flex min-h-screen flex-col items-center justify-center px-4 py-10">
      <div className="relative w-full max-w-md">
        <img
          src="/clouds/white-cloud.png"
          alt=""
          aria-hidden="true"
          className="sky-float pointer-events-none absolute -top-16 left-1/2 w-[125%] max-w-none -translate-x-1/2 opacity-70 blur-xl select-none"
        />

        <div className="relative rounded-3xl border border-white/65 bg-white/75 p-7 shadow-xl backdrop-blur-xl md:p-8">
          <div className="mb-6 flex flex-col items-center text-center">
            <h1 className="font-heading text-3xl tracking-tight text-foreground md:text-4xl">
              Live Again
            </h1>

            {mode === "setup" ? (
              <p className="mt-2 text-sm text-foreground/75">
                İlk aile hesabını oluşturarak başla
              </p>
            ) : isSingleUnlock ? (
              <div className="mt-4 flex flex-col items-center gap-1.5">
                <div className="flex size-12 items-center justify-center rounded-full bg-primary/15 text-base font-semibold text-primary shadow-inner">
                  {initial}
                </div>
                <p className="text-base font-medium text-foreground">
                  Hoş geldin, {singleName}
                </p>
                <p className="text-xs text-muted-foreground">
                  {status?.single_user_email}
                </p>
              </div>
            ) : (
              <p className="mt-2 text-sm text-foreground/75">
                {tab === "register"
                  ? "Aile anı alanını oluştur"
                  : "Kişisel anı gökyüzüne giriş yap"}
              </p>
            )}
          </div>

          {mode === "multi" && (
            <div className="mb-5 grid grid-cols-2 rounded-full bg-white/60 p-1 shadow-inner">
              <button
                type="button"
                onClick={() => {
                  setTabOverride("login")
                  setError("")
                }}
                className={`rounded-full py-1.5 text-xs font-medium transition ${
                  tab === "login"
                    ? "bg-white text-foreground shadow-xs"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                Giriş yap
              </button>
              <button
                type="button"
                onClick={() => {
                  setTabOverride("register")
                  setError("")
                }}
                className={`rounded-full py-1.5 text-xs font-medium transition ${
                  tab === "register"
                    ? "bg-white text-foreground shadow-xs"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                Hesap oluştur
              </button>
            </div>
          )}

          {(error || notice) && (
            <div
              role="status"
              aria-live="polite"
              className={`mb-4 rounded-2xl px-3.5 py-2.5 text-xs ${
                error
                  ? "bg-destructive/10 text-destructive"
                  : "bg-primary/10 text-foreground/85"
              }`}
            >
              {error || notice}
            </div>
          )}

          <form onSubmit={handleSubmit} className="flex flex-col gap-3.5">
            {tab === "register" && (
              <div className="flex flex-col gap-1">
                <label
                  htmlFor="auth-display-name"
                  className="text-xs font-medium text-foreground/80"
                >
                  Adınız
                </label>
                <Input
                  id="auth-display-name"
                  type="text"
                  autoComplete="name"
                  placeholder="Örn. Ayşe"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  className="rounded-2xl border-white/70 bg-white/80"
                />
              </div>
            )}

            {!isSingleUnlock && (
              <div className="flex flex-col gap-1">
                <label
                  htmlFor="auth-email"
                  className="text-xs font-medium text-foreground/80"
                >
                  E-posta
                </label>
                <Input
                  id="auth-email"
                  type="email"
                  autoComplete="username"
                  placeholder="ornek@aile.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  className="rounded-2xl border-white/70 bg-white/80"
                />
              </div>
            )}

            <div className="flex flex-col gap-1">
              <label
                htmlFor="auth-password"
                className="text-xs font-medium text-foreground/80"
              >
                Parola
              </label>
              <div className="relative">
                <Input
                  id="auth-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete={
                    tab === "register" ? "new-password" : "current-password"
                  }
                  autoFocus={isSingleUnlock}
                  placeholder={tab === "register" ? "En az 6 karakter" : "••••••••"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  className="rounded-2xl border-white/70 bg-white/80 pr-10"
                />
                <button
                  type="button"
                  aria-label={showPassword ? "Parolayı gizle" : "Parolayı göster"}
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute top-1/2 right-2.5 -translate-y-1/2 rounded-full p-1 text-muted-foreground hover:text-foreground"
                >
                  {showPassword ? (
                    <IconEyeOff className="size-4" />
                  ) : (
                    <IconEye className="size-4" />
                  )}
                </button>
              </div>
            </div>

            <Button
              type="submit"
              disabled={submitting}
              className="mt-1 h-10 rounded-full text-sm font-medium shadow-sm"
            >
              {tab === "register" ? (
                <>
                  <IconSparkles className="mr-1.5 size-4" />
                  {submitting ? "Oluşturuluyor..." : "Hesabı oluştur ve başla"}
                </>
              ) : (
                <>
                  <IconLock className="mr-1.5 size-4" />
                  {submitting
                    ? "Giriş yapılıyor..."
                    : isSingleUnlock
                      ? "Gökyüzüne gir"
                      : "Giriş yap"}
                </>
              )}
            </Button>
          </form>

          {mode === "single" && (
            <div className="mt-4 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
              {tab === "login" && !differentAccount && (
                <button
                  type="button"
                  onClick={() => {
                    setDifferentAccount(true)
                    setEmail("")
                    setPassword("")
                    setError("")
                  }}
                  className="hover:text-foreground hover:underline"
                >
                  Farklı hesapla giriş
                </button>
              )}
              {tab === "login" ? (
                <button
                  type="button"
                  onClick={() => {
                    setTabOverride("register")
                    setEmail("")
                    setPassword("")
                    setError("")
                  }}
                  className="hover:text-foreground hover:underline"
                >
                  Yeni hesap oluştur
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    setTabOverride("login")
                    setDifferentAccount(false)
                    setPassword("")
                    setError("")
                  }}
                  className="hover:text-foreground hover:underline"
                >
                  Mevcut hesaba dön
                </button>
              )}
            </div>
          )}

          <p className="mt-5 text-center text-[11px] text-muted-foreground">
            Her kullanıcı yalnızca kendi aile kişilerini ve anılarını görür.
          </p>
        </div>
      </div>
    </div>
  )
}

