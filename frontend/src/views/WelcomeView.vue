<script setup lang="ts">
import { useRouter } from 'vue-router'
import { onMounted, ref } from 'vue'

const router = useRouter()
const isLoaded = ref(false)
const showInstallPrompt = ref(false)
let deferredPrompt = null

function enterSystem() {
  router.push('/login')
}

function installApp() {
  if (deferredPrompt) {
    try {
      deferredPrompt.prompt()
      deferredPrompt.userChoice.then((choiceResult) => {
        if (choiceResult.outcome === 'accepted') {
          console.log('用户接受了安装提示')
          // 可以在这里添加安装成功的反馈
        } else {
          console.log('用户拒绝了安装提示')
        }
        deferredPrompt = null
        showInstallPrompt.value = false
      })
    } catch (error) {
      console.error('安装提示失败:', error)
      // 可以在这里添加错误反馈
      showInstallPrompt.value = false
    }
  }
}

function dismissInstallPrompt() {
  showInstallPrompt.value = false
  localStorage.setItem('dismissedInstallPrompt', 'true')
}

onMounted(() => {
  // 立即显示内容，减少延迟
  isLoaded.value = true
  
  // 检查用户是否之前已拒绝安装提示
  if (!localStorage.getItem('dismissedInstallPrompt')) {
    // 监听PWA安装事件
    window.addEventListener('beforeinstallprompt', (e) => {
      e.preventDefault()
      deferredPrompt = e
      // 延迟显示安装提示，例如在用户停留30秒后
      setTimeout(() => {
        showInstallPrompt.value = true
      }, 30000)
    })
  }
})
</script>

<template>
  <div class="welcome-container" aria-label="欢迎页面">
    <div class="welcome-page">
      <div class="welcome-content" :class="{ 'loaded': isLoaded }" role="main" aria-labelledby="welcome-title">
        <div class="welcome-header">
          <div class="welcome-logo" aria-hidden="true">
            <!-- 经典风格骰子 -->
            <div class="dice classic-dice">
              <div class="dice-face front">
                <div class="dot center"></div>
              </div>
              <div class="dice-face back">
                <div class="dot top-left"></div>
                <div class="dot top-right"></div>
                <div class="dot center"></div>
                <div class="dot bottom-left"></div>
                <div class="dot bottom-right"></div>
              </div>
              <div class="dice-face right">
                <div class="dot top-left"></div>
                <div class="dot bottom-right"></div>
              </div>
              <div class="dice-face left">
                <div class="dot top-left"></div>
                <div class="dot center"></div>
                <div class="dot bottom-right"></div>
              </div>
              <div class="dice-face top">
                <div class="dot top-left"></div>
                <div class="dot top-right"></div>
                <div class="dot bottom-left"></div>
                <div class="dot bottom-right"></div>
              </div>
              <div class="dice-face bottom">
                <div class="dot top-right"></div>
                <div class="dot bottom-left"></div>
              </div>
            </div>
          </div>
          <h1 class="welcome-title" id="welcome-title">天行量化</h1>
          <p class="welcome-subtitle" aria-describedby="welcome-title">欢迎使用天行量化交易系统</p>
          <p class="welcome-tagline" aria-describedby="welcome-title">智能量化，精准交易</p>
        </div>
        <button class="enter-button" @click="enterSystem" aria-label="进入系统" tabindex="0">
          进入系统
        </button>
      </div>
      
      <!-- 安装提示弹出框 -->
      <div v-if="showInstallPrompt" class="install-prompt" :class="{ 'loaded': showInstallPrompt }">
        <div class="install-content">
          <div class="install-icon">
            <div class="app-icon">
              <div class="dice-face front">
                <div class="dot center"></div>
              </div>
              <div class="dice-face back">
                <div class="dot top-left"></div>
                <div class="dot top-right"></div>
                <div class="dot center"></div>
                <div class="dot bottom-left"></div>
                <div class="dot bottom-right"></div>
              </div>
              <div class="dice-face right">
                <div class="dot top-left"></div>
                <div class="dot bottom-right"></div>
              </div>
              <div class="dice-face left">
                <div class="dot top-left"></div>
                <div class="dot center"></div>
                <div class="dot bottom-right"></div>
              </div>
              <div class="dice-face top">
                <div class="dot top-left"></div>
                <div class="dot top-right"></div>
                <div class="dot bottom-left"></div>
                <div class="dot bottom-right"></div>
              </div>
              <div class="dice-face bottom">
                <div class="dot top-right"></div>
                <div class="dot bottom-left"></div>
              </div>
            </div>
          </div>
          <h3 class="install-title">安装天行量化</h3>
          <p class="install-description">将应用安装到桌面或主屏幕，获得更稳定的交易通知和更佳的使用体验。</p>
          <div class="install-buttons">
            <button class="install-button" @click="installApp" aria-label="立即安装" tabindex="0">
              立即安装
            </button>
            <button class="dismiss-button" @click="dismissInstallPrompt" aria-label="以后再说" tabindex="0">
              以后再说
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 欢迎容器 */
.welcome-container {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: #ffffff;
  z-index: 9999;
  overflow: hidden;
}

/* 欢迎页面 */
.welcome-page {
  height: 100%;
  background: #f8fafc;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  overflow: hidden;
  position: relative;
  box-sizing: border-box;
  padding: 0 24px;
  margin: 0;
}

.welcome-content {
  width: 100%;
  max-width: 360px;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 32px 24px;
  box-sizing: border-box;
  background: #ffffff;
  border-radius: 20px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.05);
  text-align: center;
  position: relative;
  z-index: 1;
}

.welcome-header {
  text-align: center;
  margin-bottom: 32px;
  width: 100%;
}

.welcome-logo {
  margin-bottom: 24px;
  display: flex;
  justify-content: center;
  align-items: center;
  perspective: 1000px;
}

/* 骰子通用样式 */
.dice {
  width: 64px;
  height: 64px;
  position: relative;
  transform-style: preserve-3d;
  animation: roll 4s ease-in-out infinite;
}

.dice-face {
  position: absolute;
  width: 64px;
  height: 64px;
  border-radius: 12px;
  display: flex;
  justify-content: center;
  align-items: center;
  background-color: white;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  border: 1px solid #ddd;
}

.dot {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background-color: #333;
  position: absolute;
}

/* 骰子面位置 */
.front { transform: rotateY(0deg) translateZ(32px); }
.back { transform: rotateY(180deg) translateZ(32px); }
.right { transform: rotateY(90deg) translateZ(32px); }
.left { transform: rotateY(-90deg) translateZ(32px); }
.top { transform: rotateX(90deg) translateZ(32px); }
.bottom { transform: rotateX(-90deg) translateZ(32px); }

/* 点数位置 */
.center { top: 50%; left: 50%; transform: translate(-50%, -50%); }
.top-left { top: 25%; left: 25%; }
.top-right { top: 25%; right: 25%; }
.bottom-left { bottom: 25%; left: 25%; }
.bottom-right { bottom: 25%; right: 25%; }

/* 经典风格骰子 - 温润如玉效果 */
.classic-dice .dice-face {
  background: linear-gradient(145deg, #f8f9fa, #e9ecef);
  border: 1px solid #dee2e6;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.8);
  transition: all 0.3s ease;
}

.classic-dice .dice-face:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.12), inset 0 1px 0 rgba(255, 255, 255, 0.9);
}

.classic-dice .dot {
  background: linear-gradient(145deg, #343a40, #212529);
  box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.3);
  transition: all 0.3s ease;
}

.classic-dice .dot:hover {
  transform: scale(1.1);
}

/* 经典风格骰子 - 1点和4点为红色 */
.classic-dice .front .dot,
.classic-dice .top .dot {
  background: linear-gradient(145deg, #e53e3e, #c53030);
  box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.3);
}

/* 骰子滚动动画 - 温润如玉效果 */
@keyframes roll {
  0%, 100% { transform: rotateX(0deg) rotateY(0deg) scale(1); }
  25% { transform: rotateX(180deg) rotateY(90deg) scale(1.02); }
  50% { transform: rotateX(360deg) rotateY(180deg) scale(1); }
  75% { transform: rotateX(180deg) rotateY(270deg) scale(1.02); }
}

/* 骰子悬停效果 */
.dice:hover {
  animation-duration: 2s;
  animation-timing-function: ease-in-out;
  transform: scale(1.05);
  transition: transform 0.3s ease;
}

/* 响应式调整 */
@media screen and (max-width: 390px) {
  .dice {
    width: 56px;
    height: 56px;
  }
  
  .dice-face {
    width: 56px;
    height: 56px;
    border-radius: 10px;
  }
  
  .front { transform: rotateY(0deg) translateZ(28px); }
  .back { transform: rotateY(180deg) translateZ(28px); }
  .right { transform: rotateY(90deg) translateZ(28px); }
  .left { transform: rotateY(-90deg) translateZ(28px); }
  .top { transform: rotateX(90deg) translateZ(28px); }
  .bottom { transform: rotateX(-90deg) translateZ(28px); }
  
  .dot {
    width: 10px;
    height: 10px;
  }
  
  /* 点数位置调整 */
  .top-left { top: 25%; left: 25%; }
  .top-right { top: 25%; right: 25%; }
  .bottom-left { bottom: 25%; left: 25%; }
  .bottom-right { bottom: 25%; right: 25%; }
}

.welcome-title {
  font-size: 28px;
  font-weight: 700;
  background: linear-gradient(145deg, #1e3a8a, #2563eb);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  margin-bottom: 8px;
}

.welcome-subtitle {
  color: #64748b;
  font-weight: 400;
  font-size: 14px;
  margin: 0 0 8px 0;
  line-height: 1.4;
}

.welcome-tagline {
  color: #2563eb;
  font-weight: 500;
  font-size: 14px;
  margin: 0;
  line-height: 1.4;
}

.enter-button {
  background: var(--color-primary);
  color: white;
  padding: 16px 24px;
  border-radius: 16px;
  text-align: center;
  font-weight: 600;
  font-size: 16px;
  width: 100%;
  border: none;
  cursor: pointer;
  box-shadow: 0 4px 12px -4px rgba(37, 99, 235, 0.4);
  transition: all 0.15s ease;
  -webkit-tap-highlight-color: transparent;
  line-height: 1.5;
  min-height: 48px;
  display: flex;
  justify-content: center;
  align-items: center;
}

.enter-button:active {
  transform: scale(0.97);
  box-shadow: 0 4px 12px -6px var(--color-primary);
}

.enter-button:focus {
  outline: 2px solid rgba(37, 99, 235, 0.5);
  outline-offset: 2px;
}

/* 动画效果 */
.welcome-content {
  opacity: 0;
  transform: translateY(20px);
  transition: all 0.6s ease-out;
}

.welcome-content.loaded {
  opacity: 1;
  transform: translateY(0);
}

.welcome-title {
  animation: fadeInUp 0.8s ease-out 0.2s both;
}

.welcome-subtitle {
  animation: fadeInUp 0.8s ease-out 0.4s both;
}

.welcome-tagline {
  animation: fadeInUp 0.8s ease-out 0.5s both;
}

.enter-button {
  animation: fadeInUp 0.8s ease-out 0.6s both;
}

@keyframes fadeInUp {
  from {
    opacity: 0;
    transform: translateY(20px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

/* Safari specific styles */
@media screen and (-webkit-min-device-pixel-ratio: 0) {
  /* Improve button tap area */
  .enter-button {
    -webkit-tap-highlight-color: transparent;
  }
  
  /* Improve text rendering */
  .welcome-title {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .welcome-page {
    padding: 0 20px;
  }
  
  .welcome-content {
    padding: 28px 20px;
  }
  
  .welcome-header {
    margin-bottom: 28px;
  }
  
  .welcome-title {
    font-size: 24px;
  }
  
  .enter-button {
    padding: 11px 22px;
    font-size: 15px;
  }
}

/* 安装提示弹出框 */
.install-prompt {
  width: 100%;
  max-width: 360px;
  margin-top: 20px;
  opacity: 0;
  transform: translateY(20px);
  transition: all 0.6s ease-out;
}

.install-prompt.loaded {
  opacity: 1;
  transform: translateY(0);
}

.install-content {
  padding: 24px;
  box-sizing: border-box;
  background: #ffffff;
  border-radius: 20px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.05);
  text-align: center;
  position: relative;
  z-index: 1;
}

.install-icon {
  margin-bottom: 16px;
  display: flex;
  justify-content: center;
  align-items: center;
  perspective: 1000px;
}

.app-icon {
  width: 48px;
  height: 48px;
  position: relative;
  transform-style: preserve-3d;
  animation: roll 4s ease-in-out infinite;
  transition: all 0.3s ease;
}

.app-icon .dice-face {
  position: absolute;
  width: 48px;
  height: 48px;
  border-radius: 8px;
  display: flex;
  justify-content: center;
  align-items: center;
  background: linear-gradient(145deg, #f8f9fa, #e9ecef);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  border: 1px solid #ddd;
}

.app-icon .dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background-color: #333;
  position: absolute;
}

.app-icon .front { transform: rotateY(0deg) translateZ(24px); }
.app-icon .back { transform: rotateY(180deg) translateZ(24px); }
.app-icon .right { transform: rotateY(90deg) translateZ(24px); }
.app-icon .left { transform: rotateY(-90deg) translateZ(24px); }
.app-icon .top { transform: rotateX(90deg) translateZ(24px); }
.app-icon .bottom { transform: rotateX(-90deg) translateZ(24px); }

.app-icon .center { top: 50%; left: 50%; transform: translate(-50%, -50%); }
.app-icon .top-left { top: 25%; left: 25%; }
.app-icon .top-right { top: 25%; right: 25%; }
.app-icon .bottom-left { bottom: 25%; left: 25%; }
.app-icon .bottom-right { bottom: 25%; right: 25%; }

.app-icon .front .dot,
.app-icon .top .dot {
  background: linear-gradient(145deg, #e53e3e, #c53030);
  box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.3);
}

.install-title {
  font-size: 18px;
  font-weight: 600;
  color: #1e293b;
  margin-bottom: 8px;
}

.install-description {
  color: #64748b;
  font-weight: 400;
  font-size: 14px;
  margin: 0 0 24px 0;
  line-height: 1.4;
}

.install-buttons {
  display: flex;
  gap: 12px;
  justify-content: center;
}

.install-button {
  background: var(--color-primary);
  color: white;
  padding: 16px 24px;
  border-radius: 16px;
  text-align: center;
  font-weight: 600;
  font-size: 16px;
  border: none;
  cursor: pointer;
  box-shadow: 0 4px 12px -4px rgba(37, 99, 235, 0.4);
  transition: all 0.15s ease;
  -webkit-tap-highlight-color: transparent;
  line-height: 1.5;
  min-height: 48px;
  display: flex;
  justify-content: center;
  align-items: center;
  flex: 1;
}

.install-button:active {
  transform: scale(0.97);
  box-shadow: 0 4px 12px -6px var(--color-primary);
}

.install-button:focus {
  outline: 2px solid rgba(37, 99, 235, 0.5);
  outline-offset: 2px;
}

.dismiss-button {
  background: #f1f5f9;
  color: #64748b;
  padding: 16px 24px;
  border-radius: 16px;
  text-align: center;
  font-weight: 500;
  font-size: 16px;
  border: none;
  cursor: pointer;
  transition: all 0.15s ease;
  -webkit-tap-highlight-color: transparent;
  line-height: 1.5;
  min-height: 48px;
  display: flex;
  justify-content: center;
  align-items: center;
  flex: 1;
}

.dismiss-button:active {
  transform: scale(0.97);
  background: #e2e8f0;
}

.dismiss-button:focus {
  outline: 2px solid rgba(100, 116, 139, 0.5);
  outline-offset: 2px;
}

/* 响应式调整 - 安装提示 */
@media screen and (max-width: 390px) {
  .install-content {
    padding: 20px;
  }
  
  .install-buttons {
    flex-direction: column;
  }
  
  .install-button,
  .dismiss-button {
    padding: 11px 22px;
    font-size: 15px;
  }
}
</style>