<template>
  <span v-if="!isTradingTime && showAsset" class="non-trading-tip">非交易时间</span>
</template>

<script setup lang="ts">
interface Props {
  isTradingTime: boolean
  showAsset: boolean
}

defineProps<Props>()
</script>

<style scoped>
.non-trading-tip {
  font-size: 8px;
  color: #64748b;
  background: #f1f5f9;
  padding: 1px 6px;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
  margin-left: 4px;
  font-weight: 500;
}
</style>