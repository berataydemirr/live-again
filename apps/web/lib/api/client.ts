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
    throw new Error(body.detail ?? `${res.status}`)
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
