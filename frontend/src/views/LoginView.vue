<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '../stores/user'
import { showToast } from 'vant'
import request from '../api/request'

const router = useRouter()
const userStore = useUserStore()

const username = ref('')
const password = ref('')
const showPassword = ref(false)
const loading = ref(false)
const submitted = ref(false)
const usernameTouched = ref(false)
const passwordTouched = ref(false)

const usernameError = computed(() => {
  const v = username.value
  if (!v) return '请输入用户名'
  if (v.length < 4 || v.length > 20) return '用户名 4～20 个字符'
  return ''
})

const passwordError = computed(() => {
  const v = password.value
  if (!v) return '请输入密码'
  if (v.length < 6 || v.length > 20) return '密码 6～20 个字符'
  if (!/[A-Za-z]/.test(v)) return '密码必须包含字母'
  if (!/[0-9]/.test(v)) return '密码必须包含数字'
  if (!/[!@#$%^&*()_+\-=\[\]{};':"\\|,.<>\/?]/.test(v)) return '密码必须包含特殊字符'
  return ''
})

const showUsernameError = computed(() => (submitted.value || usernameTouched.value) && usernameError.value)
const showPasswordError = computed(() => (submitted.value || passwordTouched.value) && passwordError.value)
const canSubmit = computed(() => !usernameError.value && !passwordError.value && !loading.value)

async function handleLogin() {
  submitted.value = true
  if (!canSubmit.value) {
    if (usernameError.value) showToast(usernameError.value)
    else if (passwordError.value) showToast(passwordError.value)
    return
  }
  loading.value = true
  try {
    await userStore.login(username.value, password.value)
    showToast('登录成功')
    
    // 异步请求推送通知权限，不阻塞跳转
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.ready.then(registration => {
        requestNotificationPermission(registration)
      }).catch(err => {
        console.error('ServiceWorker ready error:', err)
      })
    }
    
    router.replace('/home')
  } catch (e: unknown) {
    const err = e as { response?: { data?: { code?: number; msg?: string; detail?: { code?: number; msg?: string } }; status?: number }; message?: string }
    const data = err.response?.data
    const code = data?.code ?? data?.detail?.code
    const msg = data?.msg ?? data?.detail?.msg
    if (err.response?.status === 429 && code === 9000) return
    showToast({ message: msg || err.message || '用户名或密码错误', type: 'fail' })
  } finally {
    loading.value = false
  }
}

// 请求通知权限并订阅推送
async function requestNotificationPermission(registration: ServiceWorkerRegistration) {
  try {
    // 请求通知权限
    const permission = await Notification.requestPermission()
    if (permission === 'granted') {
      console.log('通知权限已授予')
      
      // 从后端动态获取 VAPID 公钥
      try {
        const keyRes = await request.get('/api/push/vapid-public-key')
        const publicKey = keyRes.data?.publicKey || keyRes.data?.data?.publicKey
        
        if (publicKey) {
          // 获取推送订阅
          const subscription = await registration.pushManager.subscribe({
            userVisibleOnly: true,
            applicationServerKey: urlBase64ToUint8Array(publicKey)
          })
          
          // 发送订阅信息到后端
          const response = await request.post('/api/push/subscribe', {
            subscription: subscription
          })
          
          if (response.data?.code === 0 || response.data?.status === 'success') {
            console.log('推送订阅成功')
          } else {
            console.log('推送订阅失败:', response.data)
          }
        }
      } catch (err) {
        console.error('获取公钥或订阅请求失败:', err)
      }
    } else {
      console.log('通知权限被拒绝')
    }
  } catch (error) {
    console.error('推送通知设置失败:', error)
  }
}

// 辅助函数：将base64字符串转换为Uint8Array
function urlBase64ToUint8Array(base64String: string) {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4)
  const base64 = (base64String + padding)
    .replace(/-/g, '+')
    .replace(/_/g, '/')
  const rawData = window.atob(base64)
  const outputArray = new Uint8Array(rawData.length)
  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i)
  }
  return outputArray
}
</script>

<template>
  <div class="login-container">
    <div class="login-page">
      <div class="login-content">
        <div class="login-header">
          <h2 class="login-title">天行量化</h2>
          <p class="login-subtitle">专业程序化交易 · 极致体验</p>
        </div>
        <div class="login-form">
          <div class="form-field">
            <label class="field-label">用户名</label>
            <input v-model="username" type="text" class="form-input" :class="{ 'input-error': showUsernameError }" placeholder="请输入用户名" maxlength="20" @blur="usernameTouched = true" />
            <p v-if="showUsernameError" class="error-message">{{ usernameError }}</p>
          </div>
          <div class="form-field">
            <label class="field-label">密码</label>
            <div class="password-wrapper">
              <input
                v-model="password"
                :type="showPassword ? 'text' : 'password'"
                class="form-input"
                :class="{ 'input-error': showPasswordError }"
                placeholder="请输入密码"
                maxlength="20"
                @blur="passwordTouched = true"
              />
              <span class="eye-icon" @click="showPassword = !showPassword">{{ showPassword ? '🙉' : '🙈' }}</span>
            </div>
            <p v-if="showPasswordError" class="error-message">{{ passwordError }}</p>
          </div>
          <button class="login-button" :disabled="!canSubmit" @click="handleLogin">
            {{ loading ? '登录中...' : '登录' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 登录容器 */
.login-container {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: #ffffff;
  z-index: 9999;
  overflow: hidden;
}

/* 登录页面 */
.login-page {
  height: 100%;
  background: #ffffff;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  overflow: hidden;
  position: relative;
  box-sizing: border-box;
  padding: 0 20px;
  margin: 0;
}

.login-content {
  width: 100%;
  max-width: 400px;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 20px;
  box-sizing: border-box;
}

.login-header {
  text-align: center;
  margin-bottom: 40px;
  width: 100%;
}

.login-title {
  font-size: 40px;
  font-weight: 800;
  background: linear-gradient(145deg, #1e3a8a, #2563eb);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  margin-bottom: 8px;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

.login-subtitle {
  color: #475569;
  font-weight: 500;
  font-size: 16px;
  margin: 0;
}

.login-form {
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.form-field {
  margin-bottom: 24px;
  width: 100%;
}

.field-label {
  font-size: 14px;
  color: #475569;
  margin-bottom: 8px;
  font-weight: 600;
  display: block;
}

.form-input {
  width: 100%;
  padding: 16px 20px;
  border: 1px solid #e2e8f0;
  border-radius: 24px;
  font-size: 16px;
  background: #ffffff;
  transition: border-color 0.2s, box-shadow 0.2s;
  box-shadow: inset 0 2px 4px rgba(0,0,0,0.02);
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

.form-input:focus {
  outline: none;
  border-color: #2563eb;
  box-shadow: 0 0 0 4px rgba(37,99,235,0.1), inset 0 2px 4px rgba(0,0,0,0.02);
}

/* 密码包装器 */
.password-wrapper {
  position: relative;
  width: 100%;
}

.password-wrapper input {
  width: 100%;
  padding-right: 60px;
}

.eye-icon {
  position: absolute;
  right: 20px;
  top: 50%;
  transform: translateY(-50%);
  font-size: 20px;
  color: #64748b;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
  transition: color 0.2s;
}

.eye-icon:active {
  color: var(--color-primary);
}

/* 错误消息 */
.error-message {
  color: var(--color-danger);
  font-size: var(--font-size-xs);
  margin-top: var(--space-xs);
  margin-left: var(--space-sm);
  font-weight: 500;
  animation: fadeIn 0.3s ease-out;
}

@keyframes fadeIn {
  from {
    opacity: 0;
    transform: translateY(-5px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

/* 输入错误状态 */
.input-error {
  border-color: var(--color-danger) !important;
  box-shadow: 0 0 0 3px rgba(229, 62, 62, 0.1) !important;
}

/* 登录按钮 */
.login-button {
  background: var(--color-primary);
  color: white;
  padding: 16px 32px;
  border-radius: 44px;
  text-align: center;
  font-weight: 600;
  font-size: 17px;
  width: 100%;
  border: none;
  cursor: pointer;
  box-shadow: 0 8px 20px -8px rgba(37, 99, 235, 0.5);
  transition: all 0.15s ease;
  -webkit-tap-highlight-color: transparent;
  margin-top: 8px;
}

.login-button:active {
  transform: scale(0.97);
  box-shadow: 0 4px 12px -6px var(--color-primary);
}

.login-button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
}

/* Safari specific styles */
@media screen and (-webkit-min-device-pixel-ratio: 0) {
  /* Fix input fields on Safari */
  input[type="text"],
  input[type="password"] {
    -webkit-appearance: none;
  }
  
  /* Improve button tap area */
  .login-button,
  .eye-icon {
    -webkit-tap-highlight-color: transparent;
  }
  
  /* Improve text rendering */
  .login-title {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .login-page {
    padding: 0 20px;
  }
  
  .login-content {
    padding: 16px;
  }
  
  .login-header {
    margin-bottom: 32px;
  }
  
  .login-title {
    font-size: 36px;
  }
  
  .form-field {
    margin-bottom: 20px;
  }
  
  .form-input {
    padding: 14px 18px;
  }
  
  .login-button {
    padding: 14px 24px;
    font-size: 16px;
  }
  
  .eye-icon {
    right: 18px;
    font-size: 18px;
  }
}
</style>
