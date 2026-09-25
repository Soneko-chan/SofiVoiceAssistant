<script setup>
import { ref } from 'vue'
import { startMicRecording } from '../mic.js'
import { ui } from '../i18n.js'

const emit = defineEmits(['recorded', 'error'])
const props = defineProps({
  disabled: { type: Boolean, default: false },
  lang: { type: String, default: 'auto' },
})

const T = () => ui(props.lang)
const recording = ref(false)
let rec = null

function begin(e) {
  if (props.disabled || recording.value) return
  e.preventDefault()
  recording.value = true
  emit('started')
  rec = startMicRecording(12000)
}

function end() {
  if (!rec) return
  rec.stop()
  const blob = rec.blob
  rec = null
  recording.value = false
  emit('stopped')
  blob.then((b) => {
    if (b && b.size > 2000) emit('recorded', b)
    else emit('error', T().micTooShort)
  })
}
</script>

<template>
  <button
    class="mic-btn"
    :class="{ recording }"
    :disabled="disabled"
    @pointerdown="begin"
    @pointerup="end"
    @pointerleave="recording && end()"
    @pointercancel="end"
  >
    <span>{{ recording ? T().listenMic : T().micBtn }}</span>
  </button>
</template>