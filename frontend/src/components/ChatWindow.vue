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
          <div v-else class="chat-line sofi">
            <div>{{ m.text }}</div>
            <div v-if="m.tutor" class="tutor-notes">
              <div v-if="m.tutor.correction" class="tutor-corr">
                <span class="tutor-tag">Correction</span>{{ m.tutor.correction }}
              </div>
              <div v-if="m.tutor.question" class="tutor-q">
                <span class="tutor-tag">Q</span>{{ m.tutor.question }}
              </div>
            </div>
          </div>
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
  width: calc(var(--s) * 24px);
  height: calc(var(--s) * 24px);
  font-size: calc(var(--s) * 14px);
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
.tutor-notes {
  margin-top: calc(var(--s) * 6px);
  padding-top: calc(var(--s) * 6px);
  border-top: 1px dotted rgba(232, 135, 58, 0.4);
  display: flex;
  flex-direction: column;
  gap: calc(var(--s) * 4px);
}
.tutor-corr,
.tutor-q {
  font-size: calc(var(--s) * 12px);
  line-height: 1.4;
  color: #5a6530;
  word-break: break-word;
}
.tutor-q {
  color: #7a4a1d;
}
.tutor-tag {
  display: inline-block;
  font-weight: 700;
  color: #e8873a;
  margin-right: calc(var(--s) * 6px);
  font-size: calc(var(--s) * 11px);
  text-transform: uppercase;
  letter-spacing: 0.03em;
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