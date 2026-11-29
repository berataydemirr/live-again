import type { components } from "./schema"

export type Person = components["schemas"]["Person"]
export type PersonIn = components["schemas"]["PersonIn"]
export type Memory = components["schemas"]["Memory"]
export type VoiceClip = components["schemas"]["VoiceClip"]
export type GenImage = components["schemas"]["GenImage"]
export type Config = components["schemas"]["Config"]
export type VoiceInterview = components["schemas"]["VoiceInterview"]
export type InterviewAttempt = components["schemas"]["InterviewAttempt"]
export type InterviewTurn = components["schemas"]["InterviewTurn"]
export type InterviewReplyResponse =
  components["schemas"]["InterviewReplyResponse"]

export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"

const R2_DEV = /^https:\/\/[^/]+\.r2\.dev\/(media\/.+)$/

// Aileyle paylaşılan erişim anahtarı. API her istekte `X-Access-Key` ister; <img>/<audio>
// başlık gönderemediği için medya adreslerine yalnız medya okuyabilen `k` jetonu eklenir.
const KEY = "live-again:access-key"
const MEDIA_KEY = "live-again:media-token"
export const AUTH_EVENT = "live-again:auth-required"

const read = (k: string) => {
  try {
    return typeof window === "undefined" ? "" : (localStorage.getItem(k) ?? "")
  } catch {
    return ""
  }
}
let accessKey = read(KEY)
let mediaToken = read(MEDIA_KEY)

export const hasAccessKey = () => Boolean(accessKey)

export function setAccess(key: string, token: string) {
  accessKey = key
  mediaToken = token
  try {
    localStorage.setItem(KEY, key)
    localStorage.setItem(MEDIA_KEY, token)
  } catch {
    /* gizli pencere: yalnız bu oturumda geçerli */
  }
}

export function clearAccess() {
  accessKey = ""
  mediaToken = ""
  try {
    localStorage.removeItem(KEY)
    localStorage.removeItem(MEDIA_KEY)
  } catch {
    /* yok say */
  }
}

/** Anahtarı dener; doğruysa saklar. */
export async function login(key: string) {
  const res = await fetch(`${API}/api/session`, {
    headers: { "x-access-key": key },
  })
  if (res.status === 401) throw new Error("Erişim anahtarı yanlış.")
  if (res.status === 429)
    throw new Error("Çok fazla deneme; bir dakika bekleyin.")
  if (!res.ok) throw new Error(`Sunucuya ulaşılamadı (${res.status}).`)
  const body = (await res.json()) as { media_token: string }
  setAccess(key, body.media_token)
}

const withToken = (url: string) =>
  mediaToken && !/[?&]k=/.test(url)
    ? `${url}${url.includes("?") ? "&" : "?"}k=${mediaToken}`
    : url

/**
 * Medya adresi. `/media/...` API üzerinden. R2 adresleri de API üzerinden (`/api/r2/...`)
 * alınır: bazı ağlar (ör. Türkiye'deki internet sağlayıcıları) `*.r2.dev`'i engelliyor.
 */
export const media = (path?: string | null) => {
  if (!path) return ""
  const r2 = R2_DEV.exec(path)
  if (r2) return withToken(`${API}/api/r2/${r2[1]}`)
  if (path.startsWith(`${API}/`)) return withToken(path)
  return path.startsWith("http") ? path : withToken(`${API}${path}`)
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData
        ? {}
        : { "content-type": "application/json" }),
      "x-access-key": accessKey,
      ...init?.headers,
    },
  })
  if (res.status === 401) {
    clearAccess()
    window.dispatchEvent(new Event(AUTH_EVENT))
  }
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

function buildInterviewForm(payload: {
  text?: string
  audio?: Blob
  filename?: string
  verdictHint?: "auto" | "yes" | "no" | "force_retry" | "done"
  audioMode?: "auto" | "local" | "cloud"
}): FormData {
  const form = new FormData()
  if (payload.text) form.append("text", payload.text)
  if (payload.verdictHint) form.append("verdict_hint", payload.verdictHint)
  if (payload.audioMode) {
    form.append("audio_mode", payload.audioMode === "local" ? "local" : "auto")
  }
  if (payload.audio) {
    form.append("audio", payload.audio, payload.filename ?? "kayit.webm")
  }
  return form
}

export async function startVoiceInterview(
  mid: string,
  payload: {
    text?: string
    audio?: Blob
    filename?: string
    audioMode?: "auto" | "local" | "cloud"
  },
  signal?: AbortSignal
): Promise<InterviewReplyResponse> {
  return api<InterviewReplyResponse>(`/api/memories/${mid}/interview/start`, {
    method: "POST",
    body: buildInterviewForm(payload),
    signal,
  })
}

export async function replyVoiceInterview(
  mid: string,
  payload: {
    text?: string
    audio?: Blob
    filename?: string
    verdictHint?: "auto" | "yes" | "no" | "force_retry" | "done"
    audioMode?: "auto" | "local" | "cloud"
  },
  signal?: AbortSignal
): Promise<InterviewReplyResponse> {
  return api<InterviewReplyResponse>(`/api/memories/${mid}/interview/reply`, {
    method: "POST",
    body: buildInterviewForm(payload),
    signal,
  })
}

export async function resetVoiceInterview(mid: string): Promise<Memory> {
  return api<Memory>(`/api/memories/${mid}/interview/reset`, {
    method: "POST",
  })
}
