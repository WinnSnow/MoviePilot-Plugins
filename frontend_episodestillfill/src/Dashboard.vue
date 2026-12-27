<script setup lang="ts">
import type { Api } from './types'
import { useStatus } from './useStatus'
import Progress from './Progress.vue'
import Icon from './Icon.vue'
import './panel.css'
defineOptions({inheritAttrs:false})
const props = withDefaults(defineProps<{api: Api; allowRefresh?: boolean}>(), {allowRefresh:true})
const { state, fault, refresh } = useStatus(props.api, false, () => props.allowRefresh !== false)
</script>

<template>
  <section class="esf esf-widget">
    <div class="esf-row">
      <h3><Icon name="mark"/>TMDB 智能补刮</h3>
      <button type="button" class="esf-btn icon" aria-label="刷新状态" @click="refresh"><Icon name="refresh"/></button>
    </div>
    <div v-if="fault" role="alert" class="error">{{ fault }}</div>
    <Progress v-if="state" :state="state" compact />
    <div v-else-if="!fault">正在读取状态…</div>
  </section>
</template>
