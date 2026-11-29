import type { components } from "./schema"

export type Person = components["schemas"]["Person"]
export type PersonIn = components["schemas"]["PersonIn"]
export type Memory = components["schemas"]["Memory"]
export type VoiceClip = components["schemas"]["VoiceClip"]
export type GenImage = components["schemas"]["GenImage"]
export type Config = components["schemas"]["Config"]
export type AuthStatus = components["schemas"]["AuthStatus"]
export type UserRead = components["schemas"]["UserRead"]
type BearerResponse = components["schemas"]["BearerResponse"]

export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"

const TOKEN_KEY = "live-again:token"
let unauthorizedHandler: (() => void) | null = null

export const getToken = (): string | null =>
  typeof window === "undefined" ? null : localStorage.getItem(TOKEN_KEY)

export const setToken = (token: string) => {
  if (typeof window !== "undefined") localStorage.setItem(TOKEN_KEY, token)
}

export const clearToken = () => {
  if (typeof window !== "undefined") localStorage.removeItem(TOKEN_KEY)
}

export const onUnauthorized = (handler: (() => void) | null) => {
  unauthorizedHandler = handler
}

const AUTH_ERRORS: Record<string, string> = {
  LOGIN_BAD_CREDENTIALS: "E-posta veya parola hatalı.",
  LOGIN_USER_NOT_VERIFIED: "Hesap doğrulanmamış.",
  REGISTER_USER_ALREADY_EXISTS: "Bu e-posta ile kayıtlı bir hesap zaten var.",
  REGISTER_INVALID_PASSWORD: "Parola en az 6 karakter olmalı.",
}

function formatErrorDetail(detail: unknown, status: number): string {
  if (typeof detail === "string") return AUTH_ERRORS[detail] ?? detail
  if (
    detail &&
    typeof detail === "object" &&
    "code" in detail &&
    typeof (detail as { code?: unknown }).code === "string"
  ) {
    const code = (detail as { code: string; reason?: string }).code
    return (
      AUTH_ERRORS[code] ??
      (detail as { reason?: string }).reason ??
      `${status}`
    )
  }
  if (Array.isArray(detail)) {
    return detail
      .map((d: { msg?: string }) => d.msg ?? JSON.stringify(d))
      .join("; ")
  }
  return `${status}`
}

const R2_DEV = /^https:\/\/[^/]+\.r2\.dev\/(media\/.+)$/

/**
 * Medya adresi. `/media/...` API üzerinden. R2 adresleri de API üzerinden (`/api/r2/...`)
 * alınır: bazı ağlar (ör. Türkiye'deki internet sağlayıcıları) `*.r2.dev`'i engelliyor.
 */
export const media = (path?: string | null) => {
  if (!path) return ""
  const r2 = R2_DEV.exec(path)
  if (r2) return `${API}/api/r2/${r2[1]}`
  return path.startsWith("http") ? path : `${API}${path}`
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken()
  const headers = new Headers(init?.headers)
  if (
    !(init?.body instanceof FormData) &&
    !(init?.body instanceof URLSearchParams) &&
    !headers.has("content-type")
  ) {
    headers.set("content-type", "application/json")
  }
  if (token && !headers.has("authorization")) {
    headers.set("authorization", `Bearer ${token}`)
  }

  const res = await fetch(`${API}${path}`, {
    ...init,
    headers,
  })
  if (res.status === 401 && path !== "/api/auth/jwt/login") {
    clearToken()
    unauthorizedHandler?.()
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(formatErrorDetail(body.detail, res.status))
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export const getAuthStatus = () => api<AuthStatus>("/api/auth/status")

export const getMe = () => api<UserRead>("/api/users/me")

export async function loginWithPassword(
  email: string,
  password: string
): Promise<UserRead> {
  const form = new URLSearchParams({
    username: email.trim().toLowerCase(),
    password,
  })
  const res = await api<BearerResponse>("/api/auth/jwt/login", {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: form,
  })
  setToken(res.access_token)
  return getMe()
}

export async function registerAccount(
  email: string,
  password: string,
  displayName: string
): Promise<UserRead> {
  const normalized = email.trim().toLowerCase()
  await api<UserRead>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify({
      email: normalized,
      password,
      display_name: displayName.trim(),
    }),
  })
  return loginWithPassword(normalized, password)
}

export async function logoutAccount(): Promise<void> {
  try {
    if (getToken()) {
      await api<void>("/api/auth/jwt/logout", { method: "POST" })
    }
  } catch {
    // Token zaten geçersiz olabilir; yerelde temizlemeye devam et.
  } finally {
    clearToken()
  }
}

export const post = <T>(path: string, body?: unknown) =>
  api<T>(path, {
    method: "POST",
    body: body instanceof FormData ? body : JSON.stringify(body ?? {}),
  })

/** Maske jetonlarını yerelde gerçek isimlere çevirir (sadece ekranda). */
export const restore = (text: string, tokens: Record<string, string> = {}) =>
  Object.entries(tokens)
    .sort((a, b) => b[0].length - a[0].length)
    .reduce((t, [k, v]) => t.split(k).join(v), text)

export async function uploadInterview(
  mid: string,
  file: File,
  speaker: string,
  local: boolean
) {
  if (!file.size || file.size > 128 * 1024 * 1024)
    throw new Error("1 bayt ile 128 MB arasında bir kayıt seçin.")
  const bytes = await crypto.subtle.digest("SHA-256", await file.arrayBuffer())
  const digest = Array.from(new Uint8Array(bytes), (b) =>
    b.toString(16).padStart(2, "0")
  ).join("")
  const key = ["ses", mid, digest, speaker, local].join(":")
  const upload = localStorage.getItem(key) ?? crypto.randomUUID()
  localStorage.setItem(key, upload)
  const path = `/api/memories/${mid}/uploads/${upload}`
  let offset = await api<number>(path)
  while (offset < file.size) {
    const form = new FormData()
    form.append("file", file.slice(offset, offset + 2 * 1024 * 1024))
    offset = await post<number>(`${path}?offset=${offset}`, form)
  }
  const result = await post<Memory>(
    `${path}/finish?digest=${digest}&speaker=${speaker}&audio_mode=${local ? "local" : "auto"}`
  )
  return result
}
