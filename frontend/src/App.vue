<script setup lang="ts">
import { useRoute } from 'vue-router'
import { computed, ref, provide, watch, nextTick } from 'vue'
import BottomNav from './components/BottomNav.vue'
import PwaInstallPrompt from './components/PwaInstallPrompt.vue'
import AddToHomeScreen from './components/AddToHomeScreen.vue'

const route = useRoute()
const showNav = computed(() => route.name && ['Home', 'Config', 'Profile', 'TradingRecord'].includes(route.name as string))
const showModal = ref(false)

// 提供控制模态框显示状态的方法
provide('modal', {
  show: () => {
    console.log('Modal show called')
    showModal.value = true
  },
  hide: () => {
    console.log('Modal hide called')
    showModal.value = false
  }
})

// 计算是否显示PWA安装提示
const showPwaPrompt = computed(() => {
  // 在Welcome页面不显示安装提示
  return route.name !== 'Welcome'
})

// 监听路由变化，重置滚动条
watch(() => route.path, async () => {
  await nextTick()
  const contentWrapper = document.querySelector('.content-wrapper')
  if (contentWrapper) {
    contentWrapper.scrollTop = 0
  }
  // 路由变化时隐藏模态框状态
  showModal.value = false
})
</script>

<template>
  <div id="app">
    <div class="app-container">
      <!-- 中间内容区域 -->
      <div class="content-wrapper" :class="{
        'no-padding-bottom': (route.meta as any).noBottomPadding
      }">
        <router-view v-slot="{ Component }">
          <transition name="page" mode="out-in">
            <keep-alive include="Home,Config,Profile,AccountBinding,Backtest,TradingRecord">
              <component :is="Component" />
            </keep-alive>
          </transition>
        </router-view>
      </div>
      <!-- 底部导航栏 -->
      <BottomNav v-if="showNav && !showModal" />
    </div>
    <!-- PWA安装提示 -->
    <PwaInstallPrompt v-if="showPwaPrompt" />
    <!-- 添加到主屏幕引导 -->
    <AddToHomeScreen />
  </div>
</template>

<style>
#app {
  font-family: var(--font-family);
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  color: var(--color-text-primary);
  max-width: 390px;
  margin: 0 auto;
  min-height: 100vh;
  background: var(--color-bg-light);
  position: relative;
  overflow: hidden;
}

.app-container {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  height: 100vh;
  padding-top: var(--safe-area-inset-top);
  padding-bottom: var(--safe-area-inset-bottom);
}

.content-wrapper {
  flex: 1;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  position: relative;
  z-index: 1;
  scrollbar-width: thin;
  scrollbar-color: var(--color-border) var(--color-bg-light);
  /* 确保内容不会被固定头部遮挡 */
  padding-top: var(--header-height);
  /* 确保内容不会被固定底部导航栏遮挡 */
  padding-bottom: var(--bottom-nav-height);
}

/* 无底部padding的页面 */
.content-wrapper.no-padding-bottom {
  padding-bottom: 0 !important;
}

/* 响应式调整 */
@media screen and (max-width: 390px) {
  .content-wrapper {
    padding-bottom: var(--bottom-nav-height-mobile);
  }
  
  .content-wrapper.no-padding-bottom {
    padding-bottom: 0 !important;
  }
}

/* 自定义滚动条 */
.content-wrapper::-webkit-scrollbar {
  width: 6px;
}

.content-wrapper::-webkit-scrollbar-track {
  background: var(--color-bg-light);
}

.content-wrapper::-webkit-scrollbar-thumb {
  background: var(--color-border);
  border-radius: var(--radius-full);
}

.content-wrapper::-webkit-scrollbar-thumb:hover {
  background: var(--color-border-dark);
}

/* 页面过渡效果 */
.page-enter-active,
.page-leave-active {
  transition: opacity 0.2s ease;
}

.page-enter-from {
  opacity: 0;
}

.page-leave-to {
  opacity: 0;
}

</style>
