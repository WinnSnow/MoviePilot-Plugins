<script setup lang="ts">
import Icon from './Icon.vue'
import { stamp, type HistoryItem } from './types'

defineProps<{ progress: string; result?: HistoryItem }>()
defineEmits(['logs'])
</script>

<template>
  <div v-if="progress || result?.at" role="status" aria-live="polite" class="wg-note wg-ip-activity"
       :class="{ 'wg-warn': !progress && result?.level !== 'info' }">
    <div class="wg-row">
      <b class="wg-line" v-if="progress"><Icon name="refresh" class="wg-spin"/>IP 任务执行中</b>
      <b v-else-if="result">{{ result.kind }} · {{ stamp(result.at, true) }}</b>
      <button type="button" class="wg-link" @click="$emit('logs')">查看日志 <Icon name="arrow"/></button>
    </div>
    <span>{{ progress || result?.message }}</span>
  </div>
</template>
