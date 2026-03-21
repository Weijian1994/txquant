<script setup lang="ts">
import { ref, onMounted } from 'vue'

const showGuide = ref(false)

onMounted(() => {
  // 检查是否是iOS设备
  const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent) && !window.MSStream
  
  // 检查是否已经添加到主屏幕
  const isStandalone = window.matchMedia('(display-mode: standalone)').matches
  
  // 检查是否已经显示过引导
  const hasShownGuide = localStorage.getItem('addToHomeScreenShown')
  
  // 只有在iOS设备上，且未添加到主屏幕，且未显示过引导时才显示
  if (isIOS && !isStandalone && !hasShownGuide) {
    showGuide.value = true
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
      <h3>将应用添加到主屏幕</h3>
      <p>为了接收推送通知和获得最佳体验，请将应用添加到主屏幕。</p>
      <div class="guide-steps">
        <div class="step">
          <span class="step-number">1</span>
          <span class="step-text">点击底部的分享按钮</span>
        </div>
        <div class="step">
          <span class="step-number">2</span>
          <span class="step-text">选择「添加到主屏幕」</span>
        </div>
        <div class="step">
          <span class="step-number">3</span>
          <span class="step-text">点击「添加」完成</span>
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
  background: rgba(0, 0, 0, 0.8);
  z-index: 9999;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.guide-content {
  background: white;
  border-radius: 20px;
  padding: 30px;
  max-width: 400px;
  width: 100%;
  text-align: center;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.3);
}

.guide-icon {
  font-size: 60px;
  margin-bottom: 20px;
}

h3 {
  font-size: 22px;
  font-weight: 700;
  margin-bottom: 16px;
  color: #1e3a8a;
}

p {
  font-size: 16px;
  color: #64748b;
  margin-bottom: 24px;
  line-height: 1.5;
}

.guide-steps {
  margin-bottom: 30px;
  text-align: left;
}

.step {
  display: flex;
  align-items: center;
  margin-bottom: 12px;
}

.step-number {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #2563eb;
  color: white;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  font-weight: 600;
  margin-right: 12px;
  flex-shrink: 0;
}

.step-text {
  font-size: 14px;
  color: #334155;
  line-height: 1.4;
}

.close-button {
  background: #2563eb;
  color: white;
  border: none;
  padding: 12px 24px;
  border-radius: 24px;
  font-size: 16px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
  width: 100%;
}

.close-button:hover {
  background: #1d4ed8;
  transform: translateY(-1px);
}

.close-button:active {
  transform: scale(0.98);
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .guide-content {
    padding: 24px;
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
  
  .step-text {
    font-size: 13px;
  }
  
  .close-button {
    padding: 10px 20px;
    font-size: 15px;
  }
}
</style>