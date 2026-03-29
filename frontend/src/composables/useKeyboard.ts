import { ref, onMounted, onUnmounted, watch, nextTick } from 'vue'

// 防抖函数
function debounce<T extends (...args: any[]) => void>(func: T, wait: number): T {
  let timeout: ReturnType<typeof setTimeout> | null = null
  return ((...args: Parameters<T>) => {
    if (timeout) clearTimeout(timeout)
    timeout = setTimeout(() => func(...args), wait)
  }) as T
}

export function useKeyboard() {
  const isKeyboardActive = ref(false)
  const keyboardHeight = ref(0)
  const initialHeight = ref(window.innerHeight)
  const initialWidth = ref(window.innerWidth)
  const inputElements = ref<HTMLElement[]>([])
  const isLandscape = ref(window.innerWidth > window.innerHeight)
  const isIOS = ref(/iPad|iPhone|iPod/.test(navigator.userAgent) && !(window as any).MSStream)
  const overlayElement = ref<HTMLElement | null>(null)

  // 创建遮罩层
  const createOverlay = () => {
    if (overlayElement.value) return
    
    const overlay = document.createElement('div')
    overlay.className = 'keyboard-overlay'
    overlay.style.cssText = `
      position: fixed;
      top: 0;
      left: 0;
      right: 0;
      bottom: 0;
      background: rgba(0, 0, 0, 0.3);
      z-index: 1999;
      opacity: 0;
      transition: opacity 0.3s ease;
      pointer-events: none;
    `
    document.body.appendChild(overlay)
    overlayElement.value = overlay
    
    // 点击遮罩层时，关闭键盘
    overlay.addEventListener('click', () => {
      const activeElement = document.activeElement as HTMLElement
      if (activeElement && (activeElement.tagName === 'INPUT' || activeElement.tagName === 'TEXTAREA' || activeElement.tagName === 'SELECT')) {
        activeElement.blur()
      }
    })
  }

  // 显示遮罩层
  const showOverlay = () => {
    if (!overlayElement.value) {
      createOverlay()
    }
    if (overlayElement.value) {
      overlayElement.value.style.pointerEvents = 'auto'
      // 使用requestAnimationFrame确保过渡动画生效
      requestAnimationFrame(() => {
        if (overlayElement.value) {
          overlayElement.value.style.opacity = '1'
        }
      })
    }
  }

  // 隐藏遮罩层
  const hideOverlay = () => {
    if (overlayElement.value) {
      overlayElement.value.style.opacity = '0'
      overlayElement.value.style.pointerEvents = 'none'
    }
  }

  // 键盘状态检测
  const handleResize = () => {
    const currentHeight = window.innerHeight
    const currentWidth = window.innerWidth
    const heightDiff = initialHeight.value - currentHeight
    
    // 更新横竖屏状态
    isLandscape.value = currentWidth > currentHeight
    
    // 计算实际键盘高度（考虑横竖屏）
    const orientation = isLandscape.value ? 'landscape' : 'portrait'
    const threshold = orientation === 'portrait' ? 0.15 : 0.25
    
    // 判断键盘是否激活（高度减少超过阈值）
    isKeyboardActive.value = heightDiff > initialHeight.value * threshold
    keyboardHeight.value = heightDiff
  }

  // 防抖处理的resize事件
  const debouncedHandleResize = debounce(handleResize, 100)

  // iOS特定键盘事件处理
  const handleKeyboardWillShow = (event: any) => {
    if (event && event.keyboardHeight) {
      isKeyboardActive.value = true
      keyboardHeight.value = event.keyboardHeight
    }
  }

  const handleKeyboardWillHide = () => {
    isKeyboardActive.value = false
    keyboardHeight.value = 0
  }

  // 输入框聚焦处理
  const handleInputFocus = (event: FocusEvent) => {
    const inputElement = event.target as HTMLElement
    // 延迟执行，确保键盘完全弹出
    setTimeout(() => {
      if (isKeyboardActive.value) {
        scrollToInput(inputElement)
      }
    }, 150)
  }

  // 滚动到输入框（优化为居中显示）
  const scrollToInput = (inputElement: HTMLElement) => {
    if (!inputElement) return
    
    // 计算输入框位置
    const inputRect = inputElement.getBoundingClientRect()
    const modal = inputElement.closest('.modal-scrollable') || inputElement.closest('.van-popup')
    
    if (modal) {
      const modalRect = modal.getBoundingClientRect()
      const modalContent = modal.querySelector('.modal-content') as HTMLElement || modal as HTMLElement
      
      if (modalContent) {
        // 计算需要滚动的距离，使输入框居中显示
        const inputTop = inputRect.top - modalRect.top
        const inputHeight = inputRect.height
        const contentHeight = modalContent.clientHeight
        const centerOffset = (contentHeight - inputHeight) / 2
        
        // 计算目标滚动位置，使输入框居中
        const targetScrollTop = modalContent.scrollTop + inputTop - centerOffset
        
        // 平滑滚动到目标位置
        modalContent.scrollTo({
          top: Math.max(0, targetScrollTop),
          behavior: 'smooth'
        })
      }
    }
  }

  // 监听键盘状态变化
  watch([isKeyboardActive, keyboardHeight], ([isActive, height]) => {
    if (isActive) {
      document.body.classList.add('keyboard-active')
      showOverlay()
      // 延迟执行，确保键盘完全弹出
      setTimeout(() => {
        // 滚动到当前聚焦的输入框
        const activeElement = document.activeElement as HTMLElement
        if (activeElement && (activeElement.tagName === 'INPUT' || activeElement.tagName === 'SELECT' || activeElement.tagName === 'TEXTAREA')) {
          scrollToInput(activeElement)
        }
      }, 200)
    } else {
      document.body.classList.remove('keyboard-active')
      hideOverlay()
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

  // 清理遮罩层
  const cleanupOverlay = () => {
    if (overlayElement.value) {
      overlayElement.value.remove()
      overlayElement.value = null
    }
  }

  onMounted(() => {
    initialHeight.value = window.innerHeight
    initialWidth.value = window.innerWidth
    
    // 使用防抖处理的resize事件
    window.addEventListener('resize', debouncedHandleResize)
    
    // iOS特定键盘事件（如果支持）
    if (isIOS.value) {
      window.addEventListener('keyboardWillShow', handleKeyboardWillShow as EventListener)
      window.addEventListener('keyboardWillHide', handleKeyboardWillHide as EventListener)
    }
  })

  onUnmounted(() => {
    window.removeEventListener('resize', debouncedHandleResize)
    
    // 清理iOS特定键盘事件
    if (isIOS.value) {
      window.removeEventListener('keyboardWillShow', handleKeyboardWillShow as EventListener)
      window.removeEventListener('keyboardWillHide', handleKeyboardWillHide as EventListener)
    }
    
    document.body.classList.remove('keyboard-active')
    cleanupInputListeners()
    cleanupOverlay()
  })

  return {
    isKeyboardActive,
    keyboardHeight,
    isLandscape,
    isIOS,
    collectInputElements,
    cleanupInputListeners,
    scrollToInput
  }
}
