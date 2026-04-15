<script setup lang="ts">
defineOptions({
  name: 'AccountBinding'
})

import { ref, onMounted, onUnmounted, onActivated, onDeactivated, computed } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, showConfirmDialog } from 'vant'
import { getAccountFuture, putAccountFuture, testAccountFuture, getAccountStock, putAccountStock, testAccountStock, deleteAccountFuture, deleteAccountStock } from '../api/user'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'
import { useLoading } from '../composables/useLoading'
import LoadingComponent from '../components/LoadingComponent.vue'

const router = useRouter()

// 加载状态管理
const { isLoading, showLoading, hideLoading, withLoading } = useLoading()

// 期货账户
const futureAccountId = ref('')
const futurePassword = ref('')
const futureCompany = ref('')
const ctpAppId = ref('')
const ctpAuthCode = ref('')
const futureTestResult = ref('')

// 股票账户
const stockAccountId = ref('')
const stockPassword = ref('')
const brokerId = ref('720200') // 券商代码
const stockTestResult = ref('')

const showPwd = ref(false)
const showStockPassword = ref(false)
const showFuturePassword = ref(false)
const currentAccountType = ref<'future' | 'stock'>('future')

// 触摸状态
const futureAccountIdTouched = ref(false)
const futurePasswordTouched = ref(false)
const stockAccountIdTouched = ref(false)
const stockPasswordTouched = ref(false)
const brokerIdTouched = ref(false)
const futureCompanyTouched = ref(false)

// 表单验证
const futureAccountIdError = computed(() => {
  const v = futureAccountId.value.trim()
  if (!v) return '请输入资金账号'
  // 验证资金账号格式（数字）
  const futurePattern = /^\d+$/;
  if (!futurePattern.test(v)) return '请输入正确的资金账号'
  return ''
})

const futurePasswordError = computed(() => {
  const v = futurePassword.value.trim()
  if (!v) return '请输入交易密码'
  if (v.length < 6) return '密码长度至少6位'
  return ''
})

const stockAccountIdError = computed(() => {
  const v = stockAccountId.value.trim()
  if (!v) return '请输入资金账号'
  // 验证资金账号格式（数字）
  const stockPattern = /^\d+$/;
  if (!stockPattern.test(v)) return '请输入正确的资金账号'
  return ''
})

const stockPasswordError = computed(() => {
  const v = stockPassword.value.trim()
  if (!v) return '请输入交易密码'
  if (v.length < 6) return '密码长度至少6位'
  return ''
})

// 显示错误信息的计算属性
const showFutureAccountIdError = computed(() => futureAccountIdTouched.value && futureAccountIdError.value)
const showFuturePasswordError = computed(() => futurePasswordTouched.value && futurePasswordError.value)
const showStockAccountIdError = computed(() => stockAccountIdTouched.value && stockAccountIdError.value)
const showStockPasswordError = computed(() => stockPasswordTouched.value && stockPasswordError.value)

onMounted(async () => {
  await loadAccountData()
})

// 组件激活时重新加载数据
onActivated(async () => {
  await loadAccountData()
})

// 组件失活时的清理
onDeactivated(() => {
  // 这里可以添加需要在组件失活时执行的逻辑
})

// 组件卸载时的清理
onUnmounted(() => {
  // 这里可以添加真正需要在组件完全卸载时执行的逻辑
})

// 加载账户数据
async function loadAccountData() {
  try {
    await withLoading(async () => {
      // 初始化期货账户
      const futureRes = await getAccountFuture()
      if (futureRes.data.code === 0 && futureRes.data.data) {
        futureAccountId.value = futureRes.data.data.account_id || ''
        futureCompany.value = futureRes.data.data.future_company || ''
        ctpAppId.value = futureRes.data.data.ctp_app_id || ''
        ctpAuthCode.value = futureRes.data.data.ctp_auth_code || ''
        // 密码字段不重新加载，因为后端出于安全考虑不返回密码
      } else {
        console.error('获取期货账户信息失败:', futureRes.data.msg)
      }
      
      // 初始化股票账户
      const stockRes = await getAccountStock()
      if (stockRes.data.code === 0 && stockRes.data.data) {
        stockAccountId.value = stockRes.data.data.account_id || ''
        brokerId.value = stockRes.data.data.broker_id || ''
        // 密码字段不重新加载，因为后端出于安全考虑不返回密码
      } else {
        console.error('获取股票账户信息失败:', stockRes.data.msg)
      }
    }, { type: 'fullscreen' })
  } catch (error) {
    console.error('加载账户数据失败:', error)
    showToast('加载失败，请稍后重试')
  }
}

async function testConnection(type: 'future' | 'stock') {
  if (type === 'future') {
    try {
      await withLoading(async () => {
        futureTestResult.value = ''
        const r = await testAccountFuture(futureAccountId.value, futurePassword.value, 'real', ctpAppId.value, ctpAuthCode.value, futureCompany.value)
        futureTestResult.value = r.data.data?.connected ? 'success' : 'error'
        if (r.data.data?.connected) {
          showToast('连接成功')
        } else {
          showToast(r.data.msg || '连接失败，请检查账号密码')
        }
      }, { message: '测试连接中...' })
    } catch (error) {
      console.error('测试期货连接失败:', error)
      futureTestResult.value = 'error'
      showToast('连接失败，请稍后重试')
    }
  } else {
    try {
      await withLoading(async () => {
        stockTestResult.value = ''
        const r = await testAccountStock(stockAccountId.value, stockPassword.value, brokerId.value)
        stockTestResult.value = r.data.data?.connected ? 'success' : 'error'
        if (r.data.data?.connected) {
          showToast('连接成功')
        } else {
          showToast('连接失败，请检查账号密码')
        }
      }, { message: '测试连接中...' })
    } catch (error) {
      console.error('测试股票连接失败:', error)
      stockTestResult.value = 'error'
      showToast('连接失败，请稍后重试')
    }
  }
}

function save(type: 'future' | 'stock') {
  if (type === 'future') {
    if (!futureAccountId.value.trim()) {
      showToast('请输入资金账号')
      return
    }
    if (!futurePassword.value.trim()) {
      showToast('请输入交易密码')
      return
    }
    // 验证资金账号格式（数字）
    const futurePattern = /^\d+$/;
    if (!futurePattern.test(futureAccountId.value)) {
      showToast('请输入正确的资金账号')
      return
    }
  } else {
      if (!stockAccountId.value.trim()) {
        showToast('请输入资金账号')
        return
      }
      if (!stockPassword.value.trim()) {
        showToast('请输入交易密码')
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
    await withLoading(async () => {
      if (currentAccountType.value === 'future') {
        const r = await putAccountFuture({
          account_id: futureAccountId.value,
          password: futurePassword.value,
          ctp_app_id: ctpAppId.value,
          ctp_auth_code: ctpAuthCode.value,
          mode: 'real',
          login_pwd,
          future_company: futureCompany.value,
        })
        if (r.data.code === 0) {
          showToast('操作成功')
          // 重新加载账户数据，确保状态更新
          await loadAccountData()
          router.replace('/profile')
        } else {
          showToast(r.data.msg || '保存失败')
        }
      } else {
        const r = await putAccountStock({
          account_id: stockAccountId.value,
          password: stockPassword.value,
          broker_id: brokerId.value,
          mode: 'real',
          login_pwd,
        })
        if (r.data.code === 0) {
          showToast('操作成功')
          // 重新加载账户数据，确保状态更新
          await loadAccountData()
          router.replace('/profile')
        } else {
          showToast(r.data.msg || '保存失败')
        }
      }
    }, { message: '保存账户信息中...' })
  } catch (error) {
    console.error('保存账户信息失败:', error)
    showToast('请求失败，请稍后重试')
  }
}

async function unbindAccount(type: 'future' | 'stock') {
  try {
    await showConfirmDialog({
      title: '解除绑定',
      message: `确定要解除${type === 'future' ? '期货' : '股票'}账户绑定吗？`,
      confirmButtonText: '确定',
      cancelButtonText: '取消',
    })
    
    await withLoading(async () => {
      let r
      if (type === 'future') {
        r = await deleteAccountFuture()
      } else {
        r = await deleteAccountStock()
      }
      
      if (r.data.code === 0) {
        showToast('解除绑定成功')
        // 重新加载账户数据，确保状态更新
        await loadAccountData()
      } else {
        showToast(r.data.msg || '解除绑定失败')
      }
    }, { message: '解除绑定中...' })
  } catch (error) {
    if (error !== 'cancel') {
      console.error('解除绑定失败:', error)
      showToast('请求失败，请稍后重试')
    }
  }
}
</script>

<template>
  <div class="page">
    <div class="header">
      <span class="header-icon" @click="router.replace('/profile')">←</span>
      <span class="header-title">账户绑定</span>
      <span></span>
    </div>
    
    <!-- 加载状态 -->
    <LoadingComponent v-if="isLoading" text="加载账户信息..." />
    
    <div class="account-title">股票账户</div>
    <div class="card">
      <div class="modal-field">
        <div class="modal-label">券商代码</div>
        <input v-model="brokerId" class="modal-input" placeholder="请输入券商代码" @blur="brokerIdTouched = true" autocomplete="new-password" />
      </div>
      <div class="modal-field">
        <div class="modal-label">资金账号</div>
        <input v-model="stockAccountId" class="modal-input" :class="{ 'input-error': showStockAccountIdError }" placeholder="请输入资金账号" @blur="stockAccountIdTouched = true" autocomplete="new-password" />
        <p v-if="showStockAccountIdError" class="error-message">{{ stockAccountIdError }}</p>
      </div>
      <div class="modal-field">
        <div class="modal-label">交易密码</div>
        <div class="password-wrapper">
          <input class="modal-input" :class="{ 'input-error': showStockPasswordError }" v-model="stockPassword" :type="showStockPassword ? 'text' : 'password'" placeholder="请输入交易密码" @blur="stockPasswordTouched = true" autocomplete="new-password" />
          <span class="eye-icon" @click="showStockPassword = !showStockPassword">{{ showStockPassword ? '🙉' : '🙈' }}</span>
        </div>
        <p v-if="showStockPasswordError" class="error-message">{{ stockPasswordError }}</p>
      </div>
      <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap;">
          <button v-if="!stockAccountId" class="btn-connect" @click="testConnection('stock')">
            测试连接
          </button>
          <button v-else class="btn-unbind" @click="unbindAccount('stock')">
            解除绑定
          </button>
          <button class="btn-save" @click="save('stock')">
            保存
          </button>
          <div v-if="stockTestResult" class="connect-result" style="display: flex; align-items: center; gap: 6px;">
            <span v-if="stockTestResult === 'success'" style="font-size: 14px; color: var(--success-color);">✅</span>
            <span v-else style="font-size: 14px; color: var(--danger-color);">❌</span>
            <span>{{ stockTestResult === 'success' ? '连接成功' : '连接失败' }}</span>
          </div>
        </div>
      <div class="info-text">需开通券商QMT权限（具体要求请咨询您的券商）</div>
    </div>
    <div class="account-title">期货账户</div>
    <div class="card">
      <div class="modal-field">
        <div class="modal-label">期货公司</div>
        <input v-model="futureCompany" class="modal-input" placeholder="请输入期货公司" @blur="futureCompanyTouched = true" autocomplete="new-password" />
      </div>
      <div class="modal-field">
        <div class="modal-label">资金账号</div>
        <input v-model="futureAccountId" class="modal-input" :class="{ 'input-error': showFutureAccountIdError }" placeholder="请输入资金账号" @blur="futureAccountIdTouched = true" autocomplete="new-password" />
        <p v-if="showFutureAccountIdError" class="error-message">{{ futureAccountIdError }}</p>
      </div>
      <div class="modal-field">
        <div class="modal-label">交易密码</div>
        <div class="password-wrapper">
          <input class="modal-input" :class="{ 'input-error': showFuturePasswordError }" v-model="futurePassword" :type="showFuturePassword ? 'text' : 'password'" placeholder="请输入交易密码" @blur="futurePasswordTouched = true" autocomplete="new-password" />
          <span class="eye-icon" @click="showFuturePassword = !showFuturePassword">{{ showFuturePassword ? '🙉' : '🙈' }}</span>
        </div>
        <p v-if="showFuturePasswordError" class="error-message">{{ futurePasswordError }}</p>
      </div>
      <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap;">
          <button v-if="!futureAccountId" class="btn-connect" @click="testConnection('future')">
            测试连接
          </button>
          <button v-else class="btn-unbind" @click="unbindAccount('future')">
            解除绑定
          </button>
          <button class="btn-save" @click="save('future')">
            保存
          </button>
          <div v-if="futureTestResult" class="connect-result" style="display: flex; align-items: center; gap: 6px;">
            <span v-if="futureTestResult === 'success'" style="font-size: 14px; color: var(--success-color);">✅</span>
            <span v-else style="font-size: 14px; color: var(--danger-color);">❌</span>
            <span>{{ futureTestResult === 'success' ? '连接成功' : '连接失败' }}</span>
          </div>
        </div>
      <div class="info-text">使用天勤量化（TQSDK）进行交易，无需CTP参数</div>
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
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: 100;
  width: 100%;
  max-width: 390px;
  margin: 0 auto;
  flex-shrink: 0;
  transition: all var(--transition-normal);
  background: var(--color-bg-overlay);
  backdrop-filter: blur(20px) saturate(180%);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  box-shadow: var(--shadow-header);
  border-bottom: 1px solid rgba(0, 0, 0, 0.05);
  padding: var(--space-md);
  padding-top: calc(var(--space-md) + var(--safe-area-inset-top));
}

.header-title {
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
  letter-spacing: -0.5px;
  background: linear-gradient(145deg, var(--color-primary), var(--color-primary-accent));
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  transition: all var(--transition-normal);
}

.header-icon {
  font-size: var(--font-size-xl);
  color: var(--color-text-light);
  width: 44px;
  height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-md);
  background: var(--color-bg-lighter);
  cursor: pointer;
  transition: all var(--transition-normal);
  box-shadow: var(--shadow-sm);
  -webkit-tap-highlight-color: transparent;
}

.header-icon:hover {
  background: var(--color-border);
  transform: translateY(-1px);
  box-shadow: var(--shadow-md);
}

.header-icon:active {
  background: var(--color-border-dark);
  transform: scale(0.96);
  box-shadow: var(--shadow-sm);
}

/* 卡片样式 */
.card {
  background: var(--color-bg-white);
  border-radius: 16px;
  padding: 16px;
  margin-bottom: 16px;
  border: 1px solid #f0f4fa;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  transition: all 0.2s ease;
  position: relative;
  overflow: hidden;
}

.card::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 3px;
  background: linear-gradient(90deg, var(--color-primary), var(--color-primary-accent));
  transform: scaleX(0);
  transition: transform var(--transition-normal);
}

.card:hover {
  box-shadow: var(--shadow-card-hover);
  transform: translateY(-2px);
}

.card:hover::before {
  transform: scaleX(1);
}

/* 账户标题 */
.account-title {
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin: var(--space-lg) 0 var(--space-md);
  font-size: var(--font-size-lg);
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.account-title::before {
  content: '';
  width: 4px;
  height: 20px;
  background: linear-gradient(180deg, var(--color-primary), var(--color-primary-accent));
  border-radius: var(--radius-full);
}

/* 模态框字段 */
.modal-field {
  margin-bottom: 14px;
}

.modal-label {
  font-size: 13px;
  color: #64748b;
  margin-bottom: 6px;
  font-weight: 500;
  display: block;
  transition: color 0.2s ease;
}

.modal-input {
  width: 100%;
  padding: 12px 14px;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  font-size: 14px;
  background: #ffffff;
  transition: all 0.2s ease;
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.02);
  position: relative;
  z-index: 1;
}

.modal-input:focus {
  outline: none;
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px var(--color-primary-glow), inset 0 2px 4px rgba(0, 0, 0, 0.02);
  background: var(--color-bg-white);
  transform: translateY(-1px);
}

.modal-input:disabled {
  background: var(--color-bg-light);
  color: var(--color-text-muted);
  cursor: not-allowed;
  border-color: var(--color-border-light);
}

/* 密码包装器 */
.password-wrapper {
  position: relative;
}

.eye-icon {
  position: absolute;
  right: var(--space-lg);
  top: 50%;
  transform: translateY(-50%);
  font-size: var(--font-size-lg);
  color: var(--color-text-muted);
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
  transition: all var(--transition-normal);
  z-index: 2;
  padding: var(--space-xs);
  border-radius: 50%;
}

.eye-icon:hover {
  background: var(--color-bg-light);
  color: var(--color-primary);
  transform: translateY(-50%) scale(1.1);
}

.eye-icon:active {
  background: var(--color-border);
  transform: translateY(-50%) scale(0.9);
}

/* 选择框 */
.modal-select {
  width: 100%;
  padding: var(--space-md) var(--space-lg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  font-size: var(--font-size-md);
  background: #ffffff;
  transition: all var(--transition-normal);
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%2364748b' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 12px center;
  padding-right: 36px;
  font-family: var(--font-family);
  box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.02);
  position: relative;
  z-index: 1;
  cursor: pointer;
}

.modal-select:focus {
  outline: none;
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px var(--color-primary-glow), inset 0 2px 4px rgba(0, 0, 0, 0.02);
  background: var(--color-bg-white);
  transform: translateY(-1px);
}

.modal-select:disabled {
  background: var(--color-bg-light);
  color: var(--color-text-muted);
  cursor: not-allowed;
  border-color: var(--color-border-light);
}

/* 连接按钮 */
.btn-connect {
  background: #ffffff;
  color: #2563eb;
  padding: 10px 16px;
  border-radius: 12px;
  font-size: 13px;
  font-weight: 600;
  line-height: 1;
  border: 1px solid #2563eb;
  cursor: pointer;
  transition: all 0.2s ease;
  -webkit-tap-highlight-color: transparent;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.04);
  position: relative;
  overflow: hidden;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 36px;
  box-sizing: border-box;
  vertical-align: middle;
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

.btn-connect:hover {
  background: #eef2ff;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.2);
}

.btn-connect:active {
  background: #2563eb;
  color: white;
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.3);
  transform: scale(0.98);
}

.btn-connect:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
  background: #f8fafc;
  border-color: #e2e8f0;
  color: #64748b;
}

/* 保存按钮 */
.btn-save {
  background: linear-gradient(135deg, #2563eb, #1d4ed8);
  color: white;
  padding: 10px 16px;
  border-radius: 12px;
  font-size: 13px;
  font-weight: 600;
  line-height: 1;
  border: 1px solid transparent;
  cursor: pointer;
  transition: all 0.2s ease;
  -webkit-tap-highlight-color: transparent;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.04);
  position: relative;
  overflow: hidden;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 36px;
  box-sizing: border-box;
  vertical-align: middle;
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

.btn-save:hover {
  background: linear-gradient(135deg, #1d4ed8, #1e40af);
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.2);
}

.btn-save:active {
  background: linear-gradient(135deg, #1e40af, #1e3a8a);
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.3);
  transform: scale(0.98);
}

/* 解除绑定按钮 */
.btn-unbind {
  background: #ffffff;
  color: #ef4444;
  padding: 10px 16px;
  border-radius: 12px;
  font-size: 13px;
  font-weight: 600;
  line-height: 1;
  border: 1px solid #ef4444;
  cursor: pointer;
  transition: all 0.2s ease;
  -webkit-tap-highlight-color: transparent;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.04);
  position: relative;
  overflow: hidden;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 36px;
  box-sizing: border-box;
  vertical-align: middle;
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

.btn-unbind:hover {
  background: #fef2f2;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(239, 68, 68, 0.2);
}

.btn-unbind:active {
  background: #ef4444;
  color: white;
  box-shadow: 0 4px 12px rgba(239, 68, 68, 0.3);
  transform: scale(0.98);
}

.btn-unbind:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
  background: #f8fafc;
  border-color: #e2e8f0;
  color: #64748b;
}

/* 连接结果 */
.connect-result {
  font-size: 12px;
  font-weight: 500;
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border-radius: 20px;
  background: #f8fafc;
  transition: all 0.2s ease;
}

.connect-result.success {
  background: rgba(16, 185, 129, 0.1);
  color: #10b981;
}

.connect-result.error {
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
}

/* 提示信息 */
.info-text {
  font-size: 12px;
  color: #64748b;
  margin-top: 10px;
  padding: 8px 12px;
  background: #f8fafc;
  border-radius: 8px;
  border-left: 3px solid #2563eb;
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

/* Safari specific styles */
@media screen and (-webkit-min-device-pixel-ratio: 0) {
  /* Fix input fields on Safari */
  input[type="text"],
  input[type="password"] {
    -webkit-appearance: none;
  }
  
  /* Improve button tap area */
  .btn-connect,
  .header-icon,
  .eye-icon {
    -webkit-tap-highlight-color: transparent;
  }
  
  /* Improve scroll performance */
  .page {
    -webkit-overflow-scrolling: touch;
  }
  
  /* Improve text rendering */
  .header-title,
  .account-title {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
  
  /* Fix select dropdown */
  select {
    -webkit-appearance: none;
  }
}

/* 页面布局 */
.page {
  min-height: 100%;
  padding: var(--space-lg);
  background: var(--color-bg);
  font-family: var(--font-family);
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .header {
    margin-bottom: var(--space-lg);
  }
  
  .header-title {
    font-size: var(--font-size-2xl);
  }
  
  .header-icon {
    width: 40px;
    height: 40px;
  }
  
  .page {
    padding: var(--space-md);
  }
  
  .account-title {
    font-size: var(--font-size-md);
    margin: var(--space-md) 0 var(--space-sm);
  }
  
  .card {
    padding: var(--space-lg);
    margin-bottom: var(--space-md);
  }
  
  .modal-field {
    margin-bottom: var(--space-md);
  }
  
  .modal-input {
    padding: var(--space-md);
  }
  
  .modal-select {
    padding: var(--space-md);
    padding-right: 40px;
  }
  
  .btn-connect {
    padding: var(--space-sm) var(--space-md);
    font-size: var(--font-size-sm);
  }
  
  .eye-icon {
    right: var(--space-md);
    font-size: var(--font-size-md);
  }
  
  .info-text {
    font-size: var(--font-size-xs);
    padding: var(--space-xs) var(--space-sm);
  }
}
</style>
