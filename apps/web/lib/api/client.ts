import type { components } from "./schema"

export type Person = components["schemas"]["Person"]
export type PersonIn = components["schemas"]["PersonIn"]
export type Memory = components["schemas"]["Memory"]
export type VoiceClip = components["schemas"]["VoiceClip"]
export type GenImage = components["schemas"]["GenImage"]
export type Config = components["schemas"]["Config"]

export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"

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
  const res = await fetch(`${API}${path}`, {
    ...init,
    headers:
      init?.body instanceof FormData
        ? init.headers
        : { "content-type": "application/json", ...init?.headers },
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    const detail = Array.isArray(body.detail)
      ? body.detail
          .map((d: { msg?: string }) => d.msg ?? JSON.stringify(d))
          .join("; ")
      : body.detail
    throw new Error(detail ?? `${res.status}`)
  }
  return res.json() as Promise<T>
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
