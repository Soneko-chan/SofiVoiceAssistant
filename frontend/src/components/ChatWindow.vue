<script setup>
import { ui } from '../i18n.js'
const props = defineProps({
  messages: { type: Array, default: () => [] },
  visible: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
  lang: { type: String, default: 'auto' },
})
const emit = defineEmits(['close'])
const T = () => ui(props.lang)
</script>

<template>
  <Transition name="pop">
    <div v-if="visible" class="panel chat-panel">
      <div class="panel-title">
        {{ T().chatTitle }}
        <button class="icon-btn close" @click="emit('close')">×</button>
      </div>
      <div class="chat-log">
        <div v-if="!messages.length && !busy" class="chat-line sofi">{{ T().chatHint }}</div>
        <template v-for="(m, i) in messages" :key="i">
          <div v-if="m.role === 'user'" class="chat-line user">{{ m.text }}</div>
          <div v-else class="chat-line sofi">{{ m.text }}</div>
        </template>
        <div v-if="busy" class="chat-line sofi thinking">{{ T().thinking }}</div>
      </div>
    </div>
  </Transition>
</template>

<style scoped>
.chat-panel .panel-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.close {
  width: 24px;
  height: 24px;
  font-size: 14px;
  border-radius: 50%;
  border: none;
  background: #ffdfc2;
  color: #7a4a1d;
  cursor: pointer;
}
.thinking {
  color: #b07430;
  font-style: italic;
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