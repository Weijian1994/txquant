<script setup lang="ts">
import { ref, watch, computed } from 'vue'
import { showToast } from 'vant'

const props = defineProps<{
  show: boolean
  title?: string
}>()
const emit = defineEmits<{
  (e: 'confirm', password: string): void
  (e: 'cancel'): void
}>()

const password = ref('')
const showPassword = ref(false)

const showModel = computed({
  get: () => props.show,
  set: (v) => { if (!v) emit('cancel') }
})

watch(() => props.show, (v) => {
  if (v) {
    password.value = ''
    showPassword.value = false
  }
})

function submit() {
  if (!password.value.trim()) {
    showToast('密码错误')
    return
  }
  emit('confirm', password.value)
  password.value = ''
}

function cancel() {
  emit('cancel')
  password.value = ''
}
</script>

<template>
  <van-popup
    v-model:show="showModel"
    position="bottom"
    round
    teleport="body"
    :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }"
    @click-overlay="cancel"
  >
    <div class="dialog">
      <div class="title">{{ title || '输入密码' }}</div>
      <div class="password-wrapper">
        <input
          v-model="password"
          :type="showPassword ? 'text' : 'password'"
          class="modal-input"
          placeholder="登录密码"
        />
        <span class="eye-icon" @click="showPassword = !showPassword">{{ showPassword ? '👁️‍🗨️' : '👁️' }}</span>
      </div>
      <div class="modal-buttons">
        <button class="modal-btn cancel" @click="cancel">取消</button>
        <button class="modal-btn confirm" @click="submit">确认</button>
      </div>
    </div>
  </van-popup>
</template>

<style scoped>
.dialog {
  padding: 24px;
  background: #ffffff;
}
.title {
  font-size: 20px;
  font-weight: 600;
  margin-bottom: 20px;
  color: #0f172a;
}
.password-wrapper {
  position: relative;
}

.eye-icon {
  position: absolute;
  right: 16px;
  top: 50%;
  transform: translateY(-50%);
  font-size: 20px;
  color: #64748b;
  cursor: pointer;
}
.modal-buttons {
  display: flex;
  gap: 12px;
  margin-top: 24px;
}
.modal-btn {
  flex: 1;
  padding: 14px;
  border-radius: 30px;
  font-size: 16px;
  font-weight: 600;
  border: none;
  cursor: pointer;
  text-align: center;
}
.modal-btn.cancel {
  background: #f1f5f9;
  color: #0f172a;
}
.modal-btn.confirm {
  background: #2563eb;
  color: white;
}

/* 覆盖 van-popup 圆角为 28px，与原型一致 */
:deep(.van-popup) {
  border-radius: 28px 28px 0 0;
}
</style>
