<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import { root, stamp, duration, unwrap, type Api } from './types'
import { useStatus } from './useStatus'
import Progress from './Progress.vue'
import './panel.css'

const props = defineProps<{ api: Api; settings?: boolean; showSwitch?: boolean }>()
defineEmits(['switch', 'close'])
const { state: s, running, loading, fault, refresh } = useStatus(props.api, !props.settings)
const filter = ref('全部')
const query = ref('')
const starting = ref(false)
const notice = ref('')
const scope: Record<string,string> = {episode:'仅单集补图', images:'仅图片', all:'图片与 NFO'}
const health = computed(() => fault.value ? '连接失败' : !s.value ? '连接中' : !s.value.enabled
  ? (s.value.error ? '配置异常' : '未启用') : running.value ? '运行中' : s.value.queued ? '等待复查' : '待机中')
const logs = computed(() => {
  const term = query.value.trim().toLowerCase()
  return (s.value?.logs || []).filter(row => {
    if (filter.value === '需关注' ? ['success','info'].includes(row.level)
      : filter.value !== '全部' && filter.value !== row.kind) return false
    return !term || (row.kind + ' ' + row.message).toLowerCase().includes(term)
  }).reverse()
})
async function scan() {
  if (starting.value || running.value || !s.value?.enabled || fault.value) return
  const preview = s.value.preview
  if (!preview && !window.confirm('按已保存的配置检查全部目标，只写入缺失文件。确认开始补漏？')) return
  starting.value = true
  notice.value = ''
  try {
    const result = unwrap<{success: boolean; message: string}>(await props.api.post(root + '/scan', {preview}))
    if (!result?.success) notice.value = result?.message || '任务未启动，请刷新状态。'
  } catch {
    notice.value = '未收到任务响应，请先刷新查看运行状态。'
  } finally {
    await refresh()
    starting.value = false
  }
}
</script>

<template>
  <section class="esf" :class="{'esf-config':settings}" aria-label="TMDB 智能补刮">
    <header class="esf-row esf-head">
      <div class="esf-logo"><Icon name="mark"/></div>
      <div class="esf-title">
        <h2>TMDB 智能补刮</h2>
        <span>{{ settings ? '插件配置' : '运行面板' }}{{ s ? ' · v' + s.version : '' }}</span>
      </div>
      <span class="esf-life" :class="{online: s?.enabled && !fault}" role="status">{{ health }}</span>
      <button type="button" class="esf-btn icon" aria-label="刷新状态" title="刷新状态" @click="refresh" :disabled="loading">
        <Icon name="refresh" :class="{'esf-spin':loading}"/>
      </button>
      <button v-if="showSwitch !== false" type="button" class="esf-btn" :aria-label="settings ? '运行面板' : '插件配置'" @click="$emit('switch')">
        <Icon :name="settings ? 'panel' : 'settings'"/><span>{{ settings ? '运行面板' : '配置' }}</span>
      </button>
      <button type="button" class="esf-btn icon" aria-label="关闭" @click="$emit('close')"><Icon name="close"/></button>
    </header>
    <div class="esf-body">
      <div v-if="fault || notice || (settings && s?.error)" role="alert" class="esf-alert">
        {{ fault || notice || s?.error }}
        <button v-if="notice && !fault" type="button" class="esf-btn icon" aria-label="关闭提醒" @click="notice=''"><Icon name="close"/></button>
      </div>
      <template v-if="settings">
        <div v-if="s?.batch && running" class="esf-now">{{ s.batch.source }} · {{ s.batch.action }}　{{ s.batch.current }}（{{ s.batch.processed }}/{{ s.batch.total }}）</div>
        <slot/>
      </template>
      <template v-else-if="s">
        <div class="esf-grid">
          <section class="esf-box">
            <div class="esf-row esf-heading">
              <h3><Icon name="pulse"/>刮削进度</h3>
              <button v-if="s.enabled" type="button" class="esf-btn primary" :disabled="starting || running || !!fault" @click="scan">
                <Icon name="play"/>{{ running || starting ? '任务进行中' : s.preview ? '立即预览' : '立即补漏' }}
              </button>
              <button v-else-if="showSwitch !== false" type="button" class="esf-btn primary" @click="$emit('switch')">打开配置</button>
            </div>
            <Progress :state="s"/>
          </section>
          <section class="esf-box">
            <div class="esf-row esf-heading">
              <h3><Icon name="monitor"/>监控与队列</h3>
              <span class="esf-tag">{{ !s.enabled ? '未启用' : s.preview ? '仅预览' : '仅补缺失' }}</span>
            </div>
            <dl class="esf-facts">
              <div><dt>目录监控</dt><dd :class="{warn:/失败|不可用|缺少/.test(s.watcher)}">{{ s.watcher }}</dd></div>
              <div><dt>补刮范围</dt><dd>{{ scope[s.scope] || '—' }}{{ s.roots ? ' · ' + s.roots + ' 个目标' : '' }}</dd></div>
              <div><dt>MP 事件</dt><dd>{{ s.auto ? '已开启' : '关闭' }}{{ s.delay ? ' · 等待 ' + s.delay + ' 秒' : '' }}</dd></div>
              <div><dt>目录补漏</dt><dd>{{ s.hours ? '每 ' + s.hours + ' 小时' : '—' }}</dd></div>
              <div><dt>Jellyfin</dt><dd>{{ s.server || '未配置' }}</dd></div>
            </dl>
            <div class="esf-queue">
              <div class="esf-row"><b>待复查 {{ s.queued }}</b><span>其中重试 {{ s.retries }}</span></div>
              <div v-if="s.next" class="esf-next">{{ s.wait ? duration(s.wait) + '后到期' : '已到期，等待调度' }} · {{ s.next }}</div>
            </div>
          </section>
        </div>
        <section class="esf-box esf-log">
          <div class="esf-row esf-heading">
            <h3><Icon name="log"/>运行日志 <small>{{ logs.length }}</small></h3>
            <label class="esf-search"><Icon name="search"/><input type="search" aria-label="搜索日志" placeholder="搜索片名或日志" v-model="query"/></label>
          </div>
          <div class="esf-row esf-filters">
            <div>
              <button type="button" v-for="tab in ['全部','已补','预览','需关注','Jellyfin']" :key="tab"
                      :aria-pressed="filter === tab" @click="filter=tab">{{ tab }}</button>
            </div>
            <span>{{ fault ? '上次同步' : '更新于' }} {{ stamp(s.time) }}</span>
          </div>
          <ol v-if="logs.length" class="esf-entries" tabindex="0" aria-label="最近 120 条插件日志，最新在前">
            <li v-for="row in logs" :key="row.id">
              <time :title="stamp(row.at,true)">{{ stamp(row.at, true).slice(0,5) === stamp(s.time,true).slice(0,5) ? stamp(row.at) : stamp(row.at,true) }}</time>
              <span :class="['esf-kind', row.level]">{{ row.kind }}</span>
              <span>{{ row.message }}</span>
            </li>
          </ol>
          <div v-else class="esf-empty">{{ s.logs.length ? '没有匹配的运行记录' : '暂无运行记录' }}</div>
        </section>
      </template>
      <p v-else-if="!fault" class="esf-empty">正在读取运行状态…</p>
    </div>
  </section>
</template>
