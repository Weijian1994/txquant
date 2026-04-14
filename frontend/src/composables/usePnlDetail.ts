import { h } from 'vue'
import { showConfirmDialog } from 'vant'

interface PnlDetailOptions {
  todayPnl?: number
  realizedPnl?: number
  floatingPnl?: number
  showAsset: boolean
}

/**
 * 盈亏详情弹窗组合式函数
 * 提供显示盈亏详情弹窗的功能
 */
export function usePnlDetail() {
  // 提取公共函数处理盈亏值的格式化
  function formatPnlDisplay(pnl: number | undefined, showAsset: boolean) {
    if (!showAsset) return '***'
    const n = pnl ?? 0
    const absN = Math.abs(n)
    if (n > 0) return '+' + absN.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    if (n < 0) return '-' + absN.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    return '0.00'
  }
  
  function getPnlColor(pnl: number | undefined) {
    const n = pnl ?? 0
    if (n > 0) return 'var(--color-danger)'
    if (n < 0) return 'var(--color-success)'
    return 'var(--color-text-secondary)'
  }

  /**
   * 显示盈亏详情弹窗
   * @param options 盈亏详情选项
   */
  function showPnlDetail(options: PnlDetailOptions) {
    const { todayPnl = 0, realizedPnl = 0, floatingPnl = 0, showAsset } = options
    
    showConfirmDialog({
      title: '盈亏详情',
      messageAlign: 'left',
      width: '320px',
      message: () => h('div', { style: { textAlign: 'left', lineHeight: '1.7', fontSize: '14px' } }, [
        h('div', { style: { marginBottom: '14px' } }, [
          h('div', { style: { fontWeight: 'bold', color: '#1e293b', marginBottom: '10px', fontSize: '14px' } }, '盈亏明细'),
          h('div', { style: { marginBottom: '6px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' } }, [
            h('span', { style: { color: '#475569' } }, [
              h('span', { style: { color: '#3b82f6', fontWeight: '600', marginRight: '8px' } }, '•'),
              ' 今日盈亏：'
            ]),
            h('span', { style: { fontWeight: '600', color: getPnlColor(todayPnl) } }, 
              formatPnlDisplay(todayPnl, showAsset)
            )
          ]),
          h('div', { style: { marginBottom: '6px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' } }, [
            h('span', { style: { color: '#475569' } }, [
              h('span', { style: { color: '#3b82f6', fontWeight: '600', marginRight: '8px' } }, '•'),
              ' 已实现盈亏：'
            ]),
            h('span', { style: { fontWeight: '600', color: getPnlColor(realizedPnl) } }, 
              formatPnlDisplay(realizedPnl, showAsset)
            )
          ]),
          h('div', { style: { display: 'flex', alignItems: 'center', justifyContent: 'space-between' } }, [
            h('span', { style: { color: '#475569' } }, [
              h('span', { style: { color: '#3b82f6', fontWeight: '600', marginRight: '8px' } }, '•'),
              ' 浮动盈亏：'
            ]),
            h('span', { style: { fontWeight: '600', color: getPnlColor(floatingPnl) } }, 
              formatPnlDisplay(floatingPnl, showAsset)
            )
          ])
        ]),
        h('div', { style: { marginTop: '16px', paddingTop: '14px', borderTop: '1px solid #e2e8f0' } }, [
          h('div', { style: { fontWeight: 'bold', color: '#1e293b', marginBottom: '10px', fontSize: '14px' } }, '盈亏说明'),
          h('div', { style: { color: '#475569', marginBottom: '6px' } }, [
            h('span', { style: { color: '#3b82f6', fontWeight: '600', marginRight: '8px' } }, '•'),
            ' 已实现盈亏：已平仓交易的盈亏'
          ]),
          h('div', { style: { color: '#475569', marginBottom: '6px' } }, [
            h('span', { style: { color: '#3b82f6', fontWeight: '600', marginRight: '8px' } }, '•'),
            ' 浮动盈亏：当前持仓的未实现盈亏'
          ]),
          h('div', { style: { color: '#475569' } }, [
            h('span', { style: { color: '#3b82f6', fontWeight: '600', marginRight: '8px' } }, '•'),
            ' 今日盈亏 = 已实现盈亏 + 浮动盈亏'
          ])
        ])
      ]),
      confirmButtonText: '确定',
      showCancelButton: false,
      onConfirm: () => {
        // 确认操作
      }
    })
  }

  return {
    showPnlDetail
  }
}