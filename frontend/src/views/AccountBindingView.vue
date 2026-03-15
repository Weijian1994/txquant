<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { showToast } from 'vant'
import { getAccountFuture, putAccountFuture, testAccountFuture } from '../api/user'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'

const router = useRouter()
const accountId = ref('')
const password = ref('')
const mode = ref('sim')
const testResult = ref('')
const testLoading = ref(false)
const showPwd = ref(false)
const showPassword = ref(false)

onMounted(async () => {
  try {
    const r = await getAccountFuture()
    if (r.data.code === 0 && r.data.data) {
      accountId.value = r.data.data.account_id || ''
      mode.value = r.data.data.mode || 'sim'
    }
  } catch {}
})

async function testConnection() {
  testLoading.value = true
  testResult.value = ''
  try {
    const r = await testAccountFuture(accountId.value, password.value)
    testResult.value = r.data.data?.connected ? '✅ 连接成功' : '❌ 连接失败'
  } catch {
    testResult.value = '❌ 连接失败'
  } finally {
    testLoading.value = false
  }
}

function save() {
  if (!accountId.value.trim()) {
    showToast('请输入快期账户')
    return
  }
  showPwd.value = true
}

async function onPwdConfirm(login_pwd: string) {
  showPwd.value = false
  try {
    const r = await putAccountFuture({
      account_id: accountId.value,
      password: password.value,
      mode: mode.value,
      login_pwd,
    })
    if (r.data.code === 0) {
      showToast('操作成功')
      router.replace('/profile')
    } else {
      showToast(r.data.msg || '保存失败')
    }
  } catch {
    showToast('请求失败')
  }
}
</script>

<template>
  <div class="page">
    <div class="header">
      <span class="header-icon" @click="router.replace('/profile')">←</span>
      <span class="header-title">账户绑定</span>
      <span class="header-icon" @click="save" data-tooltip="保存账户">💾</span>
    </div>
    <div style="font-weight:600; color:#0f172a; margin:20px 0 12px;">股票账户 · 国金证券</div>
    <div class="card" style="opacity: 0.6; background: #f1f5f9;">
      <div class="modal-field">
        <div class="modal-label">资金账号</div>
        <input class="modal-input" value="暂缓开通" readonly disabled />
      </div>
      <div class="modal-field">
        <div class="modal-label">交易密码</div>
        <div class="password-wrapper">
          <input class="modal-input" type="password" value="******" readonly disabled />
          <span class="eye-icon">👁️</span>
        </div>
      </div>
      <div style="font-size: 14px; color: #94a3b8; margin-top: 12px;">需开通国金证券QMT权限（10万门槛）</div>
    </div>
    <div style="font-weight:600; color:#0f172a; margin:20px 0 12px;">期货账户 · 中银期货</div>
    <div class="card">
      <div class="modal-field">
        <div class="modal-label">资金账号</div>
        <input v-model="accountId" class="modal-input" placeholder="请输入资金账号" />
      </div>
      <div class="modal-field">
        <div class="modal-label">交易密码</div>
        <div class="password-wrapper">
          <input class="modal-input" v-model="password" :type="showPassword ? 'text' : 'password'" placeholder="请输入交易密码" />
          <span class="eye-icon" @click="showPassword = !showPassword">👁️</span>
        </div>
      </div>
      <div class="modal-field">
        <div class="modal-label">CTP App ID</div>
        <input class="modal-input" placeholder="ctp_001" />
      </div>
      <div class="modal-field">
        <div class="modal-label">Auth Code</div>
        <input class="modal-input" placeholder="auth_xxx" />
      </div>
      <div class="modal-field">
        <div class="modal-label">交易模式</div>
        <select v-model="mode" class="modal-select">
          <option value="sim">模拟交易</option>
          <option value="real">实盘交易</option>
        </select>
      </div>
      <div style="display: flex; align-items: center; justify-content: space-between;">
        <button class="btn-connect" :disabled="testLoading" @click="testConnection">
          {{ testLoading ? '测试中...' : '测试连接' }}
        </button>
        <span v-if="testResult" class="connect-result">{{ testResult }}</span>
      </div>
    </div>

    <PasswordConfirmDialog
      :show="showPwd"
      title="输入密码保存账户"
      @confirm="onPwdConfirm"
      @cancel="showPwd = false"
    />
  </div>
</template>

<style scoped>
.btn-connect:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
</style>
