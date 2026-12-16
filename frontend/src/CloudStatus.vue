<script setup lang="ts">
import { computed } from 'vue'
import { v3 } from './target'
import { stamp, type Status } from './types'

const props = defineProps<{ status?: Status }>()
const local = computed(() => props.status?.login?.valid && props.status?.health?.keepalive === '正常')
const standby = computed(() => !v3 && !!props.status?.login?.valid && props.status?.cloud_configured)
</script>

<template>
  <template v-if="status?.login">
    <div class="wg-row">
      <div>
        <b>本地会话 · {{ status.cookie_source || '暂无来源' }}</b>
        <small>最近保活 · {{ stamp(status.times?.keepalive, true) }}</small>
      </div>
      <span class="wg-badge" :class="local ? 'ok' : 'wait'">
        <i/>{{ local ? '有效' : status.login.valid ? '待复核' : status.login.label }}
      </span>
    </div>
    <p v-if="status.health?.keepalive && !local" class="wg-hint">保活结果 · {{ status.health.keepalive }}</p>
    <div v-if="status.cloud_enabled">
      <b>云端会话</b>
      <small>上次云端核验 · {{ stamp(status.times?.cloud, true) }}</small>
    </div>
    <p class="wg-note" :class="{ 'wg-warn': !standby && status.cloud_enabled && status.health?.cloud && status.health.cloud !== '正常' }">
      {{ status.health?.cloud_status || '待检查' }}
    </p>
    <p v-if="status.times?.cloud_test" class="wg-hint">
      上次连接测试 · {{ stamp(status.times.cloud_test, true) }}<br>{{ status.health.cloud_test }}
    </p>
  </template>
  <div class="wg-hint">
    <p v-if="v3">同步会单独核验云端的企微 Cookie，保留有效的本地登录。</p>
    <p v-else>启动、定时检查和「立即同步」均优先核验本地会话。仅在本地会话缺失或确认失效时，才从云端恢复。</p>
    <p>连接测试会单独读取并解密云端数据，不校验登录。插件不会上传 Cookie。</p>
  </div>
</template>
