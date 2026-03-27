<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue';

const showInstallPrompt = ref(false);
let deferredPrompt: any = null;

// 监听beforeinstallprompt事件
function handleBeforeInstallPrompt(e: Event) {
  // 阻止Chrome 67及更早版本自动显示安装提示
  e.preventDefault();
  // 保存事件，以便稍后触发
  deferredPrompt = e;
  // 显示自定义安装提示
  showInstallPrompt.value = true;
}

// 处理安装按钮点击
async function handleInstall() {
  if (!deferredPrompt) return;
  
  // 显示安装提示
  deferredPrompt.prompt();
  
  // 等待用户响应
  const { outcome } = await deferredPrompt.userChoice;
  console.log(`用户选择: ${outcome}`);
  
  // 清除保存的事件
  deferredPrompt = null;
  // 隐藏安装提示
  showInstallPrompt.value = false;
  
  // 存储用户已看到安装提示
  localStorage.setItem('pwaInstallPromptShown', 'true');
}

// 处理关闭按钮点击
function handleClose() {
  showInstallPrompt.value = false;
  // 存储用户已看到安装提示
  localStorage.setItem('pwaInstallPromptShown', 'true');
}

onMounted(() => {
  // 检查是否已经在展示中
  const isStandalone = window.matchMedia('(display-mode: standalone)').matches || (window.navigator as any).standalone
  if (isStandalone) {
    return
  }

  // 检查用户是否已经看到过安装提示
  const hasSeenPrompt = localStorage.getItem('pwaInstallPromptShown');
  if (!hasSeenPrompt) {
    window.addEventListener('beforeinstallprompt', handleBeforeInstallPrompt);
  }
});

onUnmounted(() => {
  window.removeEventListener('beforeinstallprompt', handleBeforeInstallPrompt);
});
</script>

<template>
  <div v-if="showInstallPrompt" class="pwa-install-prompt">
    <div class="pwa-install-content">
      <div class="pwa-install-icon">📱</div>
      <div class="pwa-install-text">
        <h3>安装天行量化</h3>
        <p>将应用安装到桌面或主屏幕，获得更稳定的交易通知和更佳的使用体验。</p>
      </div>
      <div class="pwa-install-buttons">
        <button class="pwa-install-button" @click="handleInstall">立即安装</button>
        <button class="pwa-install-close" @click="handleClose">以后再说</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.pwa-install-prompt {
  position: fixed;
  bottom: 20px;
  left: 20px;
  right: 20px;
  background: white;
  border-radius: 16px;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.1);
  padding: 20px;
  z-index: 9999;
  animation: slideUp 0.3s ease-out;
}

@keyframes slideUp {
  from {
    transform: translateY(100%);
    opacity: 0;
  }
  to {
    transform: translateY(0);
    opacity: 1;
  }
}

.pwa-install-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
}

.pwa-install-icon {
  font-size: 48px;
}

.pwa-install-text {
  text-align: center;
  max-width: 300px;
}

.pwa-install-text h3 {
  margin: 0 0 8px 0;
  font-size: 18px;
  font-weight: 600;
  color: #0f172a;
}

.pwa-install-text p {
  margin: 0;
  font-size: 14px;
  color: #64748b;
  line-height: 1.4;
}

.pwa-install-buttons {
  display: flex;
  gap: 12px;
  width: 100%;
  margin-top: 8px;
}

.pwa-install-button {
  flex: 1;
  background: #2563eb;
  color: white;
  border: none;
  padding: 12px 24px;
  border-radius: 32px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s;
}

.pwa-install-button:hover {
  background: #1d4ed8;
}

.pwa-install-button:active {
  background: #1e40af;
  transform: scale(0.98);
}

.pwa-install-close {
  flex: 1;
  background: #f1f5f9;
  color: #334155;
  border: none;
  padding: 12px 24px;
  border-radius: 32px;
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.2s;
}

.pwa-install-close:hover {
  background: #e2e8f0;
}

.pwa-install-close:active {
  background: #cbd5e1;
  transform: scale(0.98);
}

/* 响应式设计 */
@media (max-width: 480px) {
  .pwa-install-prompt {
    bottom: 16px;
    left: 16px;
    right: 16px;
    padding: 16px;
  }
  
  .pwa-install-icon {
    font-size: 40px;
  }
  
  .pwa-install-text h3 {
    font-size: 16px;
  }
  
  .pwa-install-text p {
    font-size: 13px;
  }
  
  .pwa-install-buttons {
    gap: 8px;
  }
  
  .pwa-install-button,
  .pwa-install-close {
    padding: 10px 20px;
    font-size: 13px;
  }
}
</style>
