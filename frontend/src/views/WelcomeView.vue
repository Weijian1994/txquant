<script setup lang="ts">
import { useRouter } from 'vue-router'
import { onMounted, ref, computed } from 'vue'

const router = useRouter()
const isLoaded = ref(false)

// 骰子相关状态
const diceRolling = ref(false)
const diceResult = ref(1)
const diceRotationX = ref(0)
const diceRotationY = ref(0)

// 计算骰子的最终旋转角度
const diceStyle = computed(() => {
  return {
    transform: `rotateX(${diceRotationX.value}deg) rotateY(${diceRotationY.value}deg) scale(1)`
  }
})

// 生成随机的骰子点数
function generateRandomDice() {
  return Math.floor(Math.random() * 6) + 1
}

// 根据点数计算旋转角度
function calculateRotationForDice(value: number) {
  switch (value) {
    case 1: // 正面 - 1点
      return { x: 0, y: 0 }
    case 2: // 右侧面 - 2点
      return { x: 0, y: 90 }
    case 3: // 左侧面 - 3点
      return { x: 0, y: -90 }
    case 4: // 顶面 - 4点
      return { x: -90, y: 0 }
    case 5: // 背面 - 5点
      return { x: 180, y: 0 }
    case 6: // 底面 - 6点
      return { x: 90, y: 0 }
    default:
      return { x: 0, y: 0 }
  }
}

// 摇骰子动画
function rollDice() {
  diceRolling.value = true
  
  // 生成随机点数
  const result = generateRandomDice()
  diceResult.value = result
  
  // 计算最终旋转角度
  const { x, y } = calculateRotationForDice(result)
  
  // 先进行随机旋转，模拟摇骰子的过程
  let currentX = diceRotationX.value
  let currentY = diceRotationY.value
  
  // 动画持续时间（毫秒）
  const duration = 2000
  const startTime = Date.now()
  
  function animate() {
    const elapsed = Date.now() - startTime
    const progress = Math.min(elapsed / duration, 1)
    
    // 前80%的时间随机旋转
    if (progress < 0.8) {
      currentX += (Math.random() - 0.5) * 120
      currentY += (Math.random() - 0.5) * 120
      diceRotationX.value = currentX
      diceRotationY.value = currentY
      requestAnimationFrame(animate)
    } 
    // 最后20%的时间平滑过渡到目标角度
    else {
      const remaining = 1 - progress
      diceRotationX.value = currentX + (x - currentX) * (1 - remaining)
      diceRotationY.value = currentY + (y - currentY) * (1 - remaining)
      
      if (progress < 1) {
        requestAnimationFrame(animate)
      } else {
        diceRolling.value = false
      }
    }
  }
  
  animate()
}

function enterSystem() {
  router.push('/login')
}

onMounted(() => {
  // 立即显示内容，减少延迟
  isLoaded.value = true
  
  // 页面加载后自动摇一次骰子
  setTimeout(() => {
    rollDice()
  }, 500)
  
  // 每隔6秒自动摇一次骰子
  setInterval(() => {
    if (!diceRolling.value) {
      rollDice()
    }
  }, 6000)
})
</script>

<template>
  <div class="welcome-container" aria-label="欢迎页面">
    <div class="welcome-page">
      <div class="welcome-content" :class="{ 'loaded': isLoaded }" role="main" aria-labelledby="welcome-title">
        <div class="welcome-header">
          <div class="welcome-logo" aria-hidden="true">
            <!-- 经典风格骰子 -->
            <div class="dice classic-dice" :style="diceStyle">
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
                <div class="dot top-left"></div>
                <div class="dot top-right"></div>
                <div class="dot middle-left"></div>
                <div class="dot middle-right"></div>
                <div class="dot bottom-left"></div>
                <div class="dot bottom-right"></div>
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
  margin-bottom: 36px;
  width: 100%;
}

.welcome-logo {
  margin-bottom: 28px;
  display: flex;
  justify-content: center;
  align-items: center;
  perspective: 1000px;
}

/* 骰子通用样式 */
.dice {
  width: 72px;
  height: 72px;
  position: relative;
  transform-style: preserve-3d;
  transition: transform 0.2s cubic-bezier(0.34, 1.56, 0.64, 1);
}

.dice-face {
  position: absolute;
  width: 72px;
  height: 72px;
  border-radius: 14px;
  display: flex;
  justify-content: center;
  align-items: center;
  background-color: white;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.1);
  backface-visibility: hidden;
  transform: translateZ(0);
}

.dot {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background-color: #212529;
  position: absolute;
}

/* 骰子面位置 */
.front { transform: rotateY(0deg) translateZ(36px); }
.back { transform: rotateY(180deg) translateZ(36px); }
.right { transform: rotateY(90deg) translateZ(36px); }
.left { transform: rotateY(-90deg) translateZ(36px); }
.top { transform: rotateX(90deg) translateZ(36px); }
.bottom { transform: rotateX(-90deg) translateZ(36px); }

/* 点数位置 */
.center { top: 50%; left: 50%; transform: translate(-50%, -50%); }
.top-left { top: 24%; left: 24%; }
.top-right { top: 24%; right: 24%; }
.middle-left { top: 50%; left: 24%; transform: translateY(-50%); }
.middle-right { top: 50%; right: 24%; transform: translateY(-50%); }
.bottom-left { bottom: 24%; left: 24%; }
.bottom-right { bottom: 24%; right: 24%; }
.center-left { top: 50%; left: 24%; transform: translateY(-50%); }
.center-right { top: 50%; right: 24%; transform: translateY(-50%); }

/* 真实风格骰子 - 塑料材质效果 */
.classic-dice .dice-face {
  background: linear-gradient(145deg, #ffffff, #f0f0f0);
  border: 1px solid #e0e0e0;
  box-shadow: 
    0 8px 16px rgba(0, 0, 0, 0.12),
    inset 0 1px 0 rgba(255, 255, 255, 0.9),
    inset 0 -1px 0 rgba(0, 0, 0, 0.05);
  transition: all 0.3s ease;
}

.classic-dice .dice-face:hover {
  box-shadow: 
    0 12px 24px rgba(0, 0, 0, 0.16),
    inset 0 1px 0 rgba(255, 255, 255, 1),
    inset 0 -1px 0 rgba(0, 0, 0, 0.08);
  transform: translateY(-2px);
}

.classic-dice .dot {
  background: linear-gradient(145deg, #333333, #1a1a1a);
  box-shadow: 
    inset 0 2px 4px rgba(0, 0, 0, 0.4),
    0 1px 2px rgba(255, 255, 255, 0.2);
  transition: all 0.3s ease;
}

.classic-dice .dot:hover {
  transform: scale(1.1);
  box-shadow: 
    inset 0 2px 4px rgba(0, 0, 0, 0.4),
    0 2px 4px rgba(255, 255, 255, 0.3);
}

/* 一点的特殊样式 - 更大更突出 */
.classic-dice .front .dot {
  width: 22px;
  height: 22px;
  background: linear-gradient(145deg, #e63946, #c1121f);
  box-shadow: 
    inset 0 2px 4px rgba(0, 0, 0, 0.4),
    0 3px 6px rgba(230, 57, 70, 0.3);
}

/* 经典风格骰子 - 1点和4点为红色 */
.classic-dice .front .dot,
.classic-dice .top .dot {
  background: linear-gradient(145deg, #e63946, #c1121f);
  box-shadow: 
    inset 0 2px 4px rgba(0, 0, 0, 0.4),
    0 1px 2px rgba(255, 255, 255, 0.2);
}

/* 骰子悬停效果 */
.dice:hover {
  transform: scale(1.05) rotateX(10deg) rotateY(10deg);
  transition: transform 0.3s ease;
}

/* 响应式调整 */
@media screen and (max-width: 390px) {
  .dice {
    width: 64px;
    height: 64px;
  }
  
  .dice-face {
    width: 64px;
    height: 64px;
    border-radius: 12px;
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.1);
    backface-visibility: hidden;
    transform: translateZ(0);
  }
  
  .front { transform: rotateY(0deg) translateZ(32px); }
  .back { transform: rotateY(180deg) translateZ(32px); }
  .right { transform: rotateY(90deg) translateZ(32px); }
  .left { transform: rotateY(-90deg) translateZ(32px); }
  .top { transform: rotateX(90deg) translateZ(32px); }
  .bottom { transform: rotateX(-90deg) translateZ(32px); }
  
  .dot {
    width: 10px;
    height: 10px;
  }
  
  /* 响应式设计 - 一点的特殊样式 */
  .classic-dice .front .dot {
    width: 16px;
    height: 16px;
  }
  
  /* 点数位置调整 */
  .top-left { top: 24%; left: 24%; }
  .top-right { top: 24%; right: 24%; }
  .middle-left { top: 50%; left: 24%; transform: translateY(-50%); }
  .middle-right { top: 50%; right: 24%; transform: translateY(-50%); }
  .bottom-left { bottom: 24%; left: 24%; }
  .bottom-right { bottom: 24%; right: 24%; }
  .center { top: 50%; left: 50%; transform: translate(-50%, -50%); }
  .center-left { top: 50%; left: 24%; transform: translateY(-50%); }
  .center-right { top: 50%; right: 24%; transform: translateY(-50%); }
}

.welcome-title {
  font-size: 30px;
  font-weight: 700;
  background: linear-gradient(145deg, #1e3a8a, #2563eb);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  margin-bottom: 12px;
}

.welcome-subtitle {
  color: #64748b;
  font-weight: 400;
  font-size: 15px;
  margin: 0 0 10px 0;
  line-height: 1.5;
}

.welcome-tagline {
  color: #2563eb;
  font-weight: 500;
  font-size: 15px;
  margin: 0;
  line-height: 1.5;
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
    padding: 32px 20px;
  }
  
  .welcome-header {
    margin-bottom: 32px;
  }
  
  .welcome-logo {
    margin-bottom: 24px;
  }
  
  .welcome-title {
    font-size: 26px;
  }
  
  .welcome-subtitle,
  .welcome-tagline {
    font-size: 14px;
  }
  
  .enter-button {
    padding: 11px 22px;
    font-size: 15px;
  }
}


</style>