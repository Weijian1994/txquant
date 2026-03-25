<script setup lang="ts">
import { ref, onMounted } from 'vue'

const showGuide = ref(false)

onMounted(() => {
  // 检查是否是iOS设备
  const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent) && !window.MSStream
  
  // 检查是否已经添加到主屏幕 (适配 iOS 和 Android)
  const isStandalone = window.matchMedia('(display-mode: standalone)').matches || (window.navigator as any).standalone
  
  // 检查是否已经在展示中
  if (isStandalone) {
    return
  }
  
  // 检查是否已经在展示过引导
  const hasShownGuide = localStorage.getItem('addToHomeScreenShown')
  
  // 检查是否是Safari浏览器（iOS上唯一支持 PWA 的浏览器环境）
  const isSafari = /^((?!chrome|android|CriOS|FxiOS|EdgiOS).)*safari/i.test(navigator.userAgent)
  
  // 检查是否在微信或其他 WebView 中（这些环境不支持 PWA 安装）
  const isWebView = /MicroMessenger|QQ|Alipay/i.test(navigator.userAgent)
  
  // 只有在iOS设备上，且是Safari环境，且未添加到主屏幕，且未在WebView中，且未显示过引导时才显示
  if (isIOS && isSafari && !isWebView && !isStandalone && !hasShownGuide) {
    // 延迟显示，让用户先看到首页内容
    setTimeout(() => {
      showGuide.value = true
    }, 5000)
  }
})

function closeGuide() {
  showGuide.value = false
  // 标记引导已显示
  localStorage.setItem('addToHomeScreenShown', 'true')
}
</script>

<template>
  <div v-if="showGuide" class="add-to-home-screen-guide">
    <div class="guide-content">
      <div class="guide-icon">📱</div>
      <h3>将「天行量化」添加到主屏幕</h3>
      <p>为了及时接收交易通知和获得最佳使用体验，请将应用添加到主屏幕。</p>
      <div class="guide-steps">
        <div class="step">
          <span class="step-number">1</span>
          <div class="step-content">
            <span class="step-text">点击底部的分享按钮</span>
            <span class="step-hint">📤</span>
          </div>
        </div>
        <div class="step">
          <span class="step-number">2</span>
          <div class="step-content">
            <span class="step-text">滑动找到并选择「添加到主屏幕」</span>
            <span class="step-hint">➕</span>
          </div>
        </div>
        <div class="step">
          <span class="step-number">3</span>
          <div class="step-content">
            <span class="step-text">点击右上角「添加」完成</span>
            <span class="step-hint">✅</span>
          </div>
        </div>
      </div>
      <div class="benefits">
        <div class="benefit-item">
          <span class="benefit-icon">🔔</span>
          <span class="benefit-text">接收推送通知</span>
        </div>
        <div class="benefit-item">
          <span class="benefit-icon">⚡</span>
          <span class="benefit-text">启动速度更快</span>
        </div>
        <div class="benefit-item">
          <span class="benefit-icon">📱</span>
          <span class="benefit-text">像原生应用一样使用</span>
        </div>
      </div>
      <button class="close-button" @click="closeGuide">我知道了</button>
    </div>
  </div>
</template>

<style scoped>
.add-to-home-screen-guide {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.85);
  z-index: 9999;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
}

.guide-content {
  background: white;
  border-radius: 20px;
  padding: 30px;
  max-width: 400px;
  width: 100%;
  text-align: center;
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.4);
  animation: slideIn 0.3s ease-out;
}

@keyframes slideIn {
  from {
    transform: translateY(50px);
    opacity: 0;
  }
  to {
    transform: translateY(0);
    opacity: 1;
  }
}

.guide-icon {
  font-size: 60px;
  margin-bottom: 20px;
  animation: bounce 1s ease-in-out infinite;
}

@keyframes bounce {
  0%, 20%, 50%, 80%, 100% {
    transform: translateY(0);
  }
  40% {
    transform: translateY(-10px);
  }
  60% {
    transform: translateY(-5px);
  }
}

h3 {
  font-size: 22px;
  font-weight: 700;
  margin-bottom: 16px;
  color: #1e3a8a;
  background: linear-gradient(145deg, #2563eb, #1d4ed8);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

p {
  font-size: 16px;
  color: #64748b;
  margin-bottom: 24px;
  line-height: 1.5;
}

.guide-steps {
  margin-bottom: 24px;
  text-align: left;
}

.step {
  display: flex;
  align-items: flex-start;
  margin-bottom: 16px;
  padding: 12px;
  background: #f8fafc;
  border-radius: 12px;
  transition: all 0.2s;
}

.step:hover {
  background: #f1f5f9;
  transform: translateX(4px);
}

.step-number {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: linear-gradient(145deg, #2563eb, #1d4ed8);
  color: white;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  font-weight: 600;
  margin-right: 12px;
  flex-shrink: 0;
  box-shadow: 0 2px 8px rgba(37, 99, 235, 0.3);
}

.step-content {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.step-text {
  font-size: 14px;
  color: #334155;
  line-height: 1.4;
  flex: 1;
}

.step-hint {
  font-size: 18px;
  margin-left: 12px;
}

.benefits {
  display: flex;
  justify-content: space-around;
  margin-bottom: 24px;
  padding: 16px;
  background: #f8fafc;
  border-radius: 12px;
}

.benefit-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.benefit-icon {
  font-size: 24px;
  margin-bottom: 4px;
}

.benefit-text {
  font-size: 12px;
  color: #64748b;
  text-align: center;
}

.close-button {
  background: linear-gradient(145deg, #2563eb, #1d4ed8);
  color: white;
  border: none;
  padding: 14px 24px;
  border-radius: 28px;
  font-size: 16px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
  width: 100%;
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.3);
}

.close-button:hover {
  background: linear-gradient(145deg, #1d4ed8, #1e40af);
  transform: translateY(-2px);
  box-shadow: 0 6px 16px rgba(37, 99, 235, 0.4);
}

.close-button:active {
  transform: scale(0.98);
  box-shadow: 0 2px 8px rgba(37, 99, 235, 0.3);
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .guide-content {
    padding: 24px;
    margin: 0 16px;
  }
  
  .guide-icon {
    font-size: 50px;
    margin-bottom: 16px;
  }
  
  h3 {
    font-size: 20px;
  }
  
  p {
    font-size: 15px;
  }
  
  .step {
    padding: 10px;
  }
  
  .step-text {
    font-size: 13px;
  }
  
  .close-button {
    padding: 12px 20px;
    font-size: 15px;
  }
  
  .benefits {
    padding: 12px;
  }
  
  .benefit-icon {
    font-size: 20px;
  }
  
  .benefit-text {
    font-size: 11px;
  }
}
</style>