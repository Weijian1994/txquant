<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { showToast } from 'vant'
import { getAccountFuture, putAccountFuture, testAccountFuture, getAccountStock, putAccountStock, testAccountStock } from '../api/user'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'

const router = useRouter()

// 期货账户
const futureAccountId = ref('')
const futurePassword = ref('')
const ctpAppId = ref('')
const ctpAuthCode = ref('')
const futureMode = ref('sim')
const futureTestResult = ref('')
const futureTestLoading = ref(false)

// 股票账户
  const stockAccountId = ref('')
  const stockPassword = ref('')
  const brokerId = ref('720200') // 国金证券默认券商代码
  const stockMode = ref('sim')
  const stockTestResult = ref('')
  const stockTestLoading = ref(false)

const showPwd = ref(false)
const showPassword = ref(false)
const currentAccountType = ref<'future' | 'stock'>('future')

onMounted(async () => {
  try {
    // 初始化期货账户
    const futureRes = await getAccountFuture()
    if (futureRes.data.code === 0 && futureRes.data.data) {
      futureAccountId.value = futureRes.data.data.account_id || ''
      ctpAppId.value = futureRes.data.data.ctp_app_id || ''
      ctpAuthCode.value = futureRes.data.data.ctp_auth_code || ''
      futureMode.value = futureRes.data.data.mode || 'sim'
    }
    
    // 初始化股票账户
    const stockRes = await getAccountStock()
    if (stockRes.data.code === 0 && stockRes.data.data) {
      stockAccountId.value = stockRes.data.data.account_id || ''
      brokerId.value = stockRes.data.data.broker_id || ''
      stockMode.value = stockRes.data.data.mode || 'sim'
    }
  } catch {}
})

async function testConnection(type: 'future' | 'stock') {
  if (type === 'future') {
    futureTestLoading.value = true
    futureTestResult.value = ''
    try {
      const r = await testAccountFuture(futureAccountId.value, futurePassword.value)
      futureTestResult.value = r.data.data?.connected ? 'success' : 'error'
    } catch {
      futureTestResult.value = 'error'
    } finally {
      futureTestLoading.value = false
    }
  } else {
    stockTestLoading.value = true
    stockTestResult.value = ''
    try {
      const r = await testAccountStock(stockAccountId.value, stockPassword.value)
      stockTestResult.value = r.data.data?.connected ? 'success' : 'error'
    } catch {
      stockTestResult.value = 'error'
    } finally {
      stockTestLoading.value = false
    }
  }
}

function save(type: 'future' | 'stock') {
  if (type === 'future') {
    if (!futureAccountId.value.trim()) {
      showToast('请输入快期账户')
      return
    }
    if (!futurePassword.value.trim()) {
      showToast('请输入交易密码')
      return
    }
    // 验证期货代码格式（TQSDK格式：交易所代码.合约代码）
    const futurePattern = /^[A-Z]+\.[A-Z0-9]+$/;
    if (!futurePattern.test(futureAccountId.value)) {
      showToast('请输入正确的TQSDK格式（如SHFE.cu2209）')
      return
    }
  } else {
      if (!stockAccountId.value.trim()) {
        showToast('请输入国金证券资金账号')
        return
      }
      if (!stockPassword.value.trim()) {
        showToast('请输入国金证券交易密码')
        return
      }
      // 验证资金账号格式（数字）
      const stockPattern = /^\d+$/;
      if (!stockPattern.test(stockAccountId.value)) {
        showToast('请输入正确的资金账号')
        return
      }
    }
  currentAccountType.value = type
  showPwd.value = true
}

async function onPwdConfirm(login_pwd: string) {
  showPwd.value = false
  try {
    if (currentAccountType.value === 'future') {
      const r = await putAccountFuture({
        account_id: futureAccountId.value,
        password: futurePassword.value,
        ctp_app_id: ctpAppId.value,
        ctp_auth_code: ctpAuthCode.value,
        mode: futureMode.value,
        login_pwd,
      })
      if (r.data.code === 0) {
        showToast('操作成功')
        router.replace('/profile')
      } else {
        showToast(r.data.msg || '保存失败')
      }
    } else {
      const r = await putAccountStock({
        account_id: stockAccountId.value,
        password: stockPassword.value,
        broker_id: brokerId.value,
        mode: stockMode.value,
        login_pwd,
      })
      if (r.data.code === 0) {
        showToast('操作成功')
        router.replace('/profile')
      } else {
        showToast(r.data.msg || '保存失败')
      }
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
      <div style="display: flex; gap: 8px;">
        <span class="header-icon" @click="save('stock')" data-tooltip="保存股票账户">📈</span>
        <span class="header-icon" @click="save('future')" data-tooltip="保存期货账户">💾</span>
      </div>
    </div>
    <div style="font-weight:600; color:#0f172a; margin:20px 0 12px;">股票账户 · 国金证券</div>
    <div class="card">
      <div class="modal-field">
        <div class="modal-label">资金账号</div>
        <input v-model="stockAccountId" class="modal-input" placeholder="请输入国金证券资金账号" />
      </div>
      <div class="modal-field">
        <div class="modal-label">交易密码</div>
        <div class="password-wrapper">
          <input class="modal-input" v-model="stockPassword" :type="showPassword ? 'text' : 'password'" placeholder="请输入国金证券交易密码" />
          <span class="eye-icon" @click="showPassword = !showPassword">{{ showPassword ? '🔓' : '🔒' }}</span>
        </div>
      </div>
      <div class="modal-field">
        <div class="modal-label">券商代码</div>
        <input v-model="brokerId" class="modal-input" placeholder="国金证券: 720200" disabled />
      </div>
      <div class="modal-field">
        <div class="modal-label">交易模式</div>
        <select v-model="stockMode" class="modal-select">
          <option value="sim">模拟交易</option>
          <option value="real">实盘交易</option>
        </select>
      </div>
      <div style="display: flex; align-items: center; justify-content: space-between;">
        <button class="btn-connect" :disabled="stockTestLoading" @click="testConnection('stock')">
          {{ stockTestLoading ? '测试中...' : '测试连接' }}
        </button>
        <div v-if="stockTestResult" class="connect-result" style="display: flex; align-items: center; gap: 6px;">
          <span v-if="stockTestResult === 'success'" style="font-size: 14px; color: var(--success-color);">✅</span>
          <span v-else style="font-size: 14px; color: var(--danger-color);">❌</span>
          <span>{{ stockTestResult === 'success' ? '连接成功' : '连接失败' }}</span>
        </div>
      </div>
      <div style="font-size: 14px; color: #94a3b8; margin-top: 12px;">需开通国金证券QMT权限（10万门槛）</div>
    </div>
    <div style="font-weight:600; color:#0f172a; margin:20px 0 12px;">期货账户 · 中银期货</div>
    <div class="card">
      <div class="modal-field">
        <div class="modal-label">资金账号</div>
        <input v-model="futureAccountId" class="modal-input" placeholder="请输入TQSDK格式（如SHFE.cu2209）" />
      </div>
      <div class="modal-field">
        <div class="modal-label">交易密码</div>
        <div class="password-wrapper">
          <input class="modal-input" v-model="futurePassword" :type="showPassword ? 'text' : 'password'" placeholder="请输入交易密码" />
          <span class="eye-icon" @click="showPassword = !showPassword">{{ showPassword ? '🔓' : '🔒' }}</span>
        </div>
      </div>
      <div class="modal-field">
        <div class="modal-label">CTP App ID</div>
        <input v-model="ctpAppId" class="modal-input" placeholder="ctp_001" />
      </div>
      <div class="modal-field">
        <div class="modal-label">Auth Code</div>
        <input v-model="ctpAuthCode" class="modal-input" placeholder="auth_xxx" />
      </div>
      <div class="modal-field">
        <div class="modal-label">交易模式</div>
        <select v-model="futureMode" class="modal-select">
          <option value="sim">模拟交易</option>
          <option value="real">实盘交易</option>
        </select>
      </div>
      <div style="display: flex; align-items: center; justify-content: space-between;">
        <button class="btn-connect" :disabled="futureTestLoading" @click="testConnection('future')">
          {{ futureTestLoading ? '测试中...' : '测试连接' }}
        </button>
        <div v-if="futureTestResult" class="connect-result" style="display: flex; align-items: center; gap: 6px;">
          <span v-if="futureTestResult === 'success'" style="font-size: 14px; color: var(--success-color);">✅</span>
          <span v-else style="font-size: 14px; color: var(--danger-color);">❌</span>
          <span>{{ futureTestResult === 'success' ? '连接成功' : '连接失败' }}</span>
        </div>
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
/* 头部样式 */
.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
  padding: 0 4px;
  position: sticky;
  top: 0;
  background: var(--color-bg-light);
  z-index: 10;
  padding-top: 12px;
  padding-bottom: 12px;
  margin-bottom: 16px;
  border-bottom: 1px solid var(--color-border);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
}

.header-title {
  font-size: 26px;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.5px;
}

.header-icon {
  width: 44px;
  height: 44px;
  font-size: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 16px;
  background: #f1f5f9;
  cursor: pointer;
  transition: all 0.2s;
  -webkit-tap-highlight-color: transparent;
}

.header-icon:active {
  background: #e2e8f0;
  transform: scale(0.96);
}

/* 卡片样式 */
.card {
  background: #ffffff;
  border-radius: 24px;
  padding: 20px;
  margin-bottom: 20px;
  border: 1px solid #f1f5f9;
  box-shadow: 0 4px 12px rgba(0,0,0,0.02);
  transition: all 0.3s;
}

.card:hover {
  box-shadow: 0 8px 20px rgba(0,0,0,0.04);
  transform: translateY(-2px);
}

/* 模态框字段 */
.modal-field {
  margin-bottom: 20px;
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
  padding: 12px 14px;
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  font-size: 14px;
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

.modal-input:disabled {
  background: #f1f5f9;
  color: #94a3b8;
  cursor: not-allowed;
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

/* 选择框 */
.modal-select {
  width: 100%;
  padding: 12px 14px;
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  font-size: 14px;
  background: #f8fafc;
  transition: all 0.2s;
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%2364748b' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 14px center;
  padding-right: 40px;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

.modal-select:focus {
  outline: none;
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37,99,235,0.1);
  background: white;
}

/* 连接按钮 */
.btn-connect {
  background: #2563eb;
  color: white;
  padding: 12px 24px;
  border-radius: 32px;
  font-size: 15px;
  font-weight: 600;
  border: none;
  cursor: pointer;
  transition: all 0.2s;
  -webkit-tap-highlight-color: transparent;
  box-shadow: 0 4px 12px rgba(37,99,235,0.2);
}

.btn-connect:active {
  background: #1d4ed8;
  transform: scale(0.98);
}

.btn-connect:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
}

/* 连接结果 */
.connect-result {
  font-size: 14px;
  font-weight: 500;
}

/* Safari specific styles */
@media screen and (-webkit-min-device-pixel-ratio: 0) {
  /* Fix input fields on Safari */
  input[type="text"],
  input[type="password"] {
    -webkit-appearance: none;
  }
  
  /* Improve button tap area */
  .btn-connect {
    -webkit-tap-highlight-color: transparent;
  }
  
  /* Improve scroll performance */
  /* 滚动由 .content-wrapper 处理 */
  
  /* Improve text rendering */
  .header-title {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
  
  /* Fix select dropdown */
  select {
    -webkit-appearance: none;
  }
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .header {
    margin-bottom: 20px;
  }
  
  .header-title {
    font-size: 24px;
  }
  
  .header-icon {
    width: 40px;
    height: 40px;
  }
  
  .card {
    padding: 18px;
    margin-bottom: 16px;
  }
  
  .modal-field {
    margin-bottom: 16px;
  }
  
  .modal-input {
    padding: 14px 16px;
  }
  
  .modal-select {
    padding: 14px 16px;
    padding-right: 40px;
  }
  
  .btn-connect {
    padding: 10px 20px;
    font-size: 14px;
  }
  
  .eye-icon {
    right: 16px;
    font-size: 18px;
  }
}
</style>
