<script setup lang="ts">
import { useRoute } from 'vue-router'
import { computed } from 'vue'

const route = useRoute()
const showNav = computed(() => ['Home', 'Config', 'Profile'].includes(route.name as string))
</script>

<template>
  <div id="app">
    <router-view />
    <div v-if="showNav" class="bottom-nav">
      <router-link to="/home" class="nav-item" :class="{ active: route.path === '/home' }">🏠 首页</router-link>
      <router-link to="/config" class="nav-item" :class="{ active: route.path === '/config' }">📋 配置</router-link>
      <router-link to="/profile" class="nav-item" :class="{ active: route.path === '/profile' }">👤 我的</router-link>
    </div>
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
}

.nav-item {
  color: inherit;
  text-decoration: none;
}
</style>
