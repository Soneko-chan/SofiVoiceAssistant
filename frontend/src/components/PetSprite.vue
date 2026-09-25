<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({
  speaking: { type: Boolean, default: false },
  lipParams: { type: Array, default: () => [] },
  size: { type: Number, default: 300 },
})
const emit = defineEmits(['dragStart', 'drag', 'dragEnd', 'tap'])

const canvasRef = ref(null)
let ctx = null
let raf = 0
let dpr = 1

const raw = import.meta.glob('../assets/pet/**/*.png', { eager: true, query: '?url', import: 'default' })

const idleSets = {}
const talkSets = {}
for (const key of Object.keys(raw)) {
  const m = key.match(/assets\/pet\/([^/]+)\/([^/]+)\/(\d+)_(\d+)\.png$/)
  if (!m) continue
  const [__, group, sub, idx, dur] = m
  const key2 = `${group}/${sub}`
  const entry = { url: raw[key], dur: Number(dur), idx: Number(idx) }
  if (group === 'idle') (idleSets[key2] ||= []).push(entry)
  else if (group === 'talk') (talkSets[key2] ||= []).push(entry)
}
for (const s of Object.values(idleSets)) s.sort((a, b) => a.idx - b.idx)
for (const s of Object.values(talkSets)) s.sort((a, b) => a.idx - b.idx)

const talkFrameList = Object.values(talkSets).flat()
const idleSetKeys = Object.keys(idleSets).sort()
const talkSetKeys = Object.keys(talkSets).sort()

let imgCache = {}
let talkTimeline = []
let animStart = 0
let idleLoops = 0
let dragState = null

const talkFallback = talkSetKeys.length
  ? talkSets[talkSetKeys[0]].concat(talkSets[talkSetKeys[2] || talkSetKeys[1]] || [])
  : []

function preload() {
  const all = [...Object.values(idleSets).flat(), ...Object.values(talkSets).flat()]
  return Promise.all(all.map((e) => new Promise((res) => {
    const im = new Image()
    imgCache[e.url] = im
    im.onload = res
    im.src = e.url
  })))
}

function pickIdleLoop() {
  idleLoops++
  return idleSets[idleSetKeys[idleLoops % idleSetKeys.length]]
}

let currentIdle = pickIdleLoop()

function frameFor(t) {
  if (props.speaking) {
    if (talkTimeline.length) {
      let pick = talkTimeline[0]
      for (const p of talkTimeline) {
        if (p.t <= t) pick = p
        else break
      }
      return imgCache[pick.url]
    }
    return imgCache[talkFallback[Math.floor(t / 125) % talkFallback.length]?.url]
  }
  const total = currentIdle.reduce((n, f) => n + f.dur, 0)
  let acc = t % total
  for (const f of currentIdle) {
    if (acc < f.dur) return imgCache[f.url]
    acc -= f.dur
  }
  return imgCache[currentIdle[0]?.url]
}

function buildTimeline() {
  if (!props.lipParams.length) { talkTimeline = []; return }
  const frames = talkFrameList
  const n = frames.length
  talkTimeline = props.lipParams.map((p) => ({
    t: p.t,
    url: frames[Math.min(n - 1, Math.round(p.mouth_open * (n - 1)))]?.url,
  }))
}

function tick(now) {
  const el = now - animStart
  const img = frameFor(el)
  if (img && ctx) {
    ctx.clearRect(0, 0, props.size, props.size)
    ctx.drawImage(img, 0, 0, props.size, props.size)
  }
  raf = requestAnimationFrame(tick)
}

function move(size) {
  if (!canvasRef.value) return
  ctx = canvasRef.value.getContext('2d')
  dpr = window.devicePixelRatio || 1
  canvasRef.value.width = size * dpr
  canvasRef.value.height = size * dpr
  canvasRef.value.style.width = `${size}px`
  canvasRef.value.style.height = `${size}px`
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
}

onMounted(async () => {
  move(props.size)
  await preload()
  buildTimeline()
  animStart = performance.now()
  raf = requestAnimationFrame(tick)
})

onBeforeUnmount(() => cancelAnimationFrame(raf))

watch(() => props.speaking, (on) => {
  if (on) {
    buildTimeline()
    animStart = performance.now()
  }
})

watch(() => props.size, (s) => move(s))

watch(() => props.lipParams, () => { if (props.speaking) buildTimeline() })

function onPointerDown(e) {
  dragState = { x: e.clientX, y: e.clientY, moved: false }
  canvasRef.value.setPointerCapture?.(e.pointerId)
  emit('dragStart')
}
function onPointerMove(e) {
  if (!dragState) return
  const dx = e.clientX - dragState.x
  const dy = e.clientY - dragState.y
  if (Math.abs(dx) + Math.abs(dy) > 3) dragState.moved = true
  if (dragState.moved) { dragState.x = e.clientX; dragState.y = e.clientY; emit('drag', { dx, dy }) }
}
function onPointerUp(e) {
  if (!dragState) return
  const wasDrag = dragState.moved
  dragState = null
  if (!wasDrag) emit('tap')
  emit('dragEnd')
}
</script>

<template>
  <canvas
    ref="canvasRef"
    class="pet-canvas"
    :style="{ cursor: 'grab' }"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="onPointerUp"
    @pointercancel="onPointerUp"
  />
</template>