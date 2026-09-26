<script setup>
import { reactive, ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { fetchVoiceInfo, setVoiceRef } from '../api.js'
import { startMicRecording } from '../mic.js'
import { ui, format } from '../i18n.js'

const props = defineProps({
  visible: { type: Boolean, default: false },
  settings: { type: Object, required: true },
  health: { type: Object, default: null },
  lang: { type: String, default: 'auto' },
})
const emit = defineEmits(['close', 'change', 'apply'])

const T = () => ui(props.lang)
const s = reactive({ lang: props.lang })
watch(() => props.lang, (v) => { s.lang = v })
const sapi = typeof window !== 'undefined' ? window.sapi : null

const voiceInfo = ref(null)
const voiceBusy = ref(false)
const voiceRecording = ref(false)
const voiceStatus = ref('')

let rec = null

async function refreshVoice() {
  voiceInfo.value = await fetchVoiceInfo()
}

onMounted(refreshVoice)
onBeforeUnmount(() => { if (rec) rec.stop() })

function beginVoiceRecord() {
  if (voiceRecording.value || voiceBusy.value) return
  voiceStatus.value = ''
  voiceRecording.value = true
  rec = startMicRecording(10000)
}

function endVoiceRecord() {
  if (!rec) return
  rec.stop()
  const blob = rec.blob
  rec = null
  voiceRecording.value = false
  voiceBusy.value = true
  voiceStatus.value = T().voiceParsing
  blob.then(async (b) => {
    if (!b || b.size <= 2000) {
      voiceBusy.value = false
      voiceStatus.value = T().voiceTooShort
      return
    }
    try {
      const res = await setVoiceRef(b)
      voiceStatus.value = format(T().voiceDone, { text: res.prompt_text })
      await refreshVoice()
    } catch (err) {
      voiceStatus.value = format(T().voiceErr, { msg: err.message })
    } finally {
      voiceBusy.value = false
    }
  })
}
</script>

<template>
  <Transition name="pop">
    <div v-if="visible" class="panel settings-panel">
      <div class="panel-title">
        {{ T().titleSettings }}
        <button class="icon-btn close" @click="emit('close')">×</button>
      </div>

      <div class="settings-row">
        <span>{{ T().langLabel }}</span>
        <select :value="s.lang" @change="emit('change', { lang: $event.target.value })">
          <option value="auto">{{ T().langAuto }}</option>
          <option value="ru">{{ T().langRu }}</option>
          <option value="en">{{ T().langEn }}</option>
        </select>
      </div>

      <div class="settings-row">
        <span>{{ T().volume }}</span>
        <input
          type="range" min="0" max="1" step="0.05"
          :value="settings.volume"
          @input="emit('change', { volume: Number($event.target.value) })"
        />
      </div>

      <div class="settings-row">
        <span>{{ T().size }}</span>
        <input
          type="range" min="0.5" max="1" step="0.05"
          :value="settings.size"
          @input="emit('change', { size: Number($event.target.value) })"
        />
        <span class="size-val">{{ Math.round(settings.size * 100) }}%</span>
      </div>

      <div class="settings-row">
        <span>{{ T().alwaysTop }}</span>
        <input
          type="checkbox"
          :checked="settings.alwaysOnTop"
          @change="emit('apply', { alwaysOnTop: $event.target.checked })"
        />
      </div>

      <div class="settings-row">
        <span>{{ T().clickThrough }}</span>
        <input
          type="checkbox"
          :checked="settings.clickThrough"
          @change="emit('apply', { clickThrough: $event.target.checked })"
        />
      </div>

      <div class="settings-row">
        <span>{{ T().backend }}</span>
        <input
          class="pet-text-input backend-input"
          :value="settings.backend"
          @change="emit('apply', { backend: $event.target.value })"
        />
      </div>

      <div class="settings-row">
        <span>
          <span class="status-dot" :style="{ background: (health && health.status === 'ok') ? '#3aa953' : '#cf3b3b' }" />
          {{ health && health.status === 'ok'
            ? format(T().serverOk, { model: health.model || '?', tts: health.tts || '?' })
            : T().serverDown }}
        </span>
      </div>

      <div class="voice-box">
        <div class="voice-title">{{ T().voiceTitle }}</div>
        <div v-if="voiceInfo" class="voice-meta">
          <div>{{ format(T().voiceRef, { ref: voiceInfo.ref, sec: voiceInfo.duration_s }) }}</div>
          <div class="voice-text">«{{ voiceInfo.prompt_text }}»</div>
        </div>
        <div class="voice-actions">
          <button
            class="mic-btn voice-btn"
            :class="{ recording: voiceRecording }"
            :disabled="voiceBusy"
            @pointerdown="beginVoiceRecord"
            @pointerup="endVoiceRecord"
            @pointerleave="voiceRecording && endVoiceRecord()"
            @pointercancel="endVoiceRecord"
          >
            {{ voiceRecording ? T().voiceActionRec : voiceBusy ? T().voiceActionBusy : T().voiceActionIdle }}
          </button>
        </div>
        <div v-if="voiceStatus" class="voice-status">{{ voiceStatus }}</div>
        <div class="voice-hint">{{ T().voiceHint }}</div>
      </div>

      <div class="settings-row quit-row">
        <button class="mic-btn quit" @click="sapi?.quit ? sapi.quit() : emit('close')">
          {{ T().quit }}
        </button>
      </div>
    </div>
  </Transition>
</template>

<style scoped>
.backend-input {
  width: calc(var(--s) * 150px);
}
.size-val {
  min-width: calc(var(--s) * 44px);
  text-align: right;
  font-size: calc(var(--s) * 13px);
  color: #7a4a1d;
  font-weight: 600;
}
.quit-row {
  justify-content: center;
}
.quit {
  font-size: calc(var(--s) * 13px);
  padding: calc(var(--s) * 6px) calc(var(--s) * 14px);
}
.close {
  width: calc(var(--s) * 24px);
  height: calc(var(--s) * 24px);
  font-size: calc(var(--s) * 14px);
  border-radius: 50%;
  border: none;
  background: #ffdfc2;
  color: #7a4a1d;
  cursor: pointer;
}
.voice-box {
  padding: calc(var(--s) * 12px) calc(var(--s) * 14px);
  border-bottom: 1px solid #f8eadd;
  display: flex;
  flex-direction: column;
  gap: calc(var(--s) * 8px);
}
.voice-title {
  font-weight: 600;
  color: #7a4a1d;
  font-size: calc(var(--s) * 14px);
}
.voice-meta {
  font-size: calc(var(--s) * 13px);
  color: #4a2f1a;
}
.voice-text {
  font-style: italic;
  color: #7a5c3a;
  font-size: calc(var(--s) * 12px);
  margin-top: calc(var(--s) * 4px);
}
.voice-actions {
  display: flex;
  gap: calc(var(--s) * 8px);
  align-items: center;
}
.voice-btn {
  font-size: calc(var(--s) * 14px);
  padding: calc(var(--s) * 8px) calc(var(--s) * 14px);
}
.voice-btn.recording {
  background: #ff7a85;
  border-color: #ff5a66;
  color: #fff;
}
.voice-status {
  font-size: calc(var(--s) * 13px);
  color: #3d6a3a;
  white-space: pre-line;
}
.voice-hint {
  font-size: calc(var(--s) * 12px);
  color: #9a7a58;
}
.pop-enter-active,
.pop-leave-active {
  transition: opacity 0.15s ease, transform 0.15s ease;
}
.pop-enter-from,
.pop-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}
</style>