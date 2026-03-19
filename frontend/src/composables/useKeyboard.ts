import { ref, onMounted, onUnmounted, watch } from 'vue'

export function useKeyboard() {
  const isKeyboardActive = ref(false)
  const initialHeight = ref(window.innerHeight)

  const handleResize = () => {
    const currentHeight = window.innerHeight
    // 当窗口高度减少超过20%时，判断为键盘唤起
    isKeyboardActive.value = currentHeight < initialHeight.value * 0.8
  }

  // 监听键盘状态变化，更新body class
  watch(isKeyboardActive, (value) => {
    if (value) {
      document.body.classList.add('keyboard-active')
    } else {
      document.body.classList.remove('keyboard-active')
    }
  })

  onMounted(() => {
    initialHeight.value = window.innerHeight
    window.addEventListener('resize', handleResize)
  })

  onUnmounted(() => {
    window.removeEventListener('resize', handleResize)
    document.body.classList.remove('keyboard-active')
  })

  return {
    isKeyboardActive
  }
}
