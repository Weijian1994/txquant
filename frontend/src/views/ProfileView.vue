<script setup lang="ts">
import { ref, onMounted, computed, inject, watch } from 'vue'
import { useRouter } from 'vue-router'
import { showToast } from 'vant'
import { useUserStore } from '../stores/user'
import {
  getAccountFuture,
  getAccountStock,
  getComplianceFuture,
  getComplianceStock,
  getMe,
  postComplianceReport,
  postComplianceStockReport,
  postComplianceAgreement,
  postComplianceStockAgreement,
  postComplianceTestRecord,
  postComplianceStockTestRecord,
  postComplianceConfirmation,
  postComplianceStockConfirmation,
  postAvatar,
  putUsername,
  putAuthPassword,
} from '../api/user'
import { useLoading } from '../composables/useLoading'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'

const router = useRouter()
const userStore = useUserStore()
const modal = inject('modal')

// 加载状态管理
const { showLoading, hideLoading, withLoading } = useLoading()

const accountFuture = ref<{ account_id: string; mode: string } | null>(null)
const accountStock = ref<{ account_id: string; mode: string } | null>(null)
const compliance = ref<Record<string, unknown>>({})
const complianceStock = ref<Record<string, unknown>>({})
const showPwd = ref(false)
const pwdAction = ref<'username' | 'password' | ''>('')
const avatarUrl = ref<string | null>(null)
const usernameDisplay = ref('alex')
const newUsername = ref('')
const showUsernameDialog = ref(false)
const showPasswordDialog = ref(false)
const showOldPwd = ref(false)
const showNewPwd = ref(false)
const showConfirmPwd = ref(false)
const oldPwd = ref('')
const newPwd = ref('')
const confirmPwd = ref('')
const complianceTab = ref<'stock' | 'future'>('future')
const showTestRecordModal = ref(false)
const testRecordForm = ref({ testDate: '', testDesc: '' })
const testRecordFile = ref<File | null>(null)
const showConfirmationModal = ref(false)
const confirmationFile = ref<File | null>(null)
const showReportModal = ref(false)
const showAgreementModal = ref(false)
const reportForm = ref({
  broker: '',
  account: '',
  software_name: '',
  software_version: '',
  developer: '',
  strategy_desc: '',
})
const agreementChecked = ref(false)

// 缓存计算结果
const bindingCount = computed(() => {
  const future = accountFuture.value?.account_id ? 1 : 0
  const stock = accountStock.value?.account_id ? 1 : 0
  return `已配置 ${future + stock}/2`
})

const complianceStatusText = computed(() => {
  const s = compliance.value.status as string
  if (s === 'submitted') return '已提交'
  if (s === 'confirmed') return '已确认'
  return '待提交'
})

const reportData = computed(() => compliance.value.report_data as Record<string, string> | undefined)
const hasReportData = computed(() => !!reportData.value)
const agreementSigned = computed(() => !!compliance.value.agreement_signed)
const hasTestRecord = computed(() => !!compliance.value.test_record_file)
const hasConfirmation = computed(() => !!compliance.value.confirmation_file)

// 股票合规相关计算属性
const reportDataStock = computed(() => complianceStock.value.report_data as Record<string, string> | undefined)
const hasReportDataStock = computed(() => !!reportDataStock.value)
const agreementSignedStock = computed(() => !!complianceStock.value.agreement_signed)
const hasTestRecordStock = computed(() => !!complianceStock.value.test_record_file)
const hasConfirmationStock = computed(() => !!complianceStock.value.confirmation_file)

// 股票合规报告表单
const reportFormStock = ref({
  broker: '',
  account: '',
  software_name: '',
  software_version: '',
  developer: '',
  strategy_desc: '',
})
const showReportModalStock = ref(false)
const showAgreementModalStock = ref(false)
const showTestRecordModalStock = ref(false)
const showConfirmationModalStock = ref(false)
const testRecordFormStock = ref({ testDate: '', testDesc: '' })
const testRecordFileStock = ref<File | null>(null)
const confirmationFileStock = ref<File | null>(null)
const agreementCheckedStock = ref(false)

onMounted(async () => {
  try {
    // 尝试从本地存储获取缓存数据
    const cachedData = localStorage.getItem('profileData')
    if (cachedData) {
      const data = JSON.parse(cachedData)
      if (data.timestamp && Date.now() - data.timestamp < 5 * 60 * 1000) { // 5分钟缓存
        usernameDisplay.value = data.username || 'alex'
        avatarUrl.value = data.avatar
        accountFuture.value = data.accountFuture
        accountStock.value = data.accountStock
        compliance.value = data.compliance
        complianceStock.value = data.complianceStock
      } else {
        // 缓存过期，重新请求
        await loadProfileData()
      }
    } else {
      // 无缓存，首次请求
      await loadProfileData()
    }
  } catch (error) {
    console.error('加载个人资料失败:', error)
    // 加载失败时尝试重新请求
    await loadProfileData()
  }
})

async function loadProfileData() {
  try {
    await withLoading(async () => {
      // 并行请求数据，提高加载速度
      const [meRes, accountFutureRes, accountStockRes, complianceRes, complianceStockRes] = await Promise.all([
        getMe(),
        getAccountFuture(),
        getAccountStock(),
        getComplianceFuture(),
        getComplianceStock()
      ])
      
      if (meRes.data.code === 0 && meRes.data.data) {
        usernameDisplay.value = meRes.data.data.username || 'alex'
        if (meRes.data.data.avatar) avatarUrl.value = meRes.data.data.avatar
      }
      
      if (accountFutureRes.data.code === 0 && accountFutureRes.data.data) {
        accountFuture.value = accountFutureRes.data.data
      }
      
      if (accountStockRes.data.code === 0 && accountStockRes.data.data) {
        accountStock.value = accountStockRes.data.data
      }
      
      if (complianceRes.data.code === 0 && complianceRes.data.data) {
        compliance.value = complianceRes.data.data as Record<string, unknown>
      }
      
      if (complianceStockRes.data.code === 0 && complianceStockRes.data.data) {
        complianceStock.value = complianceStockRes.data.data as Record<string, unknown>
      }
      
      // 缓存数据到本地存储
      const profileData = {
        timestamp: Date.now(),
        username: usernameDisplay.value,
        avatar: avatarUrl.value,
        accountFuture: accountFuture.value,
        accountStock: accountStock.value,
        compliance: compliance.value,
        complianceStock: complianceStock.value
      }
      localStorage.setItem('profileData', JSON.stringify(profileData))
    })
  } catch (error) {
    console.error('加载个人资料失败:', error)
  }
}

async function refreshCompliance() {
  try {
    const r = await getComplianceFuture()
    if (r.data.code === 0 && r.data.data) {
      compliance.value = r.data.data as Record<string, unknown>
      // 更新本地缓存
      updateLocalCache()
    }
  } catch {}
}

async function refreshComplianceStock() {
  try {
    const r = await getComplianceStock()
    if (r.data.code === 0 && r.data.data) {
      complianceStock.value = r.data.data as Record<string, unknown>
      // 更新本地缓存
      updateLocalCache()
    }
  } catch {}
}

function updateLocalCache() {
  // 更新本地缓存
  const profileData = {
    timestamp: Date.now(),
    username: usernameDisplay.value,
    avatar: avatarUrl.value,
    accountFuture: accountFuture.value,
    accountStock: accountStock.value,
    compliance: compliance.value,
    complianceStock: complianceStock.value
  }
  localStorage.setItem('profileData', JSON.stringify(profileData))
}

function goBinding() {
  router.push('/account-binding')
}

function onStockComplianceTab() {
  complianceTab.value = 'stock'
}

function openReportModal() {
  if (reportData.value) {
    reportForm.value = {
      broker: reportData.value.broker || '',
      account: reportData.value.account || '',
      software_name: reportData.value.software_name || '',
      software_version: reportData.value.software_version || '',
      developer: reportData.value.developer || '',
      strategy_desc: reportData.value.strategy_desc || '',
    }
  } else {
    reportForm.value = { broker: '', account: '', software_name: '', software_version: '', developer: '', strategy_desc: '' }
  }
  showReportModal.value = true
}

function openReportModalStock() {
  if (reportDataStock.value) {
    reportFormStock.value = {
      broker: reportDataStock.value.broker || '',
      account: reportDataStock.value.account || '',
      software_name: reportDataStock.value.software_name || '',
      software_version: reportDataStock.value.software_version || '',
      developer: reportDataStock.value.developer || '',
      strategy_desc: reportDataStock.value.strategy_desc || '',
    }
  } else {
    reportFormStock.value = { broker: '', account: '', software_name: '', software_version: '', developer: '', strategy_desc: '' }
  }
  showReportModalStock.value = true
}

function openAgreementModal() {
  showAgreementModal.value = true
}

function openAgreementModalStock() {
  showAgreementModalStock.value = true
}

async function submitReport() {
  const f = reportForm.value
  if (!f.broker?.trim() || !f.account?.trim() || !f.software_name?.trim()) {
    showToast('请填写必填项：经纪商、账户、软件名称')
    return
  }
  try {
    await withLoading(async () => {
      const r = await postComplianceReport(f)
      if (r.data.code === 0) {
        showReportModal.value = false
        showToast('报告已提交')
        await refreshCompliance()
      } else showToast(r.data.msg || '提交失败')
    }, { message: '提交报告中...' })
  } catch (error) {
    console.error('提交报告失败:', error)
    showToast('提交失败')
  }
}

async function submitReportStock() {
  const f = reportFormStock.value
  if (!f.broker?.trim() || !f.account?.trim() || !f.software_name?.trim()) {
    showToast('请填写必填项：经纪商、账户、软件名称')
    return
  }
  try {
    await withLoading(async () => {
      const r = await postComplianceStockReport(f)
      if (r.data.code === 0) {
        showReportModalStock.value = false
        showToast('报告已提交')
        await refreshComplianceStock()
      } else showToast(r.data.msg || '提交失败')
    }, { message: '提交报告中...' })
  } catch (error) {
    console.error('提交报告失败:', error)
    showToast('提交失败')
  }
}

async function submitAgreement() {
  if (!agreementChecked.value) {
    showToast('请先勾选同意协议')
    return
  }
  try {
    await withLoading(async () => {
      const r = await postComplianceAgreement()
      if (r.data.code === 0) {
        showAgreementModal.value = false
        agreementChecked.value = false
        showToast('签署成功')
        await refreshCompliance()
      } else showToast(r.data.msg || '签署失败')
    }, { message: '签署协议中...' })
  } catch (error) {
    console.error('签署协议失败:', error)
    showToast('签署失败')
  }
}

async function submitAgreementStock() {
  if (!agreementCheckedStock.value) {
    showToast('请先勾选同意协议')
    return
  }
  try {
    await withLoading(async () => {
      const r = await postComplianceStockAgreement()
      if (r.data.code === 0) {
        showAgreementModalStock.value = false
        agreementCheckedStock.value = false
        showToast('签署成功')
        await refreshComplianceStock()
      } else showToast(r.data.msg || '签署失败')
    }, { message: '签署协议中...' })
  } catch (error) {
    console.error('签署协议失败:', error)
    showToast('签署失败')
  }
}

function goBacktest() {
  router.push('/backtest')
}

function logout() {
  userStore.logout()
  router.replace('/login')
}

function openPasswordFor(action: 'username' | 'password') {
  pwdAction.value = action
  if (action === 'username') {
    newUsername.value = usernameDisplay.value
    showUsernameDialog.value = true
  } else {
    oldPwd.value = ''
    newPwd.value = ''
    confirmPwd.value = ''
    showPasswordDialog.value = true
  }
}

async function onAvatarChange(e: Event) {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return
  if (file.size > 2 * 1024 * 1024) {
    showToast('头像大小不能超过 2MB')
    target.value = ''
    return
  }
  target.value = ''
  try {
    await withLoading(async () => {
      const r = await postAvatar(file)
      if (r.data.code === 0 && r.data.data?.avatar) {
        avatarUrl.value = r.data.data.avatar
        showToast('头像已更新')
      } else {
        showToast(r.data.msg || '上传失败')
      }
    }, { message: '上传头像中...' })
  } catch (error) {
    console.error('上传头像失败:', error)
    showToast('上传失败')
  }
}

const pendingUsernameSubmit = ref('')

// 监听弹窗显示状态
watch([showUsernameDialog, showPasswordDialog, showTestRecordModal, showConfirmationModal, showReportModal, showAgreementModal], (values) => {
  const anyModalVisible = values.some(v => v)
  if (anyModalVisible) {
    modal?.show()
  } else {
    modal?.hide()
  }
})

function submitUsernameGoPwd() {
  const name = newUsername.value.trim()
  if (!name) {
    showToast('请输入新用户名')
    return
  }
  if (name.length < 4) {
    showToast('用户名长度至少为4个字符')
    return
  }
  pendingUsernameSubmit.value = name
  showUsernameDialog.value = false
  showPwd.value = true
  pwdAction.value = 'username'
}

async function onPwdConfirm(password: string) {
  showPwd.value = false
  if (pwdAction.value === 'username') {
    const name = pendingUsernameSubmit.value
    pwdAction.value = ''
    if (!name) return
    try {
      await withLoading(async () => {
        const r = await putUsername(name, password)
        if (r.data.code === 0) {
          usernameDisplay.value = name
          showToast('操作成功')
        } else showToast(r.data.msg || '修改失败')
      }, { message: '修改用户名中...' })
    } catch (error) {
      console.error('修改用户名失败:', error)
      showToast('修改失败')
    }
  } else {
    pwdAction.value = ''
  }
}

async function submitPasswordChange() {
  if (newPwd.value !== confirmPwd.value) {
    showToast('两次新密码不一致')
    return
  }
  if (!oldPwd.value || !newPwd.value || !confirmPwd.value) {
    showToast('请填写完整')
    return
  }
  
  // 密码强度验证
  if (newPwd.value.length < 8) {
    showToast('新密码长度至少为8个字符')
    return
  }
  if (!/[A-Z]/.test(newPwd.value)) {
    showToast('新密码必须包含至少一个大写字母')
    return
  }
  if (!/[a-z]/.test(newPwd.value)) {
    showToast('新密码必须包含至少一个小写字母')
    return
  }
  if (!/[0-9]/.test(newPwd.value)) {
    showToast('新密码必须包含至少一个数字')
    return
  }
  
  try {
    await withLoading(async () => {
      const r = await putAuthPassword(oldPwd.value, newPwd.value, oldPwd.value)
      if (r.data.code === 0) {
        showPasswordDialog.value = false
        showToast('密码已修改')
      } else showToast(r.data.msg || '修改失败')
    }, { message: '修改密码中...' })
  } catch (error) {
    console.error('修改密码失败:', error)
    showToast('修改失败')
  }
}

function openTestRecordModal() {
  testRecordForm.value = { testDate: new Date().toISOString().slice(0, 10), testDesc: '' }
  testRecordFile.value = null
  showTestRecordModal.value = true
}

function openTestRecordModalStock() {
  testRecordFormStock.value = { testDate: new Date().toISOString().slice(0, 10), testDesc: '' }
  testRecordFileStock.value = null
  showTestRecordModalStock.value = true
}

function onTestRecordFileChange(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (file) testRecordFile.value = file
  ;(e.target as HTMLInputElement).value = ''
}

function onTestRecordFileChangeStock(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (file) testRecordFileStock.value = file
  ;(e.target as HTMLInputElement).value = ''
}

async function submitTestRecord() {
  if (!testRecordFile.value) {
    showToast('请选择要上传的文件')
    return
  }
  try {
    await withLoading(async () => {
      const r = await postComplianceTestRecord(testRecordFile.value)
      if (r.data.code === 0) {
        showTestRecordModal.value = false
        showToast('测试记录已上传')
        await refreshCompliance()
      } else showToast(r.data.msg || '上传失败')
    }, { message: '上传测试记录中...' })
  } catch (error) {
    console.error('上传测试记录失败:', error)
    showToast('上传失败')
  }
}

async function submitTestRecordStock() {
  if (!testRecordFileStock.value) {
    showToast('请选择要上传的文件')
    return
  }
  try {
    await withLoading(async () => {
      const r = await postComplianceStockTestRecord(testRecordFileStock.value)
      if (r.data.code === 0) {
        showTestRecordModalStock.value = false
        showToast('测试记录已上传')
        await refreshComplianceStock()
      } else showToast(r.data.msg || '上传失败')
    }, { message: '上传测试记录中...' })
  } catch (error) {
    console.error('上传测试记录失败:', error)
    showToast('上传失败')
  }
}

function openConfirmationModal() {
  confirmationFile.value = null
  showConfirmationModal.value = true
}

function openConfirmationModalStock() {
  confirmationFileStock.value = null
  showConfirmationModalStock.value = true
}

function onConfirmationFileChange(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (file) confirmationFile.value = file
  ;(e.target as HTMLInputElement).value = ''
}

function onConfirmationFileChangeStock(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (file) confirmationFileStock.value = file
  ;(e.target as HTMLInputElement).value = ''
}

async function submitConfirmation() {
  if (!confirmationFile.value) {
    showToast('请选择要上传的文件')
    return
  }
  try {
    await withLoading(async () => {
      const r = await postComplianceConfirmation(confirmationFile.value)
      if (r.data.code === 0) {
        showConfirmationModal.value = false
        showToast('确认函已上传，合规状态更新')
        await refreshCompliance()
      } else showToast(r.data.msg || '上传失败')
    }, { message: '上传确认函中...' })
  } catch (error) {
    console.error('上传确认函失败:', error)
    showToast('上传失败')
  }
}

async function submitConfirmationStock() {
  if (!confirmationFileStock.value) {
    showToast('请选择要上传的文件')
    return
  }
  try {
    await withLoading(async () => {
      const r = await postComplianceStockConfirmation(confirmationFileStock.value)
      if (r.data.code === 0) {
        showConfirmationModalStock.value = false
        showToast('确认函已上传，合规状态更新')
        await refreshComplianceStock()
      } else showToast(r.data.msg || '上传失败')
    }, { message: '上传确认函中...' })
  } catch (error) {
    console.error('上传确认函失败:', error)
    showToast('上传失败')
  }
}
</script>

<template>
  <div class="page">
    <div class="header">
      <span class="header-icon" @click="router.replace('/home')">←</span>
      <span class="header-title">我的</span>
      <span />
    </div>
    <div class="avatar-section">
      <label class="avatar-wrap">
        <div class="avatar" :style="avatarUrl ? { backgroundImage: `url(${avatarUrl})`, backgroundSize: 'cover' } : {}">
          {{ avatarUrl ? '' : '👨‍💼' }}
          <span class="avatar-overlay">点击上传</span>
        </div>
        <input type="file" accept="image/*" class="hidden" @change="onAvatarChange" />
      </label>
      <div class="user-info">
        <div class="user-name-row">
          <span class="user-name">{{ usernameDisplay }}</span>
          <span class="edit-icon" @click="openPasswordFor('username')">✎</span>
        </div>
        <div class="muted">个人账号</div>
      </div>
    </div>
    <div class="card" style="border: 1px solid #e2e8f0;">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
        <span style="font-weight:600; color:#0f172a;">🔒 账户绑定</span>
        <span class="muted">{{ bindingCount }}</span>
      </div>
      <div style="display: flex; justify-content: space-between; padding: 8px 0; border-bottom: 1px solid #f1f5f9;">
        <span class="muted">股票 · 国金证券</span>
        <span :class="accountStock?.account_id ? 'ok' : 'muted'">
          {{ accountStock?.account_id ? '已绑定' : '未绑定' }}
        </span>
      </div>
      <div style="display: flex; justify-content: space-between; padding: 8px 0;">
        <span class="muted">期货 · 中银期货</span>
        <span :class="accountFuture?.account_id ? 'ok' : 'muted'">
          {{ accountFuture?.account_id ? '已绑定' : '未绑定' }}
        </span>
      </div>
      <button class="btn-secondary" style="margin-top: 14px; width:100%;" @click="goBinding">管理账户</button>
    </div>
    <div class="compliance-tabs">
      <div class="compliance-tab" :class="{ active: complianceTab === 'stock' }" @click="onStockComplianceTab">股票合规</div>
      <div class="compliance-tab" :class="{ active: complianceTab === 'future' }" @click="complianceTab = 'future'">期货合规</div>
    </div>
    <div v-show="complianceTab === 'future'" class="compliance-menu">
      <div class="card" style="border-left: 4px solid #f59e0b;">
        <div style="display: flex; justify-content: space-between;">
          <span style="color:#0f172a;">合规状态（期货）</span>
          <span class="status-badge">{{ complianceStatusText }}</span>
        </div>
      </div>
      <div class="menu-item" @click="openReportModal"><span class="menu-left">📄 程序化交易报告</span><span class="menu-right">{{ hasReportData ? '已填写' : '去填写' }}</span></div>
      <div class="menu-item" @click="openAgreementModal"><span class="menu-left">✍️ 委托协议签署</span><span class="menu-right">{{ agreementSigned ? '已签署' : '未签署' }}</span></div>
      <div class="menu-item" @click="openTestRecordModal"><span class="menu-left">📎 上传测试记录</span><span class="menu-right">{{ hasTestRecord ? '已上传' : '0个文件' }}</span></div>
      <div class="menu-item" @click="openConfirmationModal"><span class="menu-left">📁 上传确认函</span><span class="menu-right">{{ hasConfirmation ? '已上传' : '未上传' }}</span></div>
    </div>
    <div v-show="complianceTab === 'stock'" class="compliance-menu">
      <div class="card" style="border-left: 4px solid #10b981;">
        <div style="display: flex; justify-content: space-between;">
          <span style="color:#0f172a;">合规状态（股票）</span>
          <span class="status-badge" :style="{ background: complianceStock.value?.status === 'confirmed' ? '#10b981' : complianceStock.value?.status === 'submitted' ? '#f59e0b' : '#64748b' }">
            {{ complianceStock.value?.status === 'submitted' ? '已提交' : complianceStock.value?.status === 'confirmed' ? '已确认' : '待提交' }}
          </span>
        </div>
      </div>
      <div class="menu-item" @click="openReportModalStock"><span class="menu-left">📄 程序化交易报告</span><span class="menu-right">{{ hasReportDataStock ? '已填写' : '去填写' }}</span></div>
      <div class="menu-item" @click="openAgreementModalStock"><span class="menu-left">✍️ 委托协议签署</span><span class="menu-right">{{ agreementSignedStock ? '已签署' : '未签署' }}</span></div>
      <div class="menu-item" @click="openTestRecordModalStock"><span class="menu-left">📎 上传测试记录</span><span class="menu-right">{{ hasTestRecordStock ? '已上传' : '0个文件' }}</span></div>
      <div class="menu-item" @click="openConfirmationModalStock"><span class="menu-left">📁 上传确认函</span><span class="menu-right">{{ hasConfirmationStock ? '已上传' : '未上传' }}</span></div>
    </div>
    <div class="card" style="margin-top: 12px;">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
        <div class="menu-left" style="font-weight:600; color:#0f172a;">🔐 账号安全</div>
      </div>
      <div class="menu-item" style="border-bottom: none;" @click="openPasswordFor('password')">
        <span class="menu-left">修改登录密码</span>
        <span class="menu-right"></span>
      </div>
    </div>
    <div class="menu-item" @click="goBacktest"><span class="menu-left">📊 回测任务</span><span class="menu-right">新建</span></div>
    <button class="btn-danger" @click="logout">退出登录</button>

    <PasswordConfirmDialog
      :show="showPwd"
      :title="pwdAction === 'username' ? '验证密码（修改用户名）' : '验证密码'"
      @confirm="onPwdConfirm"
      @cancel="showPwd = false; pwdAction = ''"
    />

    <van-popup :show="showUsernameDialog" position="bottom" round @click-overlay="showUsernameDialog = false" :lock-scroll="true">
      <div class="modal">
        <div class="modal-title">修改用户名</div>
        <div class="modal-field">
          <div class="modal-label">新用户名</div>
          <input v-model="newUsername" class="modal-input" placeholder="新用户名" />
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showUsernameDialog = false">取消</div>
          <div class="modal-btn confirm" @click="submitUsernameGoPwd">保存</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showPasswordDialog" position="bottom" round @click-overlay="showPasswordDialog = false" :lock-scroll="true">
      <div class="modal">
        <div class="modal-title">修改登录密码</div>
        <div class="modal-field">
          <div class="modal-label">原密码</div>
          <div class="password-wrapper">
            <input v-model="oldPwd" :type="showOldPwd ? 'text' : 'password'" class="modal-input" placeholder="原密码" />
            <span class="eye-icon" @click="showOldPwd = !showOldPwd">{{ showOldPwd ? '🔓' : '🔒' }}</span>
          </div>
        </div>
        <div class="modal-field">
          <div class="modal-label">新密码</div>
          <div class="password-wrapper">
            <input v-model="newPwd" :type="showNewPwd ? 'text' : 'password'" class="modal-input" placeholder="新密码" />
            <span class="eye-icon" @click="showNewPwd = !showNewPwd">{{ showNewPwd ? '🔓' : '🔒' }}</span>
          </div>
        </div>
        <div class="modal-field">
          <div class="modal-label">确认新密码</div>
          <div class="password-wrapper">
            <input v-model="confirmPwd" :type="showConfirmPwd ? 'text' : 'password'" class="modal-input" placeholder="确认新密码" />
            <span class="eye-icon" @click="showConfirmPwd = !showConfirmPwd">{{ showConfirmPwd ? '🔓' : '🔒' }}</span>
          </div>
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showPasswordDialog = false">取消</div>
          <div class="modal-btn confirm" @click="submitPasswordChange">确认</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showReportModal" position="bottom" round @click-overlay="showReportModal = false" :lock-scroll="true">
      <div class="modal">
        <div class="modal-title">程序化交易报告</div>
        <div class="modal-field"><input v-model="reportForm.broker" class="modal-input" placeholder="经纪商" value="中银期货"></div>
        <div class="modal-field"><input v-model="reportForm.account" class="modal-input" placeholder="账户" value="12345678"></div>
        <div class="modal-field"><input v-model="reportForm.software_name" class="modal-input" placeholder="软件名称" value="天行量化"></div>
        <div class="modal-field"><input v-model="reportForm.software_version" class="modal-input" placeholder="版本" value="V1.0"></div>
        <div class="modal-field"><input v-model="reportForm.developer" class="modal-input" placeholder="开发者" value="alex"></div>
        <div class="modal-field"><textarea v-model="reportForm.strategy_desc" class="modal-input" placeholder="策略描述" rows="3">自适应趋势跟踪策略</textarea></div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showReportModal = false">取消</div>
          <div class="modal-btn confirm" @click="submitReport">提交报告</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showAgreementModal" position="bottom" round @click-overlay="showAgreementModal = false" :lock-scroll="true">
      <div class="modal">
        <div class="modal-title">委托协议签署</div>
        <div style="max-height:200px; overflow-y:auto; background:#f8fafc; padding:12px; border-radius:16px; margin-bottom:16px;">
          <p style="font-size:12px;">《中银期货程序化交易委托协议》......</p>
        </div>
        <div style="display:flex; align-items:center; gap:8px; margin-bottom:20px;">
          <input type="checkbox" id="agreeCheckFuture" style="width:20px; height:20px;" v-model="agreementChecked">
          <label for="agreeCheckFuture">我已阅读并同意以上协议</label>
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showAgreementModal = false">取消</div>
          <div class="modal-btn confirm" @click="submitAgreement">确认签署</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showTestRecordModal" position="bottom" round @click-overlay="showTestRecordModal = false" :lock-scroll="true">
      <div class="modal">
        <div class="modal-title">上传测试记录</div>
        <div class="modal-field">
          <div class="modal-label">测试时间</div>
          <input v-model="testRecordForm.testDate" type="date" class="modal-input" />
        </div>
        <div class="modal-field">
          <div class="modal-label">内容描述</div>
          <textarea v-model="testRecordForm.testDesc" class="modal-input" placeholder="例如：连续3天模拟测试通过" rows="3" />
        </div>
        <div class="modal-field">
          <div class="modal-label">上传附件</div>
          <label class="file-upload-area" style="display:block; border:2px dashed #e2e8f0; border-radius:16px; padding:20px; text-align:center; color:#64748b; cursor:pointer;">
            <input type="file" accept=".pdf,.jpg,.jpeg,.png" class="hidden" @change="onTestRecordFileChange" />
            <span>{{ testRecordFile ? testRecordFile.name : '点击选择文件' }}</span>
          </label>
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showTestRecordModal = false">取消</div>
          <div class="modal-btn confirm" @click="submitTestRecord">上传</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showConfirmationModal" position="bottom" round @click-overlay="showConfirmationModal = false" :lock-scroll="true">
      <div class="modal">
        <div class="modal-title">上传确认函</div>
        <div class="modal-field">
          <div class="modal-label">期货公司确认函</div>
          <label class="file-upload-area" style="display:block; border:2px dashed #2563eb; border-radius:16px; padding:30px; text-align:center; margin-bottom:20px; cursor:pointer;">
            <div style="font-size:40px;">📸</div>
            <div style="color:#64748b;">点击选择图片</div>
            <input type="file" accept=".pdf,.jpg,.jpeg,.png" class="hidden" @change="onConfirmationFileChange" />
            <span v-if="confirmationFile" style="display:block; margin-top:10px;">{{ confirmationFile.name }}</span>
          </label>
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showConfirmationModal = false">取消</div>
          <div class="modal-btn confirm" @click="submitConfirmation">上传</div>
        </div>
      </div>
    </van-popup>

    <!-- 股票合规模态框 -->
    <van-popup :show="showReportModalStock" position="bottom" round @click-overlay="showReportModalStock = false" :lock-scroll="true">
      <div class="modal">
        <div class="modal-title">程序化交易报告</div>
        <div class="modal-field"><input v-model="reportFormStock.broker" class="modal-input" placeholder="经纪商" value="国金证券"></div>
        <div class="modal-field"><input v-model="reportFormStock.account" class="modal-input" placeholder="账户" value="12345678"></div>
        <div class="modal-field"><input v-model="reportFormStock.software_name" class="modal-input" placeholder="软件名称" value="天行量化"></div>
        <div class="modal-field"><input v-model="reportFormStock.software_version" class="modal-input" placeholder="版本" value="V1.0"></div>
        <div class="modal-field"><input v-model="reportFormStock.developer" class="modal-input" placeholder="开发者" value="alex"></div>
        <div class="modal-field"><textarea v-model="reportFormStock.strategy_desc" class="modal-input" placeholder="策略描述" rows="3">自适应趋势跟踪策略</textarea></div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showReportModalStock = false">取消</div>
          <div class="modal-btn confirm" @click="submitReportStock">提交报告</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showAgreementModalStock" position="bottom" round @click-overlay="showAgreementModalStock = false" :lock-scroll="true">
      <div class="modal">
        <div class="modal-title">委托协议签署</div>
        <div style="max-height:200px; overflow-y:auto; background:#f8fafc; padding:12px; border-radius:16px; margin-bottom:16px;">
          <p style="font-size:12px;">《国金证券程序化交易委托协议》......</p>
        </div>
        <div style="display:flex; align-items:center; gap:8px; margin-bottom:20px;">
          <input type="checkbox" id="agreeCheckStock" style="width:20px; height:20px;" v-model="agreementCheckedStock">
          <label for="agreeCheckStock">我已阅读并同意以上协议</label>
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showAgreementModalStock = false">取消</div>
          <div class="modal-btn confirm" @click="submitAgreementStock">确认签署</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showTestRecordModalStock" position="bottom" round @click-overlay="showTestRecordModalStock = false" :lock-scroll="true">
      <div class="modal">
        <div class="modal-title">上传测试记录</div>
        <div class="modal-field">
          <div class="modal-label">测试时间</div>
          <input v-model="testRecordFormStock.testDate" type="date" class="modal-input" />
        </div>
        <div class="modal-field">
          <div class="modal-label">内容描述</div>
          <textarea v-model="testRecordFormStock.testDesc" class="modal-input" placeholder="例如：连续3天模拟测试通过" rows="3" />
        </div>
        <div class="modal-field">
          <div class="modal-label">上传附件</div>
          <label class="file-upload-area" style="display:block; border:2px dashed #e2e8f0; border-radius:16px; padding:20px; text-align:center; color:#64748b; cursor:pointer;">
            <input type="file" accept=".pdf,.jpg,.jpeg,.png" class="hidden" @change="onTestRecordFileChangeStock" />
            <span>{{ testRecordFileStock ? testRecordFileStock.name : '点击选择文件' }}</span>
          </label>
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showTestRecordModalStock = false">取消</div>
          <div class="modal-btn confirm" @click="submitTestRecordStock">上传</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showConfirmationModalStock" position="bottom" round @click-overlay="showConfirmationModalStock = false" :lock-scroll="true">
      <div class="modal">
        <div class="modal-title">上传确认函</div>
        <div class="modal-field">
          <div class="modal-label">证券公司确认函</div>
          <label class="file-upload-area" style="display:block; border:2px dashed #10b981; border-radius:16px; padding:30px; text-align:center; margin-bottom:20px; cursor:pointer;">
            <div style="font-size:40px;">📸</div>
            <div style="color:#64748b;">点击选择图片</div>
            <input type="file" accept=".pdf,.jpg,.jpeg,.png" class="hidden" @change="onConfirmationFileChangeStock" />
            <span v-if="confirmationFileStock" style="display:block; margin-top:10px;">{{ confirmationFileStock.name }}</span>
          </label>
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showConfirmationModalStock = false">取消</div>
          <div class="modal-btn confirm" @click="submitConfirmationStock">上传</div>
        </div>
      </div>
    </van-popup>
  </div>
</template>

<style scoped>
/* 头部样式 */
.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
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
  font-size: 24px;
  font-weight: 600;
  color: #0f172a;
  letter-spacing: -0.3px;
}

.header-icon {
  font-size: 20px;
  color: #64748b;
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  background: #f1f5f9;
  cursor: pointer;
  transition: background 0.2s, transform 0.1s;
  -webkit-tap-highlight-color: transparent;
}

.header-icon:active {
  background: #e2e8f0;
  transform: scale(0.96);
}

/* 头像区域 */
.avatar-section {
  display: flex;
  align-items: center;
  gap: 18px;
  margin-bottom: 24px;
}

.avatar-wrap {
  cursor: pointer;
  display: block;
  position: relative;
  -webkit-tap-highlight-color: transparent;
}

.avatar {
  width: 72px;
  height: 72px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 36px;
  background: #e2e8f0;
  border-radius: 50%;
  position: relative;
  overflow: hidden;
  border: 3px solid white;
  box-shadow: 0 4px 12px rgba(0,0,0,0.05);
  transition: all 0.3s;
}

.avatar:hover {
  transform: scale(1.02);
}

.avatar-overlay {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  background: rgba(0,0,0,0.5);
  color: white;
  text-align: center;
  font-size: 12px;
  padding: 6px;
  opacity: 0.5;
}

.avatar:hover .avatar-overlay {
  opacity: 1;
}

.user-info {
  flex: 1;
}

.user-name-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
}

.user-name {
  font-weight: 600;
  font-size: 22px;
  color: #0f172a;
}

.edit-icon {
  font-size: 18px;
  color: #64748b;
  cursor: pointer;
  padding: 4px;
  -webkit-tap-highlight-color: transparent;
  transition: all 0.2s;
}

.edit-icon:active {
  background: #f1f5f9;
  transform: scale(0.9);
}

/* 卡片样式 */
.card {
  background: #ffffff;
  border-radius: 20px;
  padding: 20px;
  margin-bottom: 16px;
  border: 1px solid #f0f0f0;
  box-shadow: 0 4px 12px rgba(0,0,0,0.02);
  transition: box-shadow 0.2s;
}

.card:active {
  box-shadow: 0 8px 20px rgba(0,0,0,0.05);
}

/* 合规标签 */
.compliance-tabs {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
}

.compliance-tab {
  flex: 1;
  padding: 12px;
  text-align: center;
  background: #f1f5f9;
  border-radius: 30px;
  font-weight: 500;
  color: #334155;
  cursor: pointer;
  transition: all 0.2s;
  border: 1px solid transparent;
  -webkit-tap-highlight-color: transparent;
}

.compliance-tab:active {
  transform: scale(0.98);
}

.compliance-tab.active {
  background: #2563eb;
  color: white;
  border-color: #2563eb;
}

/* 菜单项 */
.menu-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 0;
  border-bottom: 1px solid #f1f5f9;
  cursor: pointer;
  transition: background 0.1s;
  background: white;
}

.menu-item:last-child {
  border-bottom: none;
}

.menu-item:active {
  background: #f8fafc;
  border-radius: 12px;
  padding-left: 8px;
  padding-right: 8px;
}

.menu-left {
  display: flex;
  align-items: center;
  gap: 12px;
  color: #0f172a;
  font-weight: 500;
}

.menu-right {
  color: #64748b;
  font-size: 14px;
}

/* 状态标签 */
.status-badge {
  background: #f59e0b;
  color: white;
  padding: 4px 12px;
  border-radius: 30px;
  font-size: 12px;
  font-weight: 600;
}

/* 按钮 */
.btn-secondary {
  background: #f1f5f9;
  color: #2563eb;
  padding: 14px;
  border-radius: 30px;
  text-align: center;
  font-weight: 500;
  cursor: pointer;
  border: 1px solid #e2e8f0;
  transition: background 0.2s;
}

.btn-secondary:active {
  background: #e2e8f0;
}

.btn-danger {
  background: #ef4444;
  color: white;
  padding: 16px;
  border-radius: 30px;
  text-align: center;
  font-weight: 500;
  cursor: pointer;
  border: none;
  transition: background 0.2s;
  width: 100%;
  margin-top: 20px;
}

/* 辅助类 */
.muted {
  color: #64748b;
  font-size: 14px;
}

.ok {
  color: var(--success-color);
  font-weight: 500;
}

.hidden {
  position: absolute;
  width: 0;
  height: 0;
  opacity: 0;
  pointer-events: none;
}

/* 模态框样式已移至 design-tokens.css */

/* 文件上传区域 */
.file-upload-area {
  display: block;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
}

/* 复选框 */
input[type="checkbox"] {
  accent-color: #2563eb;
  width: 20px;
  height: 20px;
  border-radius: 4px;
}

/* 覆盖 van-popup 样式 */
:deep(.van-popup) {
  z-index: 2000;
}

/* Safari specific styles */
@media screen and (-webkit-min-device-pixel-ratio: 0) {
  /* Fix input fields on Safari */
  input[type="text"],
  input[type="password"],
  input[type="date"] {
    -webkit-appearance: none;
  }
  
  /* Improve button tap area */
  .menu-item,
  .compliance-tab,
  .btn-secondary,
  .btn-danger {
    -webkit-tap-highlight-color: transparent;
  }
  
  /* Improve scroll performance */
  .modal {
    -webkit-overflow-scrolling: touch;
  }
  
  /* Improve text rendering */
  .header-title,
  .user-name,
  .modal-title {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
  
  /* Fix select dropdown */
  select {
    -webkit-appearance: none;
  }
  
  /* Fix checkbox */
  input[type="checkbox"] {
    -webkit-appearance: none;
    background-color: white;
    border: 1px solid #e2e8f0;
    border-radius: 4px;
    width: 20px;
    height: 20px;
    position: relative;
  }
  
  input[type="checkbox"]:checked {
    background-color: #2563eb;
    border-color: #2563eb;
  }
  
  input[type="checkbox"]:checked::after {
    content: '✓';
    position: absolute;
    color: white;
    font-size: 14px;
    font-weight: bold;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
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
  
  .avatar-section {
    gap: 16px;
    margin-bottom: 24px;
  }
  
  .avatar {
    width: 72px;
    height: 72px;
    font-size: 36px;
  }
  
  .user-name {
    font-size: 22px;
  }
  
  .card {
    padding: 18px;
    margin-bottom: 16px;
  }
  
  .compliance-tabs {
    gap: 12px;
    margin-bottom: 16px;
  }
  
  .compliance-tab {
    padding: 12px;
    font-size: 14px;
  }
  
  .menu-item {
    padding: 14px 16px;
    margin-bottom: 1px;
  }
  
  .menu-left {
    font-size: 15px;
    gap: 10px;
  }
  
  .menu-right {
    font-size: 13px;
  }
  
  .btn-secondary {
    padding: 12px;
    font-size: 14px;
  }
  
  .btn-danger {
    padding: 14px;
    margin-top: 20px;
    font-size: 15px;
  }
  
  .modal {
    padding: 24px 20px 48px;
    padding-bottom: calc(24px + env(safe-area-inset-bottom, 24px));
  }
  
  .modal-title {
    font-size: 20px;
    margin-bottom: 20px;
  }
  
  .modal-field {
    margin-bottom: 16px;
  }
  
  .modal-input {
    padding: 14px 16px;
  }
  
  .modal-buttons {
    margin-top: 24px;
    gap: 12px;
  }
  
  .modal-btn {
    padding: 14px;
  }
}
</style>
