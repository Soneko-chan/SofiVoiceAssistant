// Mic capture -> 16 kHz mono 16-bit PCM WAV blob (works in browser & Electron)

export function startMicRecording(maxMs = 15000) {
  const ctx = new (window.AudioContext || window.webkitAudioContext)()
  const chunks = []
  let stream = null
  let source = null
  let node = null
  let timer = null
  let finished = false
  let resolveBlob = null

  // Voice-activity detection: stop recording shortly after the user stops talking
  // instead of waiting out the full fixed window (this is what makes every wake/PTT
  // exchange feel instant). Falls back to maxMs when ambient noise never goes quiet.
  const energyThreshold = 0.014
  const tailSilenceMs = 1000
  const minSpeechMs = 500
  const t0 = performance.now()
  let speechSeen = false
  let lastVoiceAt = 0

  const makeBlob = () => chunksToWav16k(chunks, ctx.sampleRate)

  const finalize = () => {
    if (finished) return
    finished = true
    if (timer) clearTimeout(timer)
    try { node.disconnect() } catch {}
    try { source.disconnect() } catch {}
    if (stream) stream.getTracks().forEach((t) => t.stop())
    if (ctx.state !== 'closed') ctx.close()
    if (resolveBlob) resolveBlob(makeBlob())
  }

  const blobPromise = new Promise((resolve) => { resolveBlob = resolve })

  navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, sampleRate: 48000 } })
    .then((s) => {
      stream = s
      source = ctx.createMediaStreamSource(stream)
      node = ctx.createScriptProcessor(4096, 1, 1)
      node.onaudioprocess = (ev) => {
        const data = ev.inputBuffer.getChannelData(0)
        chunks.push(new Float32Array(data))
        let peak = 0
        for (let i = 0; i < data.length; i++) {
          const v = Math.abs(data[i])
          if (v > peak) peak = v
        }
        const now = performance.now() - t0
        if (peak > energyThreshold) {
          speechSeen = true
          lastVoiceAt = now
        } else if (speechSeen && now - lastVoiceAt > tailSilenceMs && now > minSpeechMs) {
          finalize()
        }
      }
      source.connect(node)
      node.connect(ctx.destination)
      timer = setTimeout(finalize, maxMs)
    })
    .catch((err) => {
      if (resolveBlob) resolveBlob(null)
    })

  return { stop: finalize, blob: blobPromise }
}

function downsample(src, srcRate, dstRate) {
  if (srcRate === dstRate) return src
  const ratio = srcRate / dstRate
  const out = new Float32Array(Math.floor(src.length / ratio))
  for (let i = 0; i < out.length; i++) {
    const p = i * ratio
    const i0 = Math.floor(p)
    const f = p - i0
    out[i] = src[i0] * (1 - f) + (src[Math.min(i0 + 1, src.length - 1)] * f || 0)
  }
  return out
}

export function chunksToWav16k(chunks, srcRate) {
  let total = 0
  for (const c of chunks) total += c.length
  const merged = new Float32Array(total)
  let off = 0
  for (const c of chunks) { merged.set(c, off); off += c.length }
  const pcm = downsample(merged, srcRate, 16000)
  const n = pcm.length
  const buf = new ArrayBuffer(44 + n * 2)
  const v = new DataView(buf)
  const wstr = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)) }
  wstr(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); wstr(8, 'WAVE')
  wstr(12, 'fmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true)
  v.setUint32(24, 16000, true); v.setUint32(28, 16000 * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true)
  wstr(36, 'data'); v.setUint32(40, n * 2, true)
  let p = 44
  for (let i = 0; i < n; i++) {
    const s = Math.max(-1, Math.min(1, pcm[i]))
    v.setInt16(p, s < 0 ? s * 0x8000 : s * 0x7fff, true)
    p += 2
  }
  return new Blob([buf], { type: 'audio/wav' })
}