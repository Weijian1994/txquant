<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '../stores/user'
import { showToast } from 'vant'

const router = useRouter()
const userStore = useUserStore()

const username = ref('alex')
const password = ref('123456')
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
          <span class="eye-icon" @click="showPassword = !showPassword">👁️</span>
        </div>
      </div>
      <button class="btn-primary" :disabled="!canSubmit" @click="handleLogin">
        {{ loading ? '登录中...' : '登录' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  padding: 40px 24px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  background: #f5f7fa;
}

.header {
  margin-bottom: 40px;
}

.header h1 {
  font-size: 36px;
  font-weight: 700;
  color: #0f172a;
  margin: 0 0 8px 0;
}

.header p {
  color: #64748b;
  margin: 0;
  font-size: 16px;
}

.form {
  width: 100%;
  max-width: 360px;
}

.btn-primary:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
</style>
