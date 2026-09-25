<script setup>
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import PetSprite from './components/PetSprite.vue'
import ChatWindow from './components/ChatWindow.vue'
import VoiceButton from './components/VoiceButton.vue'
import SettingsPanel from './components/SettingsPanel.vue'
import { chatWithAudio, fetchHealth, silenceWav, wakePoll, backendUrl, setBackendUrl } from './api.js'
import { startMicRecording } from './mic.js'
import { ui, format } from './i18n.js'

const sapi = typeof window !== 'undefined' ? window.sapi : null

const settings = reactive({
  lang: localStorage.getItem('sofi.lang') || 'auto',
  volume: Number(localStorage.getItem('sofi.volume') || 0.9),
  alwaysOnTop: localStorage.getItem('sofi.top') !== 'off',
  clickThrough: localStorage.getItem('sofi.ct') === 'on',
  backend: backendUrl(),
})

const health = ref(null)
const messages = ref([])
const busy = ref(false)
const speaking = ref(false)
const recording = ref(false)
const lipParams = ref([])
const bubbleText = ref('')
const bubbleBusy = ref(false)
const showChat = ref(false)
const showSettings = ref(false)
const textInput = ref('')
const stageOffset = reactive({ x: 0, y: 0 })

let audio = null
let healthTimer = null
let wakeTimer = null
let lastWakeAt = 0

const T = () => ui(settings.lang)

const sapiMove = sapi?.moveBy

function onOver() { sapi?.setPass?.(false) }
function onOut() { sapi?.setPass?.(true) }

function applyClickThrough() {
  if (!sapi) return
  if (settings.clickThrough) {
    sapi.setPass(true)
    window.addEventListener('mouseover', onOver)
    window.addEventListener('mouseout', onOut)
  } else {
    sapi.setPass(false)
    window.removeEventListener('mouseover', onOver)
    window.removeEventListener('mouseout', onOut)
  }
}

async function pollHealth() {
  health.value = await fetchHealth()
}

async function wakeTick() {
  if (busy.value || speaking.value || recording.value) return
  if (Date.now() - lastWakeAt < 15000) return
  const res = await wakePoll()
  if (!res || !res.woken) return
  lastWakeAt = Date.now()
  showBubble(T().listen, false)
  const rec = startMicRecording(8000)
  recording.value = true
  rec.blob.then((b) => {
    recording.value = false
    if (b && b.size > 2000) runChat(b, settings.lang)
    else clearBubble()
  })
}

onMounted(() => {
  pollHealth()
  healthTimer = setInterval(pollHealth, 10000)
  wakeTimer = setInterval(wakeTick, 700)
  if (sapi && settings.alwaysOnTop) sapi.setTop?.(true)
  applyClickThrough()
})

onBeforeUnmount(() => {
  clearInterval(healthTimer)
  clearInterval(wakeTimer)
  if (audio) audio.pause()
})

function updateSettings(patch) {
  Object.assign(settings, patch)
  if (patch.lang !== undefined) localStorage.setItem('sofi.lang', patch.lang)
  if (patch.volume !== undefined) localStorage.setItem('sofi.volume', String(patch.volume))
  if (patch.alwaysOnTop !== undefined) {
    localStorage.setItem('sofi.top', patch.alwaysOnTop ? 'on' : 'off')
    sapi?.setTop?.(patch.alwaysOnTop)
  }
  if (patch.clickThrough !== undefined) {
    localStorage.setItem('sofi.ct', patch.clickThrough ? 'on' : 'off')
    applyClickThrough()
  }
  if (patch.backend !== undefined) {
    setBackendUrl(patch.backend)
  }
}

function showBubble(text, thinking = false) {
  bubbleText.value = text
  bubbleBusy.value = thinking
}

function clearBubble() {
  bubbleText.value = ''
}

async function runChat(wavBlob, lang) {
  if (busy.value) return
  busy.value = true
  showBubble('…', true)
  try {
    const resp = await chatWithAudio(wavBlob, lang || settings.lang)
    if (resp.user_text) messages.value.push({ role: 'user', text: resp.user_text })
    if (resp.assistant_text) messages.value.push({ role: 'sofi', text: resp.assistant_text })
    showBubble(resp.assistant_text || T().hm, false)
    if (resp.audio_base64) speak(resp)
  } catch (err) {
    showBubble(format(T().err, { msg: err.message }), false)
  } finally {
    busy.value = false
  }
}

function speak(resp) {
  if (audio) audio.pause()
  const bytes = resp.audio_base64.split(',')[1] || resp.audio_base64
  audio = new Audio(`data:audio/wav;base64,${bytes}`)
  audio.volume = settings.volume
  lipParams.value = Array.isArray(resp.lip_params) ? resp.lip_params : []
  audio.onplay = () => { speaking.value = true }
  audio.onended = () => { speaking.value = false }
  audio.onerror = () => { speaking.value = false; showBubble(T().a2vErr, false) }
  audio.play().catch((e) => { speaking.value = false; console.warn(e) })
}

async function onRecorded(blob) {
  await runChat(blob, settings.lang)
}

function onMicError(msg) {
  showBubble(msg, false)
}

async function onTextSend() {
  const text = textInput.value.trim()
  if (!text) return
  textInput.value = ''
  messages.value.push({ role: 'user', text })
  await runChat(silenceWav(0.3), settings.lang)
}

function onTap() {
  showBubble(T().nya)
  setTimeout(clearBubble, 1500)
}

const onDragStart = () => {}
const onDrag = ({ dx, dy }) => {
  sapiMove?.({ dx, dy })
  stageOffset.x += dx
  stageOffset.y += dy
}
const onDragEnd = () => {}

function quit() {
  if (sapi?.quit) sapi.quit()
  else window.close?.()
}
</script>

<template>
  <div class="pet-shell">
    <div
      class="pet-stage"
      :style="{ transform: `translate(${stageOffset.x}px, ${stageOffset.y}px)` }"
    >
      <PetSprite
        :speaking="speaking"
        :lip-params="lipParams"
        :size="380"
        @drag-start="onDragStart"
        @drag="onDrag"
        @drag-end="onDragEnd"
        @tap="onTap"
      />
    </div>

    <div class="hud">
      <button class="icon-btn" :title="T().titleChat" @click="showChat = !showChat">💬</button>
      <button class="icon-btn" :title="T().titleSettings" @click="showSettings = !showSettings">⚙</button>
      <button class="icon-btn quit-btn" :title="T().titleQuit" @click="quit">✕</button>
    </div>

    <div class="bubble" :class="{ show: bubbleText }">
      <template v-if="bubbleBusy">{{ T().thinking }}</template>
      <template v-else>{{ bubbleText }}</template>
    </div>

    <div class="mic-zone">
      <VoiceButton :disabled="busy" :lang="settings.lang" @started="recording = true" @stopped="recording = false" @recorded="onRecorded" @error="onMicError" />
      <input
        class="pet-text-input"
        v-model="textInput"
        :placeholder="T().inputPh"
        @keydown.enter="onTextSend"
      />
    </div>

    <ChatWindow
      :visible="showChat"
      :messages="messages"
      :busy="busy"
      :lang="settings.lang"
      @close="showChat = false"
    />

    <SettingsPanel
      :visible="showSettings"
      :settings="settings"
      :health="health"
      :lang="settings.lang"
      @close="showSettings = false"
      @change="updateSettings"
      @apply="updateSettings"
    />
  </div>
</template>