<template>
  <Teleport to="body">
    <div v-if="open" class="modal-mask" @click.self="onCancel">
      <div class="modal" role="dialog" aria-modal="true">
        <h3>
          <span class="badge bad" v-if="danger">危险操作</span>
          <span class="badge info" v-else>请确认</span>
          <span style="margin-left:8px">{{ title }}</span>
        </h3>

        <div class="modal-body">
          <slot />

          <div v-if="requireText" class="field">
            <label>请输入 <code>{{ requireText }}</code> 以确认</label>
            <input
              ref="inputRef"
              v-model="typed"
              type="text"
              autocomplete="off"
              :placeholder="requireText"
              @keyup.enter="tryConfirm"
            />
          </div>
        </div>

        <div class="modal-foot">
          <button class="btn" @click="onCancel" :disabled="busy">取消</button>
          <button
            class="btn"
            :class="danger ? 'danger' : 'primary'"
            :disabled="!canConfirm || busy"
            @click="tryConfirm"
          >
            {{ busy ? '处理中…' : confirmLabel }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, default: '确认操作' },
  confirmLabel: { type: String, default: '确认' },
  requireText: { type: String, default: '' },
  danger: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(['confirm', 'cancel'])

const typed = ref('')
const inputRef = ref(null)

const canConfirm = computed(
  () => !props.requireText || typed.value.trim() === props.requireText,
)

watch(
  () => props.open,
  async (open) => {
    if (open) {
      typed.value = ''
      await nextTick()
      inputRef.value?.focus()
    }
  },
)

function tryConfirm() {
  if (!canConfirm.value || props.busy) return
  emit('confirm')
}

function onCancel() {
  if (props.busy) return
  emit('cancel')
}
</script>
