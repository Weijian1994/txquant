<script setup lang="ts">
import { ref, watch, computed, inject } from 'vue'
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
const modal = inject('modal')

const showModel = computed({
  get: () => props.show,
  set: (v) => { 
    if (!v) {
      emit('cancel')
      modal?.hide()
    }
  }
})

watch(() => props.show, (v) => {
  if (v) {
    password.value = ''
    showPassword.value = false
    modal?.show()
  } else {
    modal?.hide()
  }
})

function submit() {
  if (!password.value.trim()) {
    showToast('密码错误')
    return
  }
  emit('confirm', password.value)
  password.value = ''
  modal?.hide()
}

function cancel() {
  emit('cancel')
  password.value = ''
  modal?.hide()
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
    :lock-scroll="true"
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
        <span class="eye-icon" @click="showPassword = !showPassword">{{ showPassword ? '🔓' : '🔒' }}</span>
      </div>
      <div class="modal-buttons">
        <button class="modal-btn cancel" @click="cancel">取消</button>
        <button class="modal-btn confirm" @click="submit">确认</button>
      </div>
    </div>
  </van-popup>
</template>

<style scoped>
/* 对话框 */
.dialog {
  padding: 28px 24px 60px;
  background: var(--color-bg-white);
  max-height: 85vh;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  box-sizing: border-box;
  /* 添加底部安全区域 */
  padding-bottom: calc(48px + env(safe-area-inset-bottom, 24px));
}

/* 标题 */
.title {
  font-size: 22px;
  font-weight: 700;
  margin-bottom: 24px;
  color: var(--color-text);
  text-align: center;
  letter-spacing: -0.3px;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

/* 密码包装器 */
.password-wrapper {
  position: relative;
  margin-bottom: 8px;
}

/* 眼睛图标 */
.eye-icon {
    position: absolute;
    right: 14px;
    top: 50%;
    transform: translateY(-50%);
    font-size: 18px;
    color: var(--color-text-light);
    cursor: pointer;
    -webkit-tap-highlight-color: transparent;
    transition: color var(--transition-normal);
  }

.eye-icon:active {
  color: var(--color-text);
}

/* 覆盖 van-popup 样式 */
:deep(.van-popup) {
  border-radius: 28px 28px 0 0;
  z-index: 2000;
}

/* Safari specific styles */
@media screen and (-webkit-min-device-pixel-ratio: 0) {
  /* Fix input fields on Safari */
  input[type="password"],
  input[type="text"] {
    -webkit-appearance: none;
  }
  
  /* Improve button tap area */
  .modal-btn,
  .eye-icon {
    -webkit-tap-highlight-color: transparent;
  }
  
  /* Improve scroll performance */
  .dialog {
    -webkit-overflow-scrolling: touch;
  }
  
  /* Improve text rendering */
  .title {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .dialog {
    padding: 24px 20px 48px;
    padding-bottom: calc(24px + env(safe-area-inset-bottom, 24px));
  }
  
  .title {
    font-size: 20px;
    margin-bottom: 20px;
  }
  
  .modal-input {
    padding: 14px 16px;
  }
  
  .eye-icon {
    right: 16px;
    font-size: 18px;
  }
  
  .modal-buttons {
    margin-top: 24px;
    gap: 12px;
  }
  
  .modal-btn {
    padding: 14px;
    font-size: 15px;
  }
}
</style>
