<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '../stores/user'
import { showToast } from 'vant'

const router = useRouter()
const userStore = useUserStore()

const username = ref('admin')
const password = ref('test123')
const showPassword = ref(false)
const loading = ref(false)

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

const canSubmit = computed(() => !usernameError.value && !passwordError.value && !loading.value)

async function handleLogin() {
  if (!canSubmit.value) {
    if (usernameError.value) showToast(usernameError.value)
    else if (passwordError.value) showToast(passwordError.value)
    return
  }
  loading.value = true
  try {
    await userStore.login(username.value, password.value)
    showToast('登录成功')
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
</script>

<template>
  <div class="login-page">
    <div class="header">
      <h1>天行量化</h1>
      <p>登录你的交易系统</p>
    </div>
    <div class="form">
      <div class="modal-field">
        <div class="modal-label">用户名</div>
        <input v-model="username" type="text" class="modal-input" placeholder="用户名" maxlength="20" />
      </div>
      <div class="modal-field">
        <div class="modal-label">密码</div>
        <div class="password-wrapper">
          <input
            v-model="password"
            :type="showPassword ? 'text' : 'password'"
            class="modal-input"
            placeholder="密码"
            maxlength="20"
          />
          <span class="eye-icon" @click="showPassword = !showPassword">{{ showPassword ? '🔓' : '🔒' }}</span>
        </div>
      </div>
      <button class="btn-primary" :disabled="!canSubmit" @click="handleLogin">
        {{ loading ? '登录中...' : '登录' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
/* 登录页面 */
.login-page {
  min-height: 100vh;
  padding: 40px 24px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  background: linear-gradient(135deg, #f5f7fa 0%, #e2e8f0 100%);
}

/* 头部 */
.header {
  margin-bottom: 48px;
  text-align: center;
  max-width: 360px;
  width: 100%;
}

.header h1 {
  font-size: 40px;
  font-weight: 700;
  color: #0f172a;
  margin: 0 0 12px 0;
  letter-spacing: -0.5px;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

.header p {
  color: #64748b;
  margin: 0;
  font-size: 18px;
  line-height: 1.5;
}

/* 表单 */
.form {
  width: 100%;
  max-width: 360px;
  background: white;
  border-radius: 24px;
  padding: 32px;
  box-shadow: 0 12px 40px rgba(0,0,0,0.08);
  transition: all 0.3s;
}

.form:hover {
  box-shadow: 0 16px 50px rgba(0,0,0,0.12);
  transform: translateY(-2px);
}

/* 模态框字段 */
.modal-field {
  margin-bottom: 24px;
}

.modal-label {
  font-size: 14px;
  color: #64748b;
  margin-bottom: 8px;
  font-weight: 500;
  display: block;
}

.modal-input {
  width: 100%;
  padding: 16px 18px;
  border: 1px solid #e2e8f0;
  border-radius: 18px;
  font-size: 16px;
  background: #f8fafc;
  transition: all 0.2s;
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

.modal-input:focus {
  outline: none;
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37,99,235,0.1);
  background: white;
}

/* 密码包装器 */
.password-wrapper {
  position: relative;
}

.eye-icon {
  position: absolute;
  right: 18px;
  top: 50%;
  transform: translateY(-50%);
  font-size: 20px;
  color: #64748b;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
  transition: color 0.2s;
}

.eye-icon:active {
  color: #334155;
}

/* 登录按钮 */
.btn-primary {
  background: #2563eb;
  color: white;
  padding: 16px;
  border-radius: 32px;
  text-align: center;
  font-weight: 600;
  font-size: 16px;
  border: none;
  cursor: pointer;
  transition: all 0.2s;
  width: 100%;
  margin-top: 8px;
  box-shadow: 0 4px 12px rgba(37,99,235,0.2);
  -webkit-tap-highlight-color: transparent;
}

.btn-primary:active {
  background: #1d4ed8;
  transform: scale(0.98);
}

.btn-primary:disabled {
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
  .btn-primary,
  .eye-icon {
    -webkit-tap-highlight-color: transparent;
  }
  
  /* Improve text rendering */
  .header h1 {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .login-page {
    padding: 20px 20px;
  }
  
  .header {
    margin-bottom: 32px;
  }
  
  .header h1 {
    font-size: 32px;
  }
  
  .header p {
    font-size: 16px;
  }
  
  .form {
    padding: 24px;
  }
  
  .modal-field {
    margin-bottom: 20px;
  }
  
  .modal-input {
    padding: 14px 16px;
  }
  
  .btn-primary {
    padding: 14px;
    font-size: 15px;
  }
  
  .eye-icon {
    right: 16px;
    font-size: 18px;
  }
}
</style>
