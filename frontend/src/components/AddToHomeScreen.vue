<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'

const showGuide = ref(false)
const hasTriggered = ref(false)
let nativePromptSupported = false

// 监听原生安装事件
function handleBeforeInstallPrompt(e: Event) {
  nativePromptSupported = true
  showGuide.value = false
}

// 检查是否应该显示引导
function shouldShowGuide(): boolean {
  // 检查是否是iOS设备
  const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent) && !(window as any).MSStream
  
  // 检查是否已经添加到主屏幕
  const isStandalone = window.matchMedia('(display-mode: standalone)').matches || 
                       (window.navigator as any).standalone
  
  // 检查是否已经显示过引导
  const hasShownGuide = localStorage.getItem('addToHomeScreenShown')
  
  // 检查是否是Safari浏览器（iOS）
  const isSafari = /^((?!chrome|android|CriOS|FxiOS|EdgiOS).)*safari/i.test(navigator.userAgent)
  
  // 检查是否在微信或其他WebView中
  const isWebView = /MicroMessenger|QQ|Alipay/i.test(navigator.userAgent)
  
  return isIOS && isSafari && !isWebView && !isStandalone && !hasShownGuide && !nativePromptSupported
}

// 显示引导
function triggerGuide() {
  if (shouldShowGuide() && !hasTriggered.value) {
    hasTriggered.value = true
    showGuide.value = true
    // 禁止背景滚动
    document.body.style.overflow = 'hidden'
  }
}

// 关闭引导
function closeGuide() {
  showGuide.value = false
  localStorage.setItem('addToHomeScreenShown', 'true')
  // 恢复背景滚动
  document.body.style.overflow = ''
}

// 点击遮罩关闭
function handleOverlayClick(e: MouseEvent) {
  if (e.target === e.currentTarget) {
    closeGuide()
  }
}

onMounted(() => {
  window.addEventListener('beforeinstallprompt', handleBeforeInstallPrompt)
  
  // 延迟3秒显示，给用户时间浏览页面
  const timer = setTimeout(() => {
    triggerGuide()
  }, 3000)
  
  onUnmounted(() => {
    clearTimeout(timer)
  })
})

onUnmounted(() => {
  window.removeEventListener('beforeinstallprompt', handleBeforeInstallPrompt)
})
</script>

<template>
  <transition name="fade">
    <div v-if="showGuide" class="add-to-home-screen-overlay" @click="handleOverlayClick">
      <transition name="slide-up">
        <div v-if="showGuide" class="add-to-home-screen-guide">
          <button class="close-icon" @click="closeGuide">✕</button>
          <div class="guide-content">
            <div class="guide-icon">📱</div>
            <div class="guide-text">
              <h3>添加到主屏幕</h3>
              <p>获得更稳定的交易通知和更佳的使用体验</p>
            </div>
            <div class="guide-steps">
              <div class="step">
                <span class="step-num">1</span>
                <span class="step-text">点击底部分享按钮 📤</span>
              </div>
              <div class="step">
                <span class="step-num">2</span>
                <span class="step-text">选择"添加到主屏幕"</span>
              </div>
            </div>
            <button class="confirm-button" @click="closeGuide">我知道了</button>
          </div>
        </div>
      </transition>
    </div>
  </transition>
</template>

<style scoped>
/* 遮罩层 */
.add-to-home-screen-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  z-index: 9999;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  backdrop-filter: blur(4px);
  -webkit-backdrop-filter: blur(4px);
}

/* 引导卡片 */
.add-to-home-screen-guide {
  background: var(--color-bg-white);
  border-radius: var(--radius-lg) var(--radius-lg) 0 0;
  padding: var(--space-lg);
  width: 100%;
  max-width: 390px;
  position: relative;
  box-shadow: 0 -4px 20px rgba(0, 0, 0, 0.1);
}

/* 关闭按钮 */
.close-icon {
  position: absolute;
  top: var(--space-md);
  right: var(--space-md);
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: none;
  background: var(--color-bg-light);
  color: var(--color-text-light);
  font-size: 16px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all var(--transition-fast);
  z-index: 1;
}

.close-icon:hover {
  background: var(--color-border);
  color: var(--color-text);
}

.close-icon:active {
  transform: scale(0.95);
}

/* 内容区域 */
.guide-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
}

/* 图标 */
.guide-icon {
  font-size: 48px;
  margin-bottom: var(--space-md);
}

/* 标题 */
.guide-text h3 {
  margin: 0 0 var(--space-sm) 0;
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

/* 描述 */
.guide-text p {
  margin: 0 0 var(--space-lg) 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
  line-height: 1.5;
}

/* 步骤 */
.guide-steps {
  width: 100%;
  margin-bottom: var(--space-lg);
}

.step {
  display: flex;
  align-items: center;
  padding: var(--space-sm) var(--space-md);
  background: var(--color-bg-light);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-sm);
}

.step:last-child {
  margin-bottom: 0;
}

.step-num {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--color-primary);
  color: white;
  font-size: 12px;
  font-weight: var(--font-weight-semibold);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: var(--space-sm);
  flex-shrink: 0;
}

.step-text {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

/* 确认按钮 */
.confirm-button {
  width: 100%;
  background: var(--color-primary);
  color: white;
  border: none;
  padding: 14px var(--space-lg);
  border-radius: var(--radius-btn);
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
  cursor: pointer;
  transition: all var(--transition-fast);
}

.confirm-button:hover {
  background: var(--color-primary-dark);
}

.confirm-button:active {
  transform: scale(0.98);
}

/* 过渡动画 */
.fade-enter-active,
.fade-leave-active {
  transition: opacity var(--transition-normal);
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.slide-up-enter-active,
.slide-up-leave-active {
  transition: transform var(--transition-slow);
}

.slide-up-enter-from,
.slide-up-leave-to {
  transform: translateY(100%);
}

/* 响应式 */
@media screen and (max-width: 390px) {
  .add-to-home-screen-guide {
    padding: var(--space-md);
  }
  
  .guide-icon {
    font-size: 40px;
  }
  
  .guide-text h3 {
    font-size: var(--font-size-md);
  }
  
  .guide-text p {
    font-size: var(--font-size-xs);
  }
  
  .step-text {
    font-size: var(--font-size-xs);
  }
  
  .confirm-button {
    padding: 12px var(--space-lg);
    font-size: var(--font-size-sm);
  }
}
</style>
