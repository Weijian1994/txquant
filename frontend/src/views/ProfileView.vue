<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { showToast } from 'vant'
import { useUserStore } from '../stores/user'
import {
  getAccountFuture,
  getComplianceFuture,
  getMe,
  postComplianceReport,
  postComplianceAgreement,
  postComplianceTestRecord,
  postComplianceConfirmation,
  postAvatar,
  putUsername,
  putAuthPassword,
} from '../api/user'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'

const router = useRouter()
const userStore = useUserStore()

const accountFuture = ref<{ account_id: string; mode: string } | null>(null)
const compliance = ref<Record<string, unknown>>({})
const showPwd = ref(false)
const pwdAction = ref<'username' | 'password' | ''>('')
const avatarUrl = ref<string | null>(null)
const usernameDisplay = ref('alex')
const newUsername = ref('')
const showUsernameDialog = ref(false)
const showPasswordDialog = ref(false)
const oldPwd = ref('')
const newPwd = ref('')
const confirmPwd = ref('')
const complianceTab = ref<'stock' | 'future'>('future')
const showTestRecordModal = ref(false)
const testRecordForm = ref({ testDate: '', testDesc: '' })
const testRecordFile = ref<File | null>(null)
const showConfirmationModal = ref(false)
const confirmationFile = ref<File | null>(null)

onMounted(async () => {
  try {
    const r = await getMe()
    if (r.data.code === 0 && r.data.data) {
      usernameDisplay.value = r.data.data.username || 'alex'
      if (r.data.data.avatar) avatarUrl.value = r.data.data.avatar
    }
  } catch {}
  try {
    const r = await getAccountFuture()
    if (r.data.code === 0 && r.data.data) accountFuture.value = r.data.data
  } catch {}
  try {
    const r = await getComplianceFuture()
    if (r.data.code === 0 && r.data.data) compliance.value = r.data.data as Record<string, unknown>
  } catch {}
})

async function refreshCompliance() {
  try {
    const r = await getComplianceFuture()
    if (r.data.code === 0 && r.data.data) compliance.value = r.data.data as Record<string, unknown>
  } catch {}
}

function goBinding() {
  router.push('/account-binding')
}

function onStockComplianceTab() {
  showToast('暂未开放')
}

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

function openReportModal() {
  const rd = compliance.value.report_data as Record<string, string> | undefined
  if (rd) {
    reportForm.value = {
      broker: rd.broker || '',
      account: rd.account || '',
      software_name: rd.software_name || '',
      software_version: rd.software_version || '',
      developer: rd.developer || '',
      strategy_desc: rd.strategy_desc || '',
    }
  } else {
    reportForm.value = { broker: '', account: '', software_name: '', software_version: '', developer: '', strategy_desc: '' }
  }
  showReportModal.value = true
}

function openAgreementModal() {
  showAgreementModal.value = true
}

const agreementChecked = ref(false)

async function submitReport() {
  const f = reportForm.value
  if (!f.broker?.trim() || !f.account?.trim() || !f.software_name?.trim()) {
    showToast('请填写必填项：经纪商、账户、软件名称')
    return
  }
  try {
    const r = await postComplianceReport(f)
    if (r.data.code === 0) {
      showReportModal.value = false
      showToast('报告已提交')
      refreshCompliance()
    } else showToast(r.data.msg || '提交失败')
  } catch {
    showToast('提交失败')
  }
}

async function submitAgreement() {
  if (!agreementChecked.value) {
    showToast('请先勾选同意协议')
    return
  }
  try {
    const r = await postComplianceAgreement()
    if (r.data.code === 0) {
      showAgreementModal.value = false
      agreementChecked.value = false
      showToast('签署成功')
      refreshCompliance()
    } else showToast(r.data.msg || '签署失败')
  } catch {
    showToast('签署失败')
  }
}

const bindingCount = computed(() => {
  const future = accountFuture.value?.account_id ? 1 : 0
  return `已配置 ${future}/2`
})

const complianceStatusText = computed(() => {
  const s = compliance.value.status as string
  if (s === 'submitted') return '已提交'
  if (s === 'confirmed') return '已确认'
  return '待提交'
})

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
    const r = await postAvatar(file)
    if (r.data.code === 0 && r.data.data?.avatar) {
      avatarUrl.value = r.data.data.avatar
      showToast('头像已更新')
    } else {
      showToast(r.data.msg || '上传失败')
    }
  } catch {
    showToast('上传失败')
  }
}

const pendingUsernameSubmit = ref('')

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

function onPwdConfirm(password: string) {
  showPwd.value = false
  if (pwdAction.value === 'username') {
    const name = pendingUsernameSubmit.value
    pwdAction.value = ''
    if (!name) return
    putUsername(name, password)
      .then((r) => {
        if (r.data.code === 0) {
          usernameDisplay.value = name
          showToast('操作成功')
        } else showToast(r.data.msg || '修改失败')
      })
      .catch(() => showToast('修改失败'))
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
  try {
    const r = await putAuthPassword(oldPwd.value, newPwd.value, oldPwd.value)
    if (r.data.code === 0) {
      showPasswordDialog.value = false
      showToast('密码已修改')
    } else showToast(r.data.msg || '修改失败')
  } catch {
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
  if (file) testRecordFile.value = file
  ;(e.target as HTMLInputElement).value = ''
}

async function submitTestRecord() {
  if (!testRecordFile.value) {
    showToast('请选择要上传的文件')
    return
  }
  try {
    const r = await postComplianceTestRecord(testRecordFile.value)
    if (r.data.code === 0) {
      showTestRecordModal.value = false
      showToast('测试记录已上传')
      refreshCompliance()
    } else showToast(r.data.msg || '上传失败')
  } catch {
    showToast('上传失败')
  }
}

function openConfirmationModal() {
  confirmationFile.value = null
  showConfirmationModal.value = true
}

function onConfirmationFileChange(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (file) confirmationFile.value = file
  ;(e.target as HTMLInputElement).value = ''
}

async function submitConfirmation() {
  if (!confirmationFile.value) {
    showToast('请选择要上传的文件')
    return
  }
  try {
    const r = await postComplianceConfirmation(confirmationFile.value)
    if (r.data.code === 0) {
      showConfirmationModal.value = false
      showToast('确认函已上传，合规状态更新')
      refreshCompliance()
    } else showToast(r.data.msg || '上传失败')
  } catch {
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
          {{ avatarUrl ? '' : '👤' }}
          <span class="avatar-overlay">点击上传</span>
        </div>
        <input type="file" accept="image/*" class="hidden" @change="onAvatarChange" />
      </label>
      <div class="user-info">
        <div class="user-name-row">
          <span class="user-name">{{ usernameDisplay }}</span>
          <span class="edit-icon" @click="openPasswordFor('username')">✏️</span>
        </div>
        <div class="muted">个人账号</div>
      </div>
    </div>
    <div class="card" style="border: 1px solid #e2e8f0;">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
        <span style="font-weight:600; color:#0f172a;">🔐 账户绑定</span>
        <span class="muted">{{ bindingCount }}</span>
      </div>
      <div style="display: flex; justify-content: space-between; padding: 8px 0; border-bottom: 1px solid #f1f5f9;">
        <span class="muted">股票 · 国金证券</span>
        <span class="muted" style="color: #94a3b8;">暂缓</span>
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
      <div class="menu-item" @click="openReportModal"><span class="menu-left">📄 程序化交易报告</span><span class="menu-right">{{ compliance.report_data ? '已填写' : '去填写' }}</span></div>
      <div class="menu-item" @click="openAgreementModal"><span class="menu-left">✍️ 委托协议签署</span><span class="menu-right">{{ compliance.agreement_signed ? '已签署' : '未签署' }}</span></div>
      <div class="menu-item" @click="openTestRecordModal"><span class="menu-left">📎 上传测试记录</span><span class="menu-right">{{ compliance.test_record_file ? '已上传' : '0个文件' }}</span></div>
      <div class="menu-item" @click="openConfirmationModal"><span class="menu-left">📁 上传确认函</span><span class="menu-right">{{ compliance.confirmation_file ? '已上传' : '未上传' }}</span></div>
    </div>
    <div class="card" style="margin-top: 12px;">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
        <span style="font-weight:600; color:#0f172a;">🔐 账号安全</span>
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

    <van-popup :show="showUsernameDialog" position="bottom" round @click-overlay="showUsernameDialog = false">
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

    <van-popup :show="showPasswordDialog" position="bottom" round @click-overlay="showPasswordDialog = false">
      <div class="modal">
        <div class="modal-title">修改登录密码</div>
        <div class="modal-field">
          <div class="modal-label">原密码</div>
          <div class="password-wrapper">
            <input v-model="oldPwd" type="password" class="modal-input" placeholder="原密码" />
            <span class="eye-icon" @click="oldPwd = oldPwd">👁️</span>
          </div>
        </div>
        <div class="modal-field">
          <div class="modal-label">新密码</div>
          <div class="password-wrapper">
            <input v-model="newPwd" type="password" class="modal-input" placeholder="新密码" />
            <span class="eye-icon" @click="newPwd = newPwd">👁️</span>
          </div>
        </div>
        <div class="modal-field">
          <div class="modal-label">确认新密码</div>
          <div class="password-wrapper">
            <input v-model="confirmPwd" type="password" class="modal-input" placeholder="确认新密码" />
            <span class="eye-icon" @click="confirmPwd = confirmPwd">👁️</span>
          </div>
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showPasswordDialog = false">取消</div>
          <div class="modal-btn confirm" @click="submitPasswordChange">确认</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showReportModal" position="bottom" round @click-overlay="showReportModal = false">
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

    <van-popup :show="showAgreementModal" position="bottom" round @click-overlay="showAgreementModal = false">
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

    <van-popup :show="showTestRecordModal" position="bottom" round @click-overlay="showTestRecordModal = false">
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
          <div style="border:2px dashed #e2e8f0; border-radius:16px; padding:20px; text-align:center; color:#64748b;">
            <label class="file-upload-area">
              <input type="file" accept=".pdf,.jpg,.jpeg,.png" class="hidden" @change="onTestRecordFileChange" />
              <span>{{ testRecordFile ? testRecordFile.name : '点击选择文件' }}</span>
            </label>
          </div>
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showTestRecordModal = false">取消</div>
          <div class="modal-btn confirm" @click="submitTestRecord">上传</div>
        </div>
      </div>
    </van-popup>

    <van-popup :show="showConfirmationModal" position="bottom" round @click-overlay="showConfirmationModal = false">
      <div class="modal">
        <div class="modal-title">上传确认函</div>
        <div class="modal-field">
          <div class="modal-label">期货公司确认函</div>
          <div style="border:2px dashed #2563eb; border-radius:16px; padding:30px; text-align:center; margin-bottom:20px;">
            <div style="font-size:40px;">📸</div>
            <div style="color:#64748b;">点击选择图片</div>
            <label class="file-upload-area">
              <input type="file" accept=".pdf,.jpg,.jpeg,.png" class="hidden" @change="onConfirmationFileChange" />
              <span v-if="confirmationFile" style="display:block; margin-top:10px;">{{ confirmationFile.name }}</span>
            </label>
          </div>
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showConfirmationModal = false">取消</div>
          <div class="modal-btn confirm" @click="submitConfirmation">上传</div>
        </div>
      </div>
    </van-popup>
  </div>
</template>

<style scoped>
.avatar-wrap {
  cursor: pointer;
  display: block;
}

.avatar {
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 36px;
}

.avatar-wrap:hover .avatar-overlay {
  opacity: 1;
}

.hidden {
  position: absolute;
  width: 0;
  height: 0;
  opacity: 0;
  pointer-events: none;
}

.file-upload-area {
  display: block;
  cursor: pointer;
}

.stock-pending {
  color: #94a3b8;
}

.compliance-menu {
  margin-bottom: 16px;
}

.ok {
  color: #10b981;
}
</style>
