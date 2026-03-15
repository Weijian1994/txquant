<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { showToast } from 'vant'
import { getAccountFuture, getAccountSummary, getPositions, closePositions } from '../api/user'
import { getStrategies, startAllStrategies, pauseAllStrategies } from '../api/strategy'
import { useWebSocket, buildWsUrl } from '../composables/useWebSocket'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'

const router = useRouter()
const modeLabel = ref('📊 期货模拟')
const totalAsset = ref(0)
const todayPnl = ref(0)
const strategyStatus = ref<'running' | 'paused'>('paused')
const positions = ref<Array<{ symbol?: string; direction?: string; volume?: number; unrealized_pnl?: number; mode?: string; [k: string]: unknown }>>([])
const selectedSymbols = ref<string[]>([])
const showPwd = ref(false)
const pwdFor = ref<'start' | 'pause' | 'close' | null>(null)

const modeMap: Record<string, string> = {
  sim: '📊 期货模拟',
  real: '📊 期货实盘',
}

function formatMoney(n: number) {
  return '¥' + n.toLocaleString('zh-CN', { maximumFractionDigits: 0 })
}
const todayPnlText = computed(() => {
  const n = todayPnl.value
  if (n >= 0) return '+' + n.toLocaleString('zh-CN')
  return n.toLocaleString('zh-CN')
})
const todayPnlClass = computed(() => (todayPnl.value >= 0 ? 'profit-positive' : 'profit-negative'))

const { connect } = useWebSocket(
  buildWsUrl(localStorage.getItem('token') || ''),
  (msg: { type?: string; data?: unknown }) => {
    if (msg?.type === 'account' && msg.data != null && typeof msg.data === 'object' && !Array.isArray(msg.data)) {
      const d = msg.data as { total_asset?: number; today_pnl?: number }
      if (typeof d.total_asset === 'number') totalAsset.value = d.total_asset
      if (typeof d.today_pnl === 'number') todayPnl.value = d.today_pnl
    }
    if (msg?.type === 'position' && Array.isArray(msg.data)) {
      positions.value = (msg.data as Array<{ symbol?: string; [k: string]: unknown }>) || []
    }
  }
)

async function refreshStrategyStatus() {
  try {
    const r = await getStrategies()
    if (r.data.code === 0 && r.data.data?.status) {
      strategyStatus.value = r.data.data.status === 'running' ? 'running' : 'paused'
    }
  } catch {}
}

async function refreshPositions() {
  try {
    const r = await getPositions()
    if (r.data.code === 0 && Array.isArray(r.data.data)) {
      positions.value = r.data.data
    }
  } catch {}
}

function toggleStrategy() {
  if (strategyStatus.value === 'running') {
    pwdFor.value = 'pause'
    showPwd.value = true
  } else {
    pwdFor.value = 'start'
    showPwd.value = true
  }
}

function onStrategyPwdConfirm(password: string) {
  showPwd.value = false
  const forWhat = pwdFor.value
  pwdFor.value = null
  if (forWhat === 'start') {
    startAllStrategies(password).then((r) => {
      if (r.data.code === 0) {
        strategyStatus.value = 'running'
        showToast('操作成功')
      } else showToast(r.data.msg || '操作失败')
    }).catch(() => showToast('操作失败'))
  } else if (forWhat === 'pause') {
    pauseAllStrategies(password).then((r) => {
      if (r.data.code === 0) {
        strategyStatus.value = 'paused'
        showToast('操作成功')
      } else showToast(r.data.msg || '操作失败')
    }).catch(() => showToast('操作失败'))
  }
}

function togglePositionSelect(symbol: string) {
  const i = selectedSymbols.value.indexOf(symbol)
  if (i >= 0) selectedSymbols.value = selectedSymbols.value.filter((s) => s !== symbol)
  else selectedSymbols.value = [...selectedSymbols.value, symbol]
}

function getPosPnl(pos: { unrealized_pnl?: number; [k: string]: unknown }) {
  const pnl = pos.unrealized_pnl
  if (typeof pnl !== 'number') return ''
  return pnl >= 0 ? `+${pnl}` : String(pnl)
}

function getPosPnlClass(pos: { unrealized_pnl?: number; [k: string]: unknown }) {
  const pnl = pos.unrealized_pnl
  if (typeof pnl !== 'number') return ''
  return pnl >= 0 ? 'profit-positive' : 'profit-negative'
}

function openClosePwd() {
  if (selectedSymbols.value.length === 0) {
    showToast('请先选择要平仓的品种')
    return
  }
  pwdFor.value = 'close'
  showPwd.value = true
}

function onClosePwdConfirm(password: string) {
  showPwd.value = false
  pwdFor.value = null
  closePositions(selectedSymbols.value, password).then((r) => {
    if (r.data.code === 0) {
      showToast('操作成功')
      selectedSymbols.value = []
      refreshPositions()
    } else showToast(r.data.msg || '平仓失败')
  }).catch(() => showToast('平仓失败'))
}

function onPwdConfirm(password: string) {
  if (pwdFor.value === 'close') onClosePwdConfirm(password)
  else onStrategyPwdConfirm(password)
}

onMounted(async () => {
  try {
    const [futureRes, summaryRes] = await Promise.all([getAccountFuture(), getAccountSummary()])
    if (futureRes.data?.code === 0 && futureRes.data?.data?.mode) {
      modeLabel.value = modeMap[futureRes.data.data.mode] ?? `📊 ${futureRes.data.data.mode}`
    }
    if (summaryRes.data?.code === 0 && summaryRes.data?.data) {
      const d = summaryRes.data.data
      if (typeof d.total_asset === 'number') totalAsset.value = d.total_asset
      if (typeof d.today_pnl === 'number') todayPnl.value = d.today_pnl
    }
  } catch {}
  await refreshStrategyStatus()
  await refreshPositions()
  const token = localStorage.getItem('token')
  if (token) connect()
})
</script>

<template>
  <div class="page home-page">
    <div class="header">
      <span class="header-title">天行量化</span>
      <span class="header-icon" @click="router.push('/config')" data-tooltip="品种配置">⚙️</span>
    </div>
    <div class="mode-tag" :class="modeLabel.includes('实盘') ? 'live' : 'sim'">{{ modeLabel }}</div>
    <div class="asset-card">
      <div class="asset-row">
        <span class="asset-label">总资产</span>
        <span class="asset-value">{{ formatMoney(totalAsset) }}</span>
      </div>
      <div class="asset-row">
        <span class="asset-label">今日盈亏</span>
        <span class="asset-value" :class="todayPnlClass">{{ todayPnlText }}</span>
      </div>
    </div>
    <div class="card switch-row">
      <span class="switch-label">策略总开关</span>
      <div
        class="ios-switch"
        :class="{ active: strategyStatus === 'running' }"
        role="button"
        tabindex="0"
        @click="toggleStrategy"
      />
    </div>
    <div class="section-title">
      <span>当前持仓</span>
      <span class="muted">{{ positions.length }} 笔</span>
    </div>
    <div class="card position-list">
      <template v-if="positions.length">
        <div
          v-for="(pos, i) in positions"
          :key="(pos.symbol as string) ?? i"
          class="position-item"
          @click="togglePositionSelect((pos.symbol as string) ?? '')"
        >
          <input
            type="checkbox"
            class="position-checkbox"
            :checked="selectedSymbols.includes((pos.symbol as string) ?? '')"
            @change="togglePositionSelect((pos.symbol as string) ?? '')"
            @click.stop
          />
          <div class="pos-content">
            <div class="pos-left">
              <span class="symbol">{{ pos.symbol }}</span>
              <span class="direction-tag">{{ pos.direction === 'long' ? '多' : '空' }}</span>
              <span class="pos-detail">{{ pos.volume ?? 0 }}手</span>
              <span class="pos-mode-tag" :class="pos.mode === 'real' ? 'live' : 'sim'">
                {{ pos.mode === 'real' ? '实盘' : '模拟' }}
              </span>
            </div>
            <span v-if="getPosPnl(pos)" class="pos-pnl" :class="getPosPnlClass(pos)">{{ getPosPnl(pos) }}</span>
          </div>
        </div>
      </template>
      <div v-else class="muted position-empty">暂无持仓</div>
    </div>
    <button class="btn-danger" @click="openClosePwd">平仓所选 ({{ selectedSymbols.length }})</button>

    <PasswordConfirmDialog
      :show="showPwd"
      :title="pwdFor === 'close' ? '输入密码确认平仓' : '验证密码'"
      @confirm="onPwdConfirm"
      @cancel="showPwd = false; pwdFor = null"
    />
  </div>
</template>

<style scoped>
.home-page {
  min-height: 100vh;
}

.position-list {
  min-height: 60px;
  padding: 0 16px;
}

.position-empty {
  padding: 24px;
  text-align: center;
}
</style>
