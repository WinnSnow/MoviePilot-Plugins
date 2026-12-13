<script setup lang="ts">
import { ref, watch } from 'vue'
import Icon from './Icon.vue'
import { root, unique, unwrap, type Api } from './types'

type Probe = { host: string; ip: string; ip_masked: string; error: string }
type Report = { success: boolean; message: string; ip?: string; ip_masked?: string; results?: Probe[] }
const props = defineProps<{ api: Api; defaults?: string[]; pending?: boolean; timeout: number }>()
const sources = defineModel<string>({ required: true })
const report = ref<Report>()
const busy = ref(false)
const reveal = ref(false)
function clear() {
  report.value = undefined
  reveal.value = false
}
watch([sources, () => props.timeout], clear)

async function test() {
  if (busy.value) return
  clear()
  const draft = sources.value
  const timeout = props.timeout
  busy.value = true
  let result: Report
  try {
    result = unwrap(await props.api.post(root + '/test_ip', { ip_sources: unique(draft), timeout }))
    if (typeof result?.success !== 'boolean') throw Error()
  } catch {
    result = { success: false, message: '检测请求失败，请检查 MoviePilot 连接和管理员权限。' }
  } finally {
    busy.value = false
  }
  if (sources.value === draft && props.timeout === timeout) report.value = result
}
</script>

<template>
  <section class="wg-panel">
    <h3>公网 IPv4 查询源</h3>
    <p v-if="pending" class="wg-note wg-warn" role="alert">国内默认源已生效，请重新保存配置以完成升级。</p>
    <p class="wg-hint">国内网站和企微都直连时，使用国内默认源。每行一个 HTTPS 地址，超过半数返回相同的公网 IPv4 才会采用。</p>
    <label class="wg-field"><textarea v-model="sources" aria-label="公网 IP 查询源" rows="3" spellcheck="false"/></label>
    <div class="wg-buttons">
      <button type="button" :disabled="busy" @click="test">
        <Icon name="refresh" :class="{ 'wg-spin': busy }"/>{{ busy ? '检测中…' : '仅检测 IP' }}
      </button>
      <button v-if="defaults?.length" class="wg-link" type="button" @click="sources = defaults.join('\n')">恢复国内默认源</button>
    </div>
    <p class="wg-hint">由 MoviePilot 服务器查询上方地址。检测不保存配置，也不修改企微白名单。</p>
    <div v-if="report" class="wg-probes" role="status">
      <div class="wg-note" :class="{ 'wg-warn': !report.success }">
        <span>
          <b v-if="report.success">检测到 {{ reveal ? report.ip : report.ip_masked }}<br/></b>
          {{ report.message }}
        </span>
        <button v-if="report.results?.some(row => row.ip)" type="button" class="wg-plain"
                :aria-label="reveal ? '隐藏检测 IP' : '显示检测 IP'" @click="reveal = !reveal">
          <Icon :name="reveal ? 'hidden' : 'view'"/>
        </button>
      </div>
      <div v-for="(row, index) in report.results" :key="index" class="wg-row">
        <span>{{ row.host }}</span>
        <span :class="row.ip && row.ip === report.ip ? 'ok' : 'wait'">
          {{ row.error || (reveal ? row.ip : row.ip_masked) }}
          <small v-if="row.ip && report.ip && row.ip !== report.ip">与多数结果不同</small>
        </span>
      </div>
    </div>
  </section>
</template>
