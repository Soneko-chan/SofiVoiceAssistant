// backend HTTP client + audio helpers
const DEFAULT_URL = 'http://127.0.0.1:8000'

export function backendUrl() {
  return localStorage.getItem('sofi.backend') || DEFAULT_URL
}

export function setBackendUrl(u) {
  localStorage.setItem('sofi.backend', u)
}

export async function fetchHealth() {
  try {
    const r = await fetch(`${backendUrl()}/api/health`, { signal: AbortSignal.timeout(3000) })
    return r.ok ? await r.json() : null
  } catch {
    return null
  }
}

export async function chatWithAudio(wavBlob, lang) {
  const fd = new FormData()
  fd.append('audio', wavBlob, 'speech.wav')
  fd.append('lang', lang || 'auto')
  const r = await fetch(`${backendUrl()}/api/chat`, { method: 'POST', body: fd, signal: AbortSignal.timeout(240000) })
  if (!r.ok) {
    let detail = `HTTP ${r.status}`
    try { detail = (await r.json()).detail || detail } catch {}
    throw new Error(detail)
  }
  return r.json()
}

export async function tutorText(text, lang) {
  const r = await fetch(`${backendUrl()}/api/tutor/text`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, lang: lang || 'auto' }),
    signal: AbortSignal.timeout(240000),
  })
  if (!r.ok) {
    let detail = `HTTP ${r.status}`
    try { detail = (await r.json()).detail || detail } catch {}
    throw new Error(detail)
  }
  return r.json()
}

export async function wakePoll() {
  try {
    const r = await fetch(`${backendUrl()}/api/wake/poll`, { signal: AbortSignal.timeout(1500) })
    return r.ok ? await r.json() : { woken: false }
  } catch {
    return { woken: false }
  }
}

export async function fetchVoiceInfo() {
  try {
    const r = await fetch(`${backendUrl()}/api/voice`, { signal: AbortSignal.timeout(3000) })
    return r.ok ? await r.json() : null
  } catch {
    return null
  }
}

export async function setVoiceRef(wavBlob) {
  const fd = new FormData()
  fd.append('audio', wavBlob, 'voice.wav')
  const r = await fetch(`${backendUrl()}/api/voice/ref`, { method: 'POST', body: fd, signal: AbortSignal.timeout(120000) })
  if (!r.ok) {
    let detail = `HTTP ${r.status}`
    try { detail = (await r.json()).detail || detail } catch {}
    throw new Error(detail)
  }
  return r.json()
}

// minimal 16k mono silence wav (for keyboard-only chat path)
export function silenceWav(seconds = 0.3) {
  const rate = 16000
  const n = Math.round(rate * seconds)
  const buf = new ArrayBuffer(44 + n * 2)
  const v = new DataView(buf)
  const wstr = (off, s) => { for (let i = 0; i < s.length; i++) v.setUint8(off + i, s.charCodeAt(i)) }
  wstr(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); wstr(8, 'WAVE')
  wstr(12, 'fmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true)
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true)
  wstr(36, 'data'); v.setUint32(40, n * 2, true)
  return new Blob([buf], { type: 'audio/wav' })
}