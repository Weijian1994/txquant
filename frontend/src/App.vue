<script setup lang="ts">
import { useRoute } from 'vue-router'
import { computed, ref, provide } from 'vue'
import BottomNav from './components/BottomNav.vue'
import PwaInstallPrompt from './components/PwaInstallPrompt.vue'

const route = useRoute()
const showNav = computed(() => ['Home', 'Config', 'Profile'].includes(route.name as string))
const showModal = ref(false)

// 提供控制模态框显示状态的方法
provide('modal', {
  show: () => {
    showModal.value = true
  },
  hide: () => {
    showModal.value = false
  }
})
</script>

<template>
  <div id="app">
    <div class="app-container">
      <!-- 中间内容区域 -->
      <div class="content-wrapper">
        <router-view />
      </div>
      <!-- 底部导航栏 -->
      <BottomNav v-if="showNav && !showModal" />
    </div>
    <!-- PWA安装提示 -->
    <PwaInstallPrompt />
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
}

.app-container {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  padding-top: env(safe-area-inset-top, 0px);
  padding-bottom: env(safe-area-inset-bottom, 0px);
}

.content-wrapper {
  flex: 1;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  position: relative;
  z-index: 1;
  padding-bottom: var(--bottom-nav-height);
  scrollbar-width: thin;
  scrollbar-color: var(--border-color) var(--bg-color);
}

/* 响应式调整 */
@media screen and (max-width: 390px) {
  .content-wrapper {
    padding-bottom: var(--bottom-nav-height-mobile);
  }
}

</style>
