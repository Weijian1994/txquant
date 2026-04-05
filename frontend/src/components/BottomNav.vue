<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()

const navItems = [
  { path: '/home', icon: '📊', label: '首页' },
  { path: '/config', icon: '⚙️', label: '配置' },
  { path: '/trading-record', icon: '📝', label: '记录' },
  { path: '/profile', icon: '👤', label: '我的' },
]

const isActive = (path: string) => {
  return route.path === path
}

const navigate = (path: string) => {
  router.push(path)
}
</script>

<template>
  <div class="bottom-nav">
    <div 
      v-for="item in navItems" 
      :key="item.path"
      class="nav-item"
      :class="{ active: isActive(item.path) }"
      @click="navigate(item.path)"
    >
      <span class="nav-icon">{{ item.icon }}</span>
      <span class="nav-label">{{ item.label }}</span>
    </div>
  </div>
</template>

<style scoped>
/* 底部导航栏 */
.bottom-nav {
  position: fixed;
  bottom: 0;
  left: 50%;
  transform: translateX(-50%);
  width: 100%;
  max-width: 390px;
  display: flex;
  justify-content: space-around;
  align-items: center;
  background: var(--color-bg-white);
  box-shadow: 0 -2px 12px rgba(0, 0, 0, 0.05);
  border-top-left-radius: var(--radius-lg);
  border-top-right-radius: var(--radius-lg);
  padding: var(--spacing-sm) 0;
  height: var(--bottom-nav-height);
  z-index: 50;
  /* 添加底部安全区域 */
  padding-bottom: calc(var(--spacing-sm) + env(safe-area-inset-bottom, 0px));
  height: calc(var(--bottom-nav-height) + env(safe-area-inset-bottom, 0px));
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  border-top: 1px solid var(--color-border);
}

.nav-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: var(--color-text-light);
  text-decoration: none;
  font-size: var(--font-size-xs);
  transition: all var(--transition-slow);
  padding: var(--spacing-xs) var(--spacing-md);
  border-radius: var(--radius-sm);
  min-width: 60px;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
  position: relative;
  overflow: hidden;
}

.nav-item:hover {
  color: var(--color-primary);
  background: rgba(37, 99, 235, 0.05);
}

.nav-item.active {
  color: var(--color-primary);
  font-weight: 600;
  background: rgba(37, 99, 235, 0.08);
  transform: translateY(-2px);
}

.nav-item.active::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 50%;
  transform: translateX(-50%);
  width: 24px;
  height: 3px;
  background: linear-gradient(90deg, var(--color-primary), var(--color-primary-accent));
  border-radius: var(--radius-full);
  animation: slideIn 0.3s ease-out;
}

@keyframes slideIn {
  from {
    width: 0;
    opacity: 0;
  }
  to {
    width: 24px;
    opacity: 1;
  }
}

.nav-icon {
  font-size: 20px;
  margin-bottom: 2px;
  transition: all var(--transition-slow);
}

.nav-item.active .nav-icon {
  transform: scale(1.15);
  color: var(--color-primary-accent);
}

.nav-label {
  font-size: var(--font-size-xs);
  transition: all var(--transition-slow);
}

.nav-item:active {
  transform: scale(0.96);
  transition: transform var(--transition-fast);
}

/* 响应式设计 */
@media (max-width: 390px) {
  .bottom-nav {
    height: var(--bottom-nav-height-mobile);
    height: calc(var(--bottom-nav-height-mobile) + env(safe-area-inset-bottom, 0px));
  }
  
  .nav-item {
    min-width: 50px;
  }
  
  .nav-icon {
    font-size: 18px;
  }
  
  .nav-label {
    font-size: var(--font-size-xs);
  }
}
</style>