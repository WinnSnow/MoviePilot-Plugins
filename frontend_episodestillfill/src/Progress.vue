<script setup lang="ts">
import { computed } from 'vue'
import { duration, stamp, type Status } from './types'
const props = defineProps<{ state: Status; compact?: boolean }>()
const batch = computed(() => props.state.batch)
const running = computed(() => batch.value && !batch.value.finished)
const percent = computed(() => {
  const b = batch.value
  return b?.total && b.phase !== 'discover' ? Math.floor(100 * b.processed / b.total) : 0
})
const title = computed(() => {
  const b = batch.value
  if (!props.state.enabled) return props.state.error ? '配置需要调整' : '插件未启用'
  if (!b) return props.state.queued ? '等待复查' : '等待首次任务'
  return {discover: '正在统计视频', scrape: '正在检查', refresh: '正在通知 Jellyfin', done: '上次任务已完成', error: '上次任务中断'}[b.phase]
})
const counters = computed(() => {
  const c = batch.value?.counts || {}
  return [
    { label: '无需补刮', value: (c.complete || 0) + (c.exists || 0) },
    { label: (batch.value?.preview ?? props.state.preview) ? '预览可补' : '已补文件',
      value: c.preview || c.saved || 0, color: 'success' },
    { label: '源端暂缺', value: c.missing || 0, color: 'warn' },
    { label: '跳过 / 失败', value: (c.skip || 0) + (c.error || 0), color: 'error' },
  ]
})
</script>

<template>
  <div class="esf-progress">
    <div class="esf-row esf-sub">
      <span>{{ batch?.source || '目录补漏' }} · {{ (batch?.preview ?? state.preview) ? '仅预览' : '仅补缺失' }}</span>
      <span v-if="batch">{{ batch.finished ? stamp(batch.finished, true) : '已用 ' + duration(state.time - batch.started) }}</span>
    </div>
    <div class="esf-row esf-focus">
      <div>
        <strong :class="{error: batch?.phase === 'error'}">{{ title }}</strong>
        <span v-if="running && batch?.phase === 'scrape'" class="esf-tag">{{ batch.action }}</span>
      </div>
      <b v-if="batch?.total && batch.phase !== 'discover'">{{ percent }}%</b>
    </div>
    <div class="esf-file" :title="batch?.current || state.next">
      <template v-if="running && batch">{{ batch.phase === 'refresh' ? '等待受理 ' + batch.pending + ' 条变更路径' : batch.current || batch.action }}</template>
      <template v-else-if="!state.enabled">{{ state.error || '请在插件配置中选择媒体目录并启用。' }}</template>
      <template v-else-if="state.next">待复查 · {{ state.next }}</template>
      <template v-else-if="batch">{{ batch.error || ('用时 ' + duration((batch.finished || state.time) - batch.started) + (batch.notified || batch.pending ? ' · Jellyfin 已受理 ' + batch.notified + '，待重试 ' + batch.pending : '')) }}</template>
      <template v-else>{{ compact ? '暂无记录' : '等待媒体库变动，或手动检查已有文件。' }}</template>
    </div>
    <div class="esf-bar" role="progressbar" aria-label="视频检查进度" :aria-valuenow="batch?.phase === 'discover' ? undefined : percent">
      <i :class="{discover: batch?.phase === 'discover', stopped: batch?.phase === 'error'}" :style="{width: percent + '%'}"/>
    </div>
    <div class="esf-row esf-sub">
      <span>{{ batch?.phase === 'discover' ? '已发现 ' + batch.total : '已检查 ' + (batch?.processed || 0) + ' / ' + (batch?.total || 0) }} 个视频</span>
      <span v-if="compact">待复查 {{ state.queued }}</span>
      <span v-else-if="batch?.counts.deferred">暂缓 {{ batch.counts.deferred }} 个</span>
      <span v-else-if="batch?.phase === 'scrape'">每 2 秒更新</span>
    </div>
    <div v-if="!compact" class="esf-counters">
      <div v-for="c in counters" :key="c.label">
        <b :class="c.value ? c.color : ''">{{ c.value }}</b>
        <span>{{ c.label }}</span>
      </div>
    </div>
  </div>
</template>
