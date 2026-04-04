<script setup lang="ts">
import { ref, watch, computed, inject, onMounted, onUnmounted, nextTick } from 'vue'
import { showToast } from 'vant'
import { useKeyboard } from '../composables/useKeyboard'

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
const { isKeyboardActive, keyboardHeight, isLandscape, collectInputElements } = useKeyboard()

const showModel = computed({
  get: () => props.show,
  set: (v) => { 
    if (!v) {
      emit('cancel')
      modal?.hide()
    }
  }
})

// 计算弹出框的样式
const popupStyle = computed(() => {
  if (isKeyboardActive.value) {
    // 键盘弹出时，调整弹出框的底部位置
    return {
      transform: `translateY(-${keyboardHeight.value}px)`
    }
  }
  return {
    transform: 'translateY(0)'
  }
})

// 计算对话框的样式
const dialogStyle = computed(() => {
  const style: Record<string, string> = {}
  
  if (isKeyboardActive.value) {
    // 键盘弹出时，调整对话框的最大高度和内边距
    // iPhone13横屏模式下键盘占用更多空间，需要更小的maxHeight
    style.maxHeight = isLandscape.value ? '50vh' : '70vh'
    style.paddingBottom = isLandscape.value ? '16px' : '24px'
  } else {
    // 键盘收起时，恢复默认样式
    style.maxHeight = isLandscape.value ? '75vh' : '85vh'
    style.paddingBottom = '48px'
  }
  
  return style
})

watch(() => props.show, (v) => {
  if (v) {
    password.value = ''
    showPassword.value = false
    modal?.show()
    // 延迟聚焦，确保弹窗已完全显示
    setTimeout(() => {
      const input = document.querySelector('.modal-input')
      input?.focus()
    }, 300)
  } else {
    modal?.hide()
  }
})

// 监听键盘状态变化，确保输入框在可视区域内
watch(isKeyboardActive, (value) => {
  if (value) {
    nextTick(() => {
      const input = document.querySelector('.modal-input')
      if (input) {
        input.focus()
      }
    })
  }
})

function submit() {
  if (!password.value.trim()) {
    showToast('请输入密码')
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

onMounted(() => {
  // 收集输入框元素，以便监听聚焦事件
  nextTick(() => {
    const dialogElement = document.querySelector('.password-confirm-dialog')
    if (dialogElement) {
      collectInputElements(dialogElement as HTMLElement)
    }
  })
})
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
    :style="popupStyle"
  >
    <div class="dialog password-confirm-dialog" :style="dialogStyle">
      <div class="title">{{ title || '输入密码' }}</div>
      <div class="password-wrapper">
        <input
          v-model="password"
          :type="showPassword ? 'text' : 'password'"
          class="modal-input"
          placeholder="登录密码"
        />
        <span class="eye-icon" @click="showPassword = !showPassword">{{ showPassword ? '🙉' : '🙈' }}</span>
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
  padding: 28px 24px 48px;
  background: var(--color-bg-white);
  max-height: 85vh;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  box-sizing: border-box;
  animation: slideUp 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.dialog-leave {
  animation: slideDown 0.2s cubic-bezier(0.4, 0, 0.2, 1);
}

@keyframes slideUp {
  from {
    opacity: 0;
    transform: translateY(30px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes slideDown {
  from {
    opacity: 1;
    transform: translateY(0);
  }
  to {
    opacity: 0;
    transform: translateY(30px);
  }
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
  margin-bottom: 24px;
}

/* 输入框样式 */
.modal-input {
  width: 100%;
  height: 50px;
  padding: 0 16px;
  padding-right: 48px;
  border: 1px solid var(--color-border);
  border-radius: 12px;
  background: var(--color-bg-light);
  font-size: 16px !important;
  color: var(--color-text);
  box-sizing: border-box;
  -webkit-appearance: none;
  appearance: none;
}

.modal-input:focus {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.1);
  background: var(--color-bg-white);
  outline: none;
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
  }

.eye-icon:active {
  color: var(--color-text);
}

/* 按钮组 */
.modal-buttons {
  display: flex;
  gap: 12px;
  margin-top: 24px;
}

.modal-btn {
  flex: 1;
  padding: 14px;
  border: none;
  border-radius: 12px;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
}

.modal-btn.cancel {
  background: var(--color-bg-light);
  color: var(--color-text-light);
}

.modal-btn.confirm {
  background: var(--color-primary);
  color: white;
}

.modal-btn:active {
  transform: scale(0.98);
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

/* 横屏模式调整 */
@media screen and (orientation: landscape) {
  .dialog {
    max-height: 70vh;
  }
  
  .title {
    font-size: 20px;
    margin-bottom: 20px;
  }
  
  .modal-input {
    height: 44px;
  }
  
  .modal-buttons {
    margin-top: 20px;
  }
}
</style>
