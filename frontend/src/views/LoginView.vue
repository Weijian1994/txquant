<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '../stores/user'
import { showToast } from 'vant'
import request from '../api/request'
import { useLoading } from '../composables/useLoading'

const router = useRouter()
const userStore = useUserStore()
const { isLoading, withLoading } = useLoading()

const username = ref('')
const password = ref('')
const showPassword = ref(false)
const submitted = ref(false)
const usernameTouched = ref(false)
const passwordTouched = ref(false)
const rememberMe = ref(false)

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
const canSubmit = computed(() => !usernameError.value && !passwordError.value && !isLoading.value)

async function handleLogin() {
  submitted.value = true
  if (!canSubmit.value) {
    if (usernameError.value) showToast(usernameError.value)
    else if (passwordError.value) showToast(passwordError.value)
    return
  }
  try {
    await withLoading(async () => {
      await userStore.login(username.value, password.value)
      showToast('登录成功')
      
      // 保存记住密码设置
      if (rememberMe.value) {
        localStorage.setItem('username', username.value)
        localStorage.setItem('rememberMe', 'true')
      } else {
        localStorage.removeItem('username')
        localStorage.removeItem('rememberMe')
      }
      
      router.replace('/home')
    }, { message: '登录中...', type: 'toast' })
  } catch (e: unknown) {
    const err = e as { response?: { data?: { code?: number; msg?: string; detail?: { code?: number; msg?: string } }; status?: number }; message?: string }
    const data = err.response?.data
    const code = data?.code ?? data?.detail?.code
    const msg = data?.msg ?? data?.detail?.msg
    if (err.response?.status === 429 && code === 9000) return
    showToast({ message: msg || err.message || '用户名或密码错误', type: 'fail' })
  }
}

// 页面加载时恢复记住的用户名
onMounted(() => {
  const savedUsername = localStorage.getItem('username')
  const savedRemember = localStorage.getItem('rememberMe')
  if (savedUsername) {
    username.value = savedUsername
  }
  if (savedRemember === 'true') {
    rememberMe.value = true
  }
})


</script>

<template>
  <div class="login-container">
    <div class="login-page">
      <div class="login-content">
        <div class="login-header">
          <h2 class="login-title">天行量化</h2>
          <p class="login-subtitle">专业程序化交易 · 极致体验</p>
        </div>
        <form class="login-form" @submit.prevent="handleLogin">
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
          <div class="form-field remember-me">
            <input type="checkbox" id="rememberMe" v-model="rememberMe" />
            <label for="rememberMe">记住我</label>
          </div>
          <button type="submit" class="login-button" :disabled="!canSubmit">
            {{ isLoading ? '登录中...' : '登录' }}
          </button>
        </form>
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

.login-content {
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
}

.login-header {
  text-align: center;
  margin-bottom: 32px;
  width: 100%;
}

.login-title {
  font-size: 28px;
  font-weight: 700;
  background: linear-gradient(145deg, #1e3a8a, #2563eb);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  margin-bottom: 8px;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

.login-subtitle {
  color: #64748b;
  font-weight: 400;
  font-size: 14px;
  margin: 0;
  line-height: 1.4;
}

.login-form {
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.form-field {
  margin-bottom: 20px;
  width: 100%;
}

.field-label {
  font-size: 13px;
  color: #475569;
  margin-bottom: 6px;
  font-weight: 500;
  display: block;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.form-input {
  width: 100%;
  padding: 12px 16px;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
  font-size: 15px;
  background: #ffffff;
  transition: border-color 0.2s, box-shadow 0.2s;
  box-shadow: inset 0 1px 2px rgba(0,0,0,0.02);
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  line-height: 1.5;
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
  padding-right: 50px;
}

.eye-icon {
  position: absolute;
  right: 16px;
  top: 50%;
  transform: translateY(-50%);
  font-size: 18px;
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

/* 记住我 */
.remember-me {
  display: flex;
  align-items: center;
  margin-bottom: 24px;
}

.remember-me input[type="checkbox"] {
  margin-right: 8px;
}

.remember-me label {
  font-size: 14px;
  color: #475569;
  cursor: pointer;
  user-select: none;
}

/* 登录按钮 */
.login-button {
  background: var(--color-primary);
  color: white;
  padding: 12px 24px;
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
  margin-top: 8px;
  line-height: 1.5;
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
    padding: 28px 20px;
  }
  
  .login-header {
    margin-bottom: 28px;
  }
  
  .login-title {
    font-size: 24px;
  }
  
  .form-field {
    margin-bottom: 18px;
  }
  
  .form-input {
    padding: 11px 14px;
  }
  
  .login-button {
    padding: 11px 22px;
    font-size: 15px;
  }
  
  .eye-icon {
    right: 14px;
    font-size: 17px;
  }
  
  .remember-me {
    margin-bottom: 22px;
  }
}
</style>
