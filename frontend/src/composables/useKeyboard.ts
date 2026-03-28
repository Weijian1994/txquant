import { ref, onMounted, onUnmounted, watch } from 'vue'

export function useKeyboard() {
  const isKeyboardActive = ref(false)
  const keyboardHeight = ref(0)
  const initialHeight = ref(window.innerHeight)
  const inputElements = ref<HTMLElement[]>([])

  // 键盘状态检测
  const handleResize = () => {
    const currentHeight = window.innerHeight
    const heightDiff = initialHeight.value - currentHeight
    
    // 判断键盘是否激活（高度减少超过20%）
    isKeyboardActive.value = heightDiff > initialHeight.value * 0.2
    keyboardHeight.value = heightDiff
  }

  // 输入框聚焦处理
  const handleInputFocus = (event: FocusEvent) => {
    const inputElement = event.target as HTMLElement
    if (isKeyboardActive.value) {
      scrollToInput(inputElement)
    }
  }

  // 滚动到输入框
  const scrollToInput = (inputElement: HTMLElement) => {
    if (!inputElement) return
    
    // 计算输入框位置
    const inputRect = inputElement.getBoundingClientRect()
    const modal = inputElement.closest('.modal-scrollable')
    
    if (modal) {
      const modalRect = modal.getBoundingClientRect()
      const modalContent = modal.querySelector('.modal-content') as HTMLElement
      
      if (modalContent) {
        // 计算需要滚动的距离
        const inputTop = inputRect.top - modalRect.top
        const inputBottom = inputRect.bottom - modalRect.top
        const contentHeight = modalContent.clientHeight
        
        // 确保输入框在可视区域内
        if (inputTop < 100) {
          modalContent.scrollTop -= (100 - inputTop)
        } else if (inputBottom > contentHeight - 100) {
          modalContent.scrollTop += (inputBottom - (contentHeight - 100))
        }
      }
    }
  }

  // 监听键盘状态变化
  watch(isKeyboardActive, (value) => {
    if (value) {
      document.body.classList.add('keyboard-active')
      // 延迟执行，确保键盘完全弹出
      setTimeout(() => {
        // 滚动到当前聚焦的输入框
        const activeElement = document.activeElement as HTMLElement
        if (activeElement && (activeElement.tagName === 'INPUT' || activeElement.tagName === 'SELECT' || activeElement.tagName === 'TEXTAREA')) {
          scrollToInput(activeElement)
        }
      }, 100)
    } else {
      document.body.classList.remove('keyboard-active')
    }
  })

  // 收集输入框元素
  const collectInputElements = (container: HTMLElement) => {
    if (container) {
      inputElements.value = Array.from(container.querySelectorAll('input, select, textarea'))
      inputElements.value.forEach(input => {
        input.addEventListener('focus', handleInputFocus)
      })
    }
  }

  // 清理事件监听
  const cleanupInputListeners = () => {
    inputElements.value.forEach(input => {
      input.removeEventListener('focus', handleInputFocus)
    })
    inputElements.value = []
  }

  onMounted(() => {
    initialHeight.value = window.innerHeight
    window.addEventListener('resize', handleResize)
  })

  onUnmounted(() => {
    window.removeEventListener('resize', handleResize)
    document.body.classList.remove('keyboard-active')
    cleanupInputListeners()
  })

  return {
    isKeyboardActive,
    keyboardHeight,
    collectInputElements,
    cleanupInputListeners,
    scrollToInput
  }
}
