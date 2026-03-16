<script setup lang="ts">
import { useRoute } from 'vue-router'
import { computed, ref, provide } from 'vue'
import BottomNav from './components/BottomNav.vue'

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
    <div class="content-wrapper">
      <router-view />
    </div>
    <BottomNav v-if="showNav && !showModal" />
  </div>
</template>

<style>
#app {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  color: #1e2b3c;
  max-width: 390px;
  margin: 0 auto;
  min-height: 100vh;
  background: #f5f7fa;
  position: relative;
}

.content-wrapper {
  position: relative;
  z-index: 1;
  min-height: 100vh;
}

</style>
