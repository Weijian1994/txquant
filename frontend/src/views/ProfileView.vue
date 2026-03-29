<script setup lang="ts">
import { ref, onMounted, computed, inject, watch } from 'vue'
import { useRouter } from 'vue-router'
import { showToast } from 'vant'
import request from '../api/request'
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
import { useKeyboard } from '../composables/useKeyboard'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'

const router = useRouter()
const userStore = useUserStore()
const modal = inject('modal')
const { isKeyboardActive, keyboardHeight, isLandscape, collectInputElements, cleanupInputListeners } = useKeyboard()

// 程序化交易报告弹框相关
const reportCurrentStep = ref(1)
const reportSteps = [
  { title: '基本信息' },
  { title: '软件信息' },
  { title: '策略信息' }
]
// 弹框容器引用
const reportModalContainer = ref<HTMLElement | null>(null)

// 加载状态管理
const { showLoading, hideLoading, withLoading } = useLoading()

const accountFuture = ref<{ account_id: string; mode: string; broker_id?: string } | null>(null)
const accountStock = ref<{ account_id: string; mode: string; broker_id?: string } | null>(null)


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
  risk_control: '',
})

// 程序化交易报告弹框方法
const reportPrevStep = () => {
  if (reportCurrentStep.value > 1) {
    reportCurrentStep.value--
  }
}

const reportNextStep = () => {
  if (reportCurrentStep.value < reportSteps.length) {
    reportCurrentStep.value++
  }
}

// 弹框打开处理
const onReportModalOpen = () => {
  // 重置步骤
  reportCurrentStep.value = 1
  // 收集输入框元素
  setTimeout(() => {
    if (reportModalContainer.value) {
      collectInputElements(reportModalContainer.value)
    }
  }, 100)
}

// 弹框关闭处理
const onReportModalClose = () => {
  // 清理输入框事件监听
  cleanupInputListeners()
}

// 计算弹出框的样式 - 根据键盘高度动态调整
const popupStyle = computed(() => {
  if (isKeyboardActive.value) {
    return {
      transform: `translateY(-${keyboardHeight.value}px)`
    }
  }
  return {
    transform: 'translateY(0)'
  }
})

// 计算对话框的样式
const dialogStyle = computed(() => {
  const style: Record<string, string> = {}
  
  if (isKeyboardActive.value) {
    // 键盘弹出时，调整对话框的最大高度
    // iPhone13横屏模式下键盘占用更多空间，需要更小的maxHeight
    style.maxHeight = isLandscape.value ? '50vh' : '70vh'
    style.paddingBottom = isLandscape.value ? '16px' : '24px'
  } else {
    style.maxHeight = isLandscape.value ? '75vh' : '85vh'
  }
  
  return style
})

const agreementChecked = ref(false)

// 推送通知设置
const pushNotificationsEnabled = ref(false)
const notificationSettings = ref({
  tradeExecution: true,
  profitLoss: true
})
const notificationPermissionStatus = ref('default')

// 检查通知权限状态
function checkNotificationPermission() {
  if ('Notification' in window) {
    notificationPermissionStatus.value = Notification.permission
  } else {
    notificationPermissionStatus.value = 'unsupported'
  }
}

// 加载通知设置
async function loadNotificationSettings() {
  try {
    checkNotificationPermission()
    
    const response = await request.get('/api/push/status')
    // 兼容标准 ApiResponse 和 直接返回数据的情况
    const data = response.data?.code === 0 ? response.data.data : response.data
    
    if (data?.notification_settings) {
      pushNotificationsEnabled.value = data.notification_settings.enabled || false
      notificationSettings.value = {
        tradeExecution: data.notification_settings.tradeExecution ?? true,
        profitLoss: data.notification_settings.profitLoss ?? true
      }
      return
    }
    
    const savedSettings = localStorage.getItem('notificationSettings')
    if (savedSettings) {
      const settings = JSON.parse(savedSettings)
      pushNotificationsEnabled.value = settings.enabled || false
      notificationSettings.value = {
        tradeExecution: settings.tradeExecution ?? true,
        profitLoss: settings.profitLoss ?? true
      }
    }
  } catch (error) {
    console.error('加载通知设置失败:', error)
  }
}

// 保存通知设置
async function saveNotificationSettings(showToastOnSuccess = false) {
  try {
    // 检查是否是iOS设备
    const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent) && !(window as any).MSStream
    // 检查是否是Safari浏览器
    const isSafari = /^((?!chrome|android|CriOS|FxiOS|EdgiOS).)*safari/i.test(navigator.userAgent)
    // 检查是否是独立模式（PWA安装后）
    const isStandalone = window.matchMedia('(display-mode: standalone)').matches || (window.navigator as any).standalone

    // 只有在 iOS 设备上，Web Push 才强制要求 PWA 模式（添加到主屏幕）
    // PC 端和其他移动端浏览器通常不需要独立模式即可使用 Web Push
    if (pushNotificationsEnabled.value && isIOS && !isStandalone) {
      if (!isSafari) {
        showToast('iPhone 用户请使用 Safari 浏览器打开并“添加到主屏幕”以开启推送')
      } else {
        showToast('请先点击分享按钮并选择“添加到主屏幕”以开启推送')
      }
      pushNotificationsEnabled.value = false
      return
    }

    if (pushNotificationsEnabled.value) {
      if (!('Notification' in window)) {
        showToast('当前浏览器不支持通知推送')
        pushNotificationsEnabled.value = false
        return
      }

      if (Notification.permission !== 'granted') {
        const permission = await Notification.requestPermission()
        notificationPermissionStatus.value = permission
        if (permission !== 'granted') {
          pushNotificationsEnabled.value = false
          if (permission === 'denied') {
            showToast(isIOS ? '权限被拒绝，请在 iPhone 系统设置中手动开启' : '通知权限被拒绝')
          }
          return
        }
      }
    }
    
    // 构建设置对象
    const settings = {
      enabled: pushNotificationsEnabled.value,
      tradeExecution: notificationSettings.value.tradeExecution,
      profitLoss: notificationSettings.value.profitLoss
    }
    
    // 先保存到本地存储
    localStorage.setItem('notificationSettings', JSON.stringify(settings))
    
    // 如果开启了推送且已有权限，执行订阅逻辑
    if (pushNotificationsEnabled.value && Notification.permission === 'granted' && 'serviceWorker' in navigator) {
      // 异步执行订阅逻辑，不阻塞设置保存
      (async () => {
        try {
          // 检查 service worker 是否已注册
          const registrations = await navigator.serviceWorker.getRegistrations()
          if (registrations.length === 0) {
            console.log('Service Worker 未注册，跳过推送订阅')
            return
          }
          
          const registration = await navigator.serviceWorker.ready
          
          // 从后端动态获取 VAPID 公钥
          const keyRes = await request.get('/api/push/vapid-public-key')
          // 统一从 data.data.publicKey 获取
          const publicKey = keyRes.data?.data?.publicKey || keyRes.data?.publicKey
          
          if (publicKey) {
            const subscription = await registration.pushManager.subscribe({
              userVisibleOnly: true,
              applicationServerKey: urlBase64ToUint8Array(publicKey)
            })
            
            // 发送订阅信息
            await request.post('/api/push/subscribe', {
              subscription: subscription
            })
          }
        } catch (subErr) {
          console.error('推送订阅失败:', subErr)
          // 不要因为订阅失败就完全阻止设置保存，但在控制台记录
        }
      })()
    }
    
    // 发送设置到后端
    try {
      const response = await request.post('/api/push/notification-settings', settings)
      
      if (showToastOnSuccess) {
        if (response.data?.code === 0 || response.data?.status === 'success') {
          showToast('设置已保存')
        } else {
          showToast(response.data?.msg || '保存失败')
        }
      }
    } catch (apiError) {
      console.error('保存设置到后端失败:', apiError)
      // 即使后端保存失败，本地存储已经保存，所以仍然显示成功
      if (showToastOnSuccess) {
        showToast('设置已保存（本地）')
      }
    }
  } catch (error) {
    console.error('保存通知设置失败:', error)
    // 即使出现错误，本地存储已经保存，所以仍然显示成功
    if (showToastOnSuccess) {
      showToast('设置已保存（本地）')
    }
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

// 防抖定时器
let saveNotificationTimer: ReturnType<typeof setTimeout> | null = null
let isSavingNotification = false

// 只有在手动点击时才触发保存并显示 Toast
function handlePushToggle() {
  debounceSaveNotificationSettings(true)
}

function handleSettingChange() {
  debounceSaveNotificationSettings(true)
}

// 防抖保存通知设置
function debounceSaveNotificationSettings(showToastOnSuccess = false) {
  // 清除之前的定时器
  if (saveNotificationTimer) {
    clearTimeout(saveNotificationTimer)
  }
  
  // 设置新的定时器，延迟 500ms 执行保存
  saveNotificationTimer = setTimeout(async () => {
    // 如果正在保存中，跳过本次请求
    if (isSavingNotification) {
      return
    }
    
    isSavingNotification = true
    try {
      await saveNotificationSettings(showToastOnSuccess)
    } finally {
      isSavingNotification = false
    }
  }, 500)
}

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

// 期货合规进度计算
const futureComplianceProgress = computed(() => {
  let progress = 0
  if (hasReportData.value) progress++
  if (agreementSigned.value) progress++
  if (hasTestRecord.value) progress++
  if (hasConfirmation.value) progress++
  return progress
})

// 股票合规相关计算属性
const reportDataStock = computed(() => complianceStock.value.report_data as Record<string, string> | undefined)
const hasReportDataStock = computed(() => !!reportDataStock.value)
const agreementSignedStock = computed(() => !!complianceStock.value.agreement_signed)

// 股票合规进度计算
const stockComplianceProgress = computed(() => {
  let progress = 0
  if (hasReportDataStock.value) progress++
  if (agreementSignedStock.value) progress++
  return progress
})


const showReportModalStock = ref(false)
const showAgreementModalStock = ref(false)
const agreementCheckedStock = ref(false)

onMounted(async () => {
  try {
    // 加载通知设置
    await loadNotificationSettings()
    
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
      risk_control: reportData.value.risk_control || '',
    }
  } else {
    reportForm.value = { broker: '', account: '', software_name: '', software_version: '', developer: '', strategy_desc: '', risk_control: '' }
  }
  showReportModal.value = true
}

function openReportModalStock() {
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
  if (!f.broker?.trim()) {
    showToast('请填写经纪商')
    return
  }
  if (!f.account?.trim()) {
    showToast('请填写账户')
    return
  }
  if (!f.software_name?.trim()) {
    showToast('请填写软件名称')
    return
  }
  if (!f.strategy_desc?.trim()) {
    showToast('请填写策略描述')
    return
  }
  if (!f.risk_control?.trim()) {
    showToast('请填写风控措施')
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
watch([showUsernameDialog, showPasswordDialog, showTestRecordModal, showConfirmationModal, showReportModal, showAgreementModal, showReportModalStock, showAgreementModalStock], (values) => {
  const anyModalVisible = values.some(v => v)
  console.log('Modal visibility changed:', anyModalVisible)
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
      const r = await putAuthPassword(oldPwd.value, newPwd.value)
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



function onTestRecordFileChange(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (file) {
    const allowedTypes = ['application/pdf', 'image/jpeg', 'image/png']
    if (!allowedTypes.includes(file.type)) {
      showToast('只支持上传 PDF、JPG、PNG 格式的文件')
      return
    }
    const maxSize = 10 * 1024 * 1024 // 10MB
    if (file.size > maxSize) {
      showToast('文件大小不能超过 10MB')
      return
    }
    testRecordFile.value = file
  }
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



function openConfirmationModal() {
  confirmationFile.value = null
  showConfirmationModal.value = true
}



function onConfirmationFileChange(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (file) {
    const allowedTypes = ['application/pdf', 'image/jpeg', 'image/png']
    if (!allowedTypes.includes(file.type)) {
      showToast('只支持上传 PDF、JPG、PNG 格式的文件')
      return
    }
    const maxSize = 10 * 1024 * 1024 // 10MB
    if (file.size > maxSize) {
      showToast('文件大小不能超过 10MB')
      return
    }
    confirmationFile.value = file
  }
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

async function submitStockReportViaApp() {
  try {
    await withLoading(async () => {
      const r = await postComplianceStockReport({ submitted_via_app: true })
      if (r.data.code === 0) {
        showReportModalStock.value = false
        showToast('报告状态已更新')
        await refreshComplianceStock()
      } else showToast(r.data.msg || '更新失败')
    }, { message: '更新报告状态中...' })
  } catch (error) {
    console.error('更新报告状态失败:', error)
    showToast('更新失败')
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
        <span class="muted">股票账户</span>
        <span :class="accountStock?.account_id ? 'ok' : 'muted'">{{ accountStock?.account_id ? '已绑定' : '未绑定' }}</span>
      </div>
      <div style="display: flex; justify-content: space-between; padding: 8px 0;">
        <span class="muted">期货账户</span>
        <span :class="accountFuture?.account_id ? 'ok' : 'muted'">{{ accountFuture?.account_id ? '已绑定' : '未绑定' }}</span>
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
        <div style="margin-top: 12px;">
          <div style="display: flex; justify-content: space-between; margin-bottom: 8px;">
            <span style="font-size: 14px; color: #64748b;">进度</span>
            <span style="font-size: 14px; color: #64748b;">{{ futureComplianceProgress }}/4</span>
          </div>
          <div style="width: 100%; height: 6px; background: #f1f5f9; border-radius: 3px;">
            <div style="height: 100%; background: #2563eb; border-radius: 3px; transition: width 0.3s ease;" :style="{ width: (futureComplianceProgress / 4) * 100 + '%' }"></div>
          </div>
        </div>
      </div>
      <div class="menu-item menu-item-no-arrow" @click="openReportModal"><span class="menu-left">📄 程序化交易报告</span><span class="menu-right">{{ hasReportData ? '已填写' : '去填写' }}</span></div>
      <div class="menu-item menu-item-no-arrow" @click="openAgreementModal"><span class="menu-left">✍️ 委托协议签署</span><span class="menu-right">{{ agreementSigned ? '已签署' : '未签署' }}</span></div>
      <div class="menu-item menu-item-no-arrow" @click="openTestRecordModal"><span class="menu-left">📎 上传测试记录</span><span class="menu-right">{{ hasTestRecord ? '已上传' : '0个文件' }}</span></div>
      <div class="menu-item menu-item-no-arrow" @click="openConfirmationModal"><span class="menu-left">📁 上传确认函</span><span class="menu-right">{{ hasConfirmation ? '已上传' : '未上传' }}</span></div>
    </div>
    <div v-show="complianceTab === 'stock'" class="compliance-menu">
      <div class="card" style="border-left: 4px solid #10b981;">
        <div style="display: flex; justify-content: space-between;">
          <span style="color:#0f172a;">合规状态（股票）</span>
          <span class="status-badge" :style="{ background: complianceStock.value?.status === 'confirmed' ? '#10b981' : complianceStock.value?.status === 'submitted' ? '#f59e0b' : '#64748b' }">
            {{ complianceStock.value?.status === 'submitted' ? '已提交' : complianceStock.value?.status === 'confirmed' ? '已确认' : '待提交' }}
          </span>
        </div>
        <div style="margin-top: 12px;">
          <div style="display: flex; justify-content: space-between; margin-bottom: 8px;">
            <span style="font-size: 14px; color: #64748b;">进度</span>
            <span style="font-size: 14px; color: #64748b;">{{ stockComplianceProgress }}/2</span>
          </div>
          <div style="width: 100%; height: 6px; background: #f1f5f9; border-radius: 3px;">
            <div style="height: 100%; background: #10b981; border-radius: 3px; transition: width 0.3s ease;" :style="{ width: (stockComplianceProgress / 2) * 100 + '%' }"></div>
          </div>
        </div>
      </div>
      <div class="menu-item menu-item-no-arrow" @click="openReportModalStock"><span class="menu-left">📄 程序化交易报告</span><span class="menu-right">{{ hasReportDataStock ? '已提交' : '去提交' }}</span></div>
      <div class="menu-item menu-item-no-arrow" @click="openAgreementModalStock"><span class="menu-left">✍️ 委托协议签署</span><span class="menu-right">{{ agreementSignedStock ? '已签署' : '未签署' }}</span></div>
    </div>
    <div class="card" style="margin-top: 12px;">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
        <div class="menu-left" style="font-weight:600; color:#0f172a;">🔐 账号安全</div>
      </div>
      <div class="menu-item" style="border-bottom: none;" @click="openPasswordFor('password')">
        <span class="menu-left">修改登录密码</span>
      </div>
    </div>
    <div class="card" style="margin-top: 12px;">
      <!-- 通知权限状态（仅在被拒绝或不支持时显示简短提示） -->
      <div v-if="notificationPermissionStatus === 'denied'" class="permission-status denied">
        ⚠️ 通知权限已被禁用，请在浏览器设置中开启通知权限
      </div>
      <div v-else-if="notificationPermissionStatus === 'unsupported'" class="permission-status unsupported">
        ℹ️ 当前环境暂不支持网页通知功能
      </div>
      
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
        <div class="push-notification-title">
          <span>🔔</span>
          <span>推送通知</span>
        </div>
        <label class="switch">
          <input type="checkbox" v-model="pushNotificationsEnabled" @change="handlePushToggle" />
          <span class="slider"></span>
        </label>
      </div>
      <div v-show="pushNotificationsEnabled" class="notification-settings">
        <div class="menu-item menu-item-no-arrow" style="border-bottom: 1px solid #f1f5f9;">
          <div class="menu-left">
            <span>📈 止盈止损提醒</span>
          </div>
          <label class="switch">
            <input type="checkbox" v-model="notificationSettings.profitLoss" @change="handleSettingChange" />
            <span class="slider"></span>
          </label>
        </div>
        <div class="menu-item menu-item-no-arrow" style="border-bottom: none;">
          <div class="menu-left">
            <span>💱 交易执行通知</span>
          </div>
          <label class="switch">
            <input type="checkbox" v-model="notificationSettings.tradeExecution" @change="handleSettingChange" />
            <span class="slider"></span>
          </label>
        </div>
      </div>
    </div>
    <div class="menu-item menu-item-no-arrow" @click="goBacktest"><span class="menu-left">📊 回测任务管理</span><span class="menu-right">新建</span></div>
    <button class="btn-danger" @click="logout">退出登录</button>

    <PasswordConfirmDialog
      :show="showPwd"
      :title="pwdAction === 'username' ? '验证密码（修改用户名）' : '验证密码'"
      @confirm="onPwdConfirm"
      @cancel="showPwd = false; pwdAction = ''"
    />

    <van-popup :show="showUsernameDialog" position="bottom" round teleport="body" :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }" @click-overlay="showUsernameDialog = false" :lock-scroll="true" :style="popupStyle">
      <div class="modal" :style="dialogStyle">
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

    <van-popup :show="showPasswordDialog" position="bottom" round teleport="body" :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }" @click-overlay="showPasswordDialog = false" :lock-scroll="true" :style="popupStyle">
      <div class="modal" :style="dialogStyle">
        <div class="modal-title">修改登录密码</div>
        <div class="modal-field">
          <div class="modal-label">原密码</div>
          <div class="password-wrapper">
            <input v-model="oldPwd" :type="showOldPwd ? 'text' : 'password'" class="modal-input" placeholder="原密码" />
            <span class="eye-icon" @click="showOldPwd = !showOldPwd">{{ showOldPwd ? '🙉' : '🙈' }}</span>
          </div>
        </div>
        <div class="modal-field">
          <div class="modal-label">新密码</div>
          <div class="password-wrapper">
            <input v-model="newPwd" :type="showNewPwd ? 'text' : 'password'" class="modal-input" placeholder="新密码" />
            <span class="eye-icon" @click="showNewPwd = !showNewPwd">{{ showNewPwd ? '🙉' : '🙈' }}</span>
          </div>
        </div>
        <div class="modal-field">
          <div class="modal-label">确认新密码</div>
          <div class="password-wrapper">
            <input v-model="confirmPwd" :type="showConfirmPwd ? 'text' : 'password'" class="modal-input" placeholder="确认新密码" />
            <span class="eye-icon" @click="showConfirmPwd = !showConfirmPwd">{{ showConfirmPwd ? '🙉' : '🙈' }}</span>
          </div>
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showPasswordDialog = false">取消</div>
          <div class="modal-btn confirm" @click="submitPasswordChange">确认</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showReportModal" position="bottom" round teleport="body" :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }" @click-overlay="showReportModal = false" :lock-scroll="true" @open="onReportModalOpen" @close="onReportModalClose" :style="popupStyle">
      <div class="modal modal-scrollable" ref="reportModalContainer" :style="dialogStyle">
        <!-- 弹框头部 -->
        <div class="modal-header">
          <div class="modal-title">程序化交易报告（期货）</div>
          <div class="modal-close" @click="showReportModal = false">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
              <path d="M18 6L6 18" stroke="#64748B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
              <path d="M6 6L18 18" stroke="#64748B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
          </div>
        </div>
        

        <!-- 步骤内容 -->
        <div class="modal-content">
          <!-- 第一步：基本信息 -->
          <div v-if="reportCurrentStep === 1" class="step-panel">
            <h3 class="step-title">基本信息</h3>
            <div class="modal-field">
              <div class="modal-label">经纪商</div>
              <input v-model="reportForm.broker" class="modal-input" placeholder="例如：中银期货" />
            </div>
            <div class="modal-field">
              <div class="modal-label">账户</div>
              <input v-model="reportForm.account" class="modal-input" placeholder="例如：12345678" />
            </div>
          </div>

          <!-- 第二步：软件信息 -->
          <div v-if="reportCurrentStep === 2" class="step-panel">
            <h3 class="step-title">软件信息</h3>
            <div class="modal-field">
              <div class="modal-label">软件名称</div>
              <input v-model="reportForm.software_name" class="modal-input" placeholder="例如：天行量化" />
            </div>
            <div class="modal-field">
              <div class="modal-label">版本</div>
              <input v-model="reportForm.software_version" class="modal-input" placeholder="例如：V1.0" />
            </div>
            <div class="modal-field">
              <div class="modal-label">开发者</div>
              <input v-model="reportForm.developer" class="modal-input" placeholder="例如：alex" />
            </div>
          </div>

          <!-- 第三步：策略信息 -->
          <div v-if="reportCurrentStep === 3" class="step-panel">
            <h3 class="step-title">策略信息</h3>
            <div class="modal-field">
              <div class="modal-label">策略描述</div>
              <textarea v-model="reportForm.strategy_desc" class="modal-input" placeholder="例如：自适应趋势跟踪策略" rows="3"></textarea>
            </div>
            <div class="modal-field">
              <div class="modal-label">风控措施</div>
              <textarea v-model="reportForm.risk_control" class="modal-input" placeholder="例如：包含止损、仓位控制等风控措施" rows="2"></textarea>
            </div>
          </div>
        </div>
        
        <!-- 步骤导航 -->
        <div class="modal-buttons">
          <div v-if="reportCurrentStep > 1" class="modal-btn cancel" @click="reportPrevStep">上一步</div>
          <div v-if="reportCurrentStep < reportSteps.length" class="modal-btn confirm" @click="reportNextStep">下一步</div>
          <div v-if="reportCurrentStep === reportSteps.length" class="modal-btn confirm" @click="submitReport">提交报告</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showAgreementModal" position="bottom" round teleport="body" :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }" @click-overlay="showAgreementModal = false" :lock-scroll="true" :style="popupStyle">
      <div class="modal" :style="dialogStyle">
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

    <van-popup :show="showTestRecordModal" position="bottom" round teleport="body" :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }" @click-overlay="showTestRecordModal = false" :lock-scroll="true" :style="popupStyle">
      <div class="modal" :style="dialogStyle">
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

    <van-popup :show="showConfirmationModal" position="bottom" round teleport="body" :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }" @click-overlay="showConfirmationModal = false" :lock-scroll="true" :style="popupStyle">
      <div class="modal" :style="dialogStyle">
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
    <van-popup :show="showReportModalStock" position="bottom" round teleport="body" :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }" @click-overlay="showReportModalStock = false" :lock-scroll="true" :style="popupStyle">
      <div class="modal" :style="dialogStyle">
        <div class="modal-title">程序化交易报告（股票）</div>
        <div style="padding: 16px; background: #f8fafc; border-radius: 16px; margin-bottom: 20px;">
          <p style="margin-bottom: 12px;">国金证券程序化交易报备请通过佣金宝APP完成，具体步骤如下：</p>
          <ol style="margin-left: 20px; margin-bottom: 12px;">
            <li style="margin-bottom: 8px;">登录佣金宝APP</li>
            <li style="margin-bottom: 8px;">搜索"QMT"</li>
            <li style="margin-bottom: 8px;">找到开通入口</li>
            <li style="margin-bottom: 8px;">填写信息</li>
            <li style="margin-bottom: 8px;">签署《程序化交易风险揭示书》</li>
            <li style="margin-bottom: 8px;">视频认证（记得说明"申请QMT权限"）</li>
          </ol>
          <p style="margin-bottom: 12px;"><strong>资金要求：</strong>账户连续20个交易日日均资产保持在10万至50万元之间</p>
          <p style="color: #64748b;">完成APP申请后，请点击下方按钮更新状态。</p>
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showReportModalStock = false">取消</div>
          <div class="modal-btn confirm" @click="submitStockReportViaApp">我已提交</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showAgreementModalStock" position="bottom" round teleport="body" :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }" @click-overlay="showAgreementModalStock = false" :lock-scroll="true" :style="popupStyle">
      <div class="modal" :style="dialogStyle">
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


  </div>
</template>

<style scoped>
/* 页面样式 */
.page {
  min-height: 100%;
  padding: var(--space-lg);
  background: var(--color-bg);
  font-family: var(--font-family);
  box-sizing: border-box;
}

/* 弹框样式 - 使用 design-tokens.css 全局定义 */
.modal {
  padding: 16px 16px 32px;
  background: #ffffff;
  border-radius: 16px 16px 0 0;
  box-shadow: 0 -4px 20px rgba(0, 0, 0, 0.08);
  animation: fadeIn 0.3s ease-out;
}

@keyframes fadeIn {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

.modal-scrollable {
  max-height: 75vh;
  display: flex;
  flex-direction: column;
}

.modal-content {
  flex: 1;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  scroll-behavior: smooth;
  margin-bottom: 12px;
  padding-right: 4px;
}

/* 键盘激活时的样式 */
body.keyboard-active .modal-scrollable {
  max-height: 55vh;
}

body.keyboard-active .modal {
  padding-bottom: 12px;
}

/* 滚动条样式 */
.modal-content::-webkit-scrollbar {
  width: 4px;
}

.modal-content::-webkit-scrollbar-track {
  background: #f1f5f9;
  border-radius: 2px;
}

.modal-content::-webkit-scrollbar-thumb {
  background: #cbd5e1;
  border-radius: 2px;
}

.modal-content::-webkit-scrollbar-thumb:hover {
  background: #94a3b8;
}

/* 步骤内容 */
.step-panel {
}

/* 按钮样式 */
.modal-btn {
  position: relative;
  overflow: hidden;
  border-radius: 12px;
  font-weight: 600;
  font-size: 14px;
  text-align: center;
  cursor: pointer;
  border: none;
  padding: 12px 0;
  flex: 1;
  position: relative;
}

.modal-btn::before {
  content: '';
  position: absolute;
  top: 0;
  left: -100%;
  width: 100%;
  height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.2), transparent);
}

.modal-btn:hover::before {
  left: 100%;
}

.modal-btn:active {
  transform: scale(0.96);
}

.modal-btn.confirm {
  background: linear-gradient(145deg, #2563eb, #3b82f6);
  color: white;
  box-shadow: 0 4px 16px rgba(37, 99, 235, 0.3);
}

.modal-btn.confirm:hover {
  background: linear-gradient(145deg, #1d4ed8, #2563eb);
  box-shadow: 0 6px 20px rgba(37, 99, 235, 0.4);
  transform: translateY(-2px);
}

.modal-btn.cancel {
  background: #f1f5f9;
  color: #475569;
  margin-right: 12px;
}

.modal-btn.cancel:hover {
  background: #e2e8f0;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
  transform: translateY(-2px);
}

/* 输入框样式 */
.modal-input {
  width: 100%;
  padding: 12px 16px;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  font-size: 14px;
  font-weight: 500;
  color: #1e293b;
  background: #ffffff;
  box-sizing: border-box;
  margin-bottom: 12px;
}

.modal-input:focus {
  outline: none;
  border-color: #2563eb;
  box-shadow: 0 0 0 4px rgba(37, 99, 235, 0.15);
  background: #ffffff;
  transform: translateY(-2px);
}

.modal-input::placeholder {
  color: #94a3b8;
  font-weight: 400;
}

/* 文本域样式 */
textarea.modal-input {
  resize: none;
  min-height: 80px;
  line-height: 1.4;
}

/* 平滑滚动 */
.modal-content {
  scroll-behavior: smooth;
  -webkit-overflow-scrolling: touch;
}

/* 响应式调整 */
@media (max-height: 667px) {
  /* 小屏幕设备 */
  .modal-scrollable {
    max-height: 75vh;
  }
  
  body.keyboard-active .modal-scrollable {
    max-height: 55vh;
  }
  
  .step-indicator {
    margin-bottom: 16px;
  }
  
  .step-number {
    width: 24px;
    height: 24px;
    font-size: 12px;
  }
  
  .step-label {
    font-size: 10px;
  }
  
  .step-title {
    font-size: 16px;
    margin-bottom: 16px;
  }
  
  .modal-field {
    margin-bottom: 12px;
  }
}

@media (min-height: 812px) {
  /* 大屏幕设备 */
  .modal-scrollable {
    max-height: 85vh;
  }
  
  body.keyboard-active .modal-scrollable {
    max-height: 65vh;
  }
}

@media (orientation: landscape) {
  /* 横屏模式 */
  .modal-scrollable {
    max-height: 90vh;
  }
  
  body.keyboard-active .modal-scrollable {
    max-height: 70vh;
  }
}

/* 平板设备调整 */
@media (min-width: 768px) {
  .modal {
    max-width: 500px;
    margin: 0 auto;
    border-radius: 20px;
  }
  
  .step-indicator {
    padding: 0 20px;
  }
}

/* 弹框头部 */
.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.modal-title {
  font-size: 18px;
  font-weight: 700;
  color: #1e293b;
}

.modal-close {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #f1f5f9;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.modal-close svg {
  width: 16px;
  height: 16px;
}

.modal-close:hover {
  background: #e2e8f0;
  transform: rotate(90deg);
}

.modal-close:hover svg {
  stroke: #475569;
}

/* 步骤标题 */
.step-title {
  font-size: 16px;
  font-weight: 700;
  color: #1e293b;
  margin-bottom: 16px;
}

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

/* 头像区域 */
.avatar-section {
  display: flex;
  align-items: center;
  gap: var(--space-lg);
  margin-bottom: var(--space-xl);
  padding: var(--space-lg);
  background: var(--color-bg-white);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-card);
  transition: all var(--transition-normal);
}

.avatar-section:hover {
  box-shadow: var(--shadow-card-hover);
  transform: translateY(-2px);
}

.avatar-wrap {
  cursor: pointer;
  display: block;
  position: relative;
  -webkit-tap-highlight-color: transparent;
}

.avatar {
  width: 88px;
  height: 88px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 44px;
  background: linear-gradient(135deg, var(--color-bg-lighter), var(--color-border));
  border-radius: 50%;
  position: relative;
  overflow: hidden;
  border: 3px solid var(--color-bg-white);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.12);
  transition: all var(--transition-normal);
}

.avatar:hover {
  transform: scale(1.05);
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.15);
}

.avatar-overlay {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  background: rgba(0, 0, 0, 0.7);
  color: white;
  text-align: center;
  font-size: var(--font-size-xs);
  padding: 8px;
  opacity: 0;
  transition: opacity var(--transition-normal);
  backdrop-filter: blur(4px);
  -webkit-backdrop-filter: blur(4px);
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
  gap: var(--space-sm);
  margin-bottom: var(--space-xs);
}

.user-name {
  font-weight: var(--font-weight-bold);
  font-size: var(--font-size-2xl);
  color: var(--color-text-primary);
  letter-spacing: -0.3px;
  background: linear-gradient(145deg, var(--color-text-primary), var(--color-text-secondary));
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

.edit-icon {
  font-size: var(--font-size-lg);
  color: var(--color-text-muted);
  cursor: pointer;
  padding: 6px;
  border-radius: 50%;
  -webkit-tap-highlight-color: transparent;
  transition: all var(--transition-normal);
}

.edit-icon:hover {
  background: var(--color-bg-lighter);
  color: var(--color-primary);
}

.edit-icon:active {
  background: var(--color-border);
  transform: scale(0.9);
}

/* 卡片样式 */
.card {
  background: var(--color-bg-white);
  border-radius: var(--radius-xl);
  padding: var(--space-xl);
  margin-bottom: var(--space-lg);
  border: 1px solid var(--color-border-light);
  box-shadow: var(--shadow-card);
  transition: all var(--transition-normal);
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

/* 合规标签 */
.compliance-tabs {
  display: flex;
  gap: var(--space-md);
  margin-bottom: var(--space-lg);
  background: var(--color-bg-lighter);
  padding: 4px;
  border-radius: var(--radius-full);
  box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.05);
}

.compliance-tab {
  flex: 1;
  padding: var(--space-md);
  text-align: center;
  background: transparent;
  border-radius: var(--radius-full);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-light);
  cursor: pointer;
  transition: all var(--transition-normal);
  border: 1px solid transparent;
  -webkit-tap-highlight-color: transparent;
  position: relative;
  overflow: hidden;
}

.compliance-tab:hover {
  color: var(--color-primary);
}

.compliance-tab:active {
  transform: scale(0.98);
}

.compliance-tab.active {
  background: var(--color-bg-white);
  color: var(--color-primary);
  border-color: var(--color-primary);
  box-shadow: 0 4px 12px rgba(59, 130, 246, 0.2);
}

/* 菜单项 */
.compliance-menu {
  background: var(--color-bg-white);
  border-radius: var(--radius-xl);
  overflow: hidden;
  box-shadow: var(--shadow-card);
  margin-bottom: var(--space-lg);
}

.menu-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-lg);
  border-bottom: 1px solid var(--color-border-light);
  cursor: pointer;
  transition: all var(--transition-normal);
  background: var(--color-bg-white);
  position: relative;
  overflow: hidden;
}

.menu-item:not(.menu-item-no-arrow)::after {
  content: '';
  position: absolute;
  right: var(--space-md);
  top: 50%;
  width: 8px;
  height: 8px;
  border-right: 2px solid var(--color-text-muted);
  border-bottom: 2px solid var(--color-text-muted);
  transform: translateY(-50%) rotate(-45deg);
  opacity: 1;
  transition: all var(--transition-normal);
  margin-top: -1px;
}

.menu-item:not(.menu-item-no-arrow):active::after {
  transform: translateY(-50%) rotate(45deg);
}

.menu-item:last-child {
  border-bottom: none;
}

.menu-item:not(.menu-item-no-arrow):hover {
  background: var(--color-bg-lighter);
  padding-left: calc(var(--space-lg) + 8px);
}

.menu-item:not(.menu-item-no-arrow):hover::after {
  opacity: 1;
}

.menu-item.menu-item-no-arrow:hover {
  background: var(--color-bg-lighter);
  padding-left: var(--space-lg);
}

.notification-settings .menu-item.menu-item-no-arrow:hover {
  background: var(--color-bg-white);
  padding-left: var(--space-md);
}

.menu-item:active {
  background: var(--color-border);
  transform: scale(0.98);
}

.menu-left {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  color: var(--color-text-primary);
  font-weight: var(--font-weight-semibold);
  font-size: var(--font-size-md);
}

/* 通知设置菜单样式 */
.notification-settings {
  margin-top: var(--space-md);
  padding-top: var(--space-md);
  border-top: 1px solid var(--color-border-light);
}

.notification-settings .menu-item {
  padding: var(--space-md);
  cursor: default;
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin: 0 -var(--space-md);
}

.notification-settings .menu-item::after {
  display: none;
}

.notification-settings .menu-item:hover {
  background: var(--color-bg-white);
  padding-left: var(--space-md);
}

.notification-settings .menu-left {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  flex: 1;
}

.menu-desc {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-regular);
  color: var(--color-text-muted);
  line-height: 1.4;
  margin-top: 2px;
}

/* 开关样式优化 */
.switch {
  position: relative;
  display: inline-block;
  width: 56px;
  height: 32px;
}

.switch input {
  opacity: 0;
  width: 0;
  height: 0;
}

.slider {
  position: absolute;
  cursor: pointer;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: var(--color-border);
  transition: var(--transition-normal);
  border-radius: 32px;
  border: 1px solid var(--color-border);
}

.slider:before {
  position: absolute;
  content: "";
  height: 28px;
  width: 28px;
  left: 1px;
  bottom: 1px;
  background-color: white;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  border-radius: 50%;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
}

input:checked + .slider {
  background: linear-gradient(135deg, var(--color-primary), var(--color-primary-accent));
  border-color: var(--color-primary);
  box-shadow: 0 0 0 8px rgba(37, 99, 235, 0.1);
}

input:checked + .slider:before {
  transform: translateX(24px) scale(1.05);
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.3);
}

input:active + .slider:before {
  transform: scale(0.95);
}

input:checked:active + .slider:before {
  transform: translateX(24px) scale(0.95);
}

/* 推送通知标题样式 */
.push-notification-title {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  font-size: var(--font-size-md);
}

.menu-right {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  background: var(--color-bg-lighter);
  padding: 4px 12px;
  border-radius: var(--radius-full);
  transition: all var(--transition-normal);
}

.menu-item:hover .menu-right {
  background: var(--color-primary-glow);
  color: var(--color-primary);
}

/* 状态标签 */
.status-badge {
  background: var(--color-warning);
  color: white;
  padding: 4px 14px;
  border-radius: var(--radius-full);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  box-shadow: 0 2px 8px rgba(217, 119, 6, 0.2);
  transition: all var(--transition-normal);
}

.status-badge:hover {
  box-shadow: 0 4px 12px rgba(217, 119, 6, 0.3);
  transform: translateY(-1px);
}

/* 按钮 */
.btn-secondary {
  background: var(--color-bg-white);
  color: var(--color-primary);
  padding: var(--space-md);
  border-radius: var(--radius-btn);
  text-align: center;
  font-weight: var(--font-weight-semibold);
  cursor: pointer;
  border: 1px solid var(--color-border);
  box-shadow: var(--shadow-sm);
  transition: all var(--transition-normal);
  width: 100%;
  margin-top: var(--space-md);
}

.btn-secondary:hover {
  background: var(--color-bg-lighter);
  border-color: var(--color-primary);
  transform: translateY(-1px);
  box-shadow: var(--shadow-md);
}

.btn-secondary:active {
  background: var(--color-border);
  transform: scale(0.98);
}

.btn-danger {
  background: linear-gradient(145deg, var(--color-danger), var(--color-danger-dark));
  color: white;
  padding: var(--space-lg);
  border-radius: var(--radius-btn);
  text-align: center;
  font-weight: var(--font-weight-semibold);
  font-size: var(--font-size-md);
  cursor: pointer;
  border: none;
  transition: all var(--transition-normal);
  width: 100%;
  margin-top: var(--space-xl);
  -webkit-tap-highlight-color: transparent;
  box-shadow: 0 8px 20px -8px rgba(239, 68, 68, 0.3);
  position: relative;
  overflow: hidden;
}

.btn-danger:hover {
  box-shadow: 0 12px 28px -10px rgba(239, 68, 68, 0.4);
  transform: translateY(-2px);
}

.btn-danger:active {
  transform: scale(0.97);
  box-shadow: 0 4px 12px -6px rgba(220, 38, 38, 0.4);
}

/* 辅助类 */
.muted {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.ok {
  color: var(--color-success);
  font-weight: var(--font-weight-medium);
  background: rgba(56, 161, 105, 0.1);
  padding: 2px 8px;
  border-radius: var(--radius-full);
}

.hidden {
  position: absolute;
  width: 0;
  height: 0;
  opacity: 0;
  pointer-events: none;
}

/* 进度条样式 */
.progress-bar {
  width: 100%;
  height: 8px;
  background: var(--color-bg-lighter);
  border-radius: var(--radius-full);
  overflow: hidden;
  margin-top: var(--space-sm);
  box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.05);
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--color-primary), var(--color-primary-accent));
  border-radius: var(--radius-full);
  transition: width var(--transition-slow);
  box-shadow: 0 0 10px rgba(59, 130, 246, 0.3);
}

/* 文件上传区域 */
.file-upload-area {
  display: block;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
  transition: all var(--transition-normal);
}

.file-upload-area:hover {
  border-color: var(--color-primary) !important;
  background: var(--color-primary-glow);
}

/* 复选框 */
input[type="checkbox"] {
  accent-color: var(--color-primary);
  width: 20px;
  height: 20px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: all var(--transition-normal);
}

input[type="checkbox"]:hover {
  transform: scale(1.1);
}

/* 开关控件 */
.switch {
  position: relative;
  display: inline-block;
  width: 44px;
  height: 24px;
}

.switch input {
  opacity: 0;
  width: 0;
  height: 0;
}

.slider {
  position: absolute;
  cursor: pointer;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: #e2e8f0;
  transition: .4s;
  border-radius: 34px;
}

.slider:before {
  position: absolute;
  content: "";
  height: 18px;
  width: 18px;
  left: 3px;
  bottom: 3px;
  background-color: white;
  transition: .4s;
  border-radius: 50%;
}

input:checked + .slider {
  background-color: var(--color-primary);
}

input:checked + .slider:before {
  transform: translateX(20px);
}

.slider:hover {
  box-shadow: 0 0 10px rgba(59, 130, 246, 0.3);
}

/* 通知设置 */
.notification-settings {
  margin-top: 12px;
  border-top: 1px solid #f1f5f9;
  padding-top: 8px;
}

/* 密码包装器 */
.password-wrapper {
  position: relative;
  width: 100%;
}

.password-wrapper input {
  width: 100%;
  padding-right: 40px;
}

.eye-icon {
  position: absolute;
  right: 14px;
  top: 50%;
  transform: translateY(-50%);
  font-size: 16px;
  color: #64748b;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
  transition: color 0.2s;
  z-index: 1;
}

/* 覆盖 van-popup 样式 */
:deep(.van-popup) {
  z-index: 2000;
  border-top-left-radius: var(--radius-xl) !important;
  border-top-right-radius: var(--radius-xl) !important;
}

/* Safari specific styles */
@media screen and (-webkit-min-device-pixel-ratio: 0) {
  /* Fix input fields on Safari */
  input[type="text"],
  input[type="password"],
  input[type="date"] {
    -webkit-appearance: none;
  }
  
  /* iOS 日期输入框文字左对齐 */
  input::-webkit-date-and-time-value {
    text-align: left;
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
    border: 1px solid var(--color-border);
    border-radius: var(--radius-sm);
    width: 20px;
    height: 20px;
    position: relative;
  }
  
  input[type="checkbox"]:checked {
    background-color: var(--color-primary);
    border-color: var(--color-primary);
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

/* 页面布局 */
.page {
  min-height: 100%;
  padding: var(--space-lg);
  background: var(--color-bg);
  font-family: var(--font-family);
}

/* 覆盖全局媒体查询的底部间距，因为本页面没有底部导航栏 */
@media (max-width: 375px) {
  .page {
    padding-bottom: var(--space-sm);
  }
}

@media (min-width: 376px) and (max-width: 428px) {
  .page {
    padding-bottom: var(--space-md);
  }
}

@media (min-width: 429px) and (max-width: 768px) {
  .page {
    padding-bottom: var(--space-md);
  }
}

/* iPhone 13 specific adjustments */
/* 通知权限状态 */
.permission-status {
  padding: 8px 12px;
  border-radius: 8px;
  font-size: 12px;
  margin-bottom: 12px;
  text-align: left;
  line-height: 1.4;
}

.permission-status.denied {
  background: #fff1f2;
  color: #e11d48;
  border: 1px solid #ffe4e6;
}

.permission-status.unsupported {
  background: #f8fafc;
  color: #64748b;
  border: 1px solid #f1f5f9;
}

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
  
  .avatar-section {
    gap: var(--space-md);
    margin-bottom: var(--space-lg);
    padding: var(--space-md);
  }
  
  .avatar {
    width: 76px;
    height: 76px;
    font-size: 38px;
  }
  
  .user-name {
    font-size: var(--font-size-xl);
  }
  
  .card {
    padding: var(--space-lg);
    margin-bottom: var(--space-md);
  }
  
  .compliance-tabs {
    gap: var(--space-sm);
    margin-bottom: var(--space-md);
    padding: 3px;
  }
  
  .compliance-tab {
    padding: var(--space-sm) var(--space-md);
    font-size: var(--font-size-sm);
  }
  
  .menu-item {
    padding: var(--space-md);
  }
  
  .menu-left {
    font-size: var(--font-size-sm);
    gap: var(--space-sm);
  }
  
  .menu-right {
    font-size: var(--font-size-xs);
    padding: 2px 8px;
  }
  
  .btn-secondary {
    padding: 8px;
    font-size: var(--font-size-sm);
    margin-top: var(--space-sm);
  }
  
  .btn-danger {
    padding: var(--space-md);
    margin-top: var(--space-lg);
    font-size: var(--font-size-sm);
  }
  
  .modal {
    padding: 24px 20px 48px;
  }
  
  .modal-title {
    font-size: var(--font-size-xl);
    margin-bottom: var(--space-lg);
  }
  
  .modal-field {
    margin-bottom: var(--space-md);
  }
  
  .modal-input {
    padding: var(--space-md);
  }
  
  .modal-buttons {
    margin-top: var(--space-lg);
    gap: var(--space-md);
  }
  
  .modal-btn {
    padding: var(--space-md);
  }
}

/* 横屏模式调整 */
@media screen and (orientation: landscape) {
  .modal {
    max-height: 70vh;
  }
  
  .modal-title {
    font-size: 18px;
    margin-bottom: 16px;
  }
  
  .modal-input {
    height: 44px;
    padding: 12px 14px;
  }
  
  .modal-buttons {
    margin-top: 16px;
    gap: 10px;
  }
  
  .modal-btn {
    padding: 12px;
    font-size: 14px;
  }
  
  .modal-scrollable {
    max-height: 65vh;
  }
}

/* iPhone 13 specific adjustments for keyboard */
@media screen and (max-width: 390px) and (orientation: portrait) {
  .modal {
    padding: 20px 16px 40px;
  }
  
  .modal-title {
    font-size: 18px;
    margin-bottom: 16px;
  }
  
  .modal-input {
    height: 46px;
    padding: 12px 14px;
    font-size: 16px;
  }
  
  .modal-buttons {
    margin-top: 16px;
    gap: 10px;
  }
  
  .modal-btn {
    padding: 12px;
    font-size: 14px;
  }
}
</style>
