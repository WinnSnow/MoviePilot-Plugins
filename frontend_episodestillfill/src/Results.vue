<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import Icon from './Icon.vue'
import { root, stamp, unwrap, type Api, type Fill, type ResultSummary } from './types'

type Row = { id: number; video: string; folder: string; item: string; file: string; state: string; message: string }
type ResultsPage = { summary: ResultSummary | null; rows: Row[]; page: number; pages: number; matched: number }

const props = defineProps<{ api: Api; summary: ResultSummary | null; active: boolean; busy: boolean; enabled: boolean }>()
const emit = defineEmits<{ scan: []; fill: [payload: Fill] }>()
const labels: Record<string, string> = {
  ready: '可补', saved: '已补', exists: '已存在', missing: '源端暂无', skip: '跳过', failed: '失败',
}

const result = shallowRef<ResultsPage>()
const selected = ref(new Set<number>())
const state = ref('')
const query = ref('')
const term = ref('')
const page = ref(1)
const loading = ref(false)
const fault = ref('')
const list = ref<HTMLElement>()
let ticket = 0
let timer = 0

const ready = computed(() => result.value?.rows.filter(r => r.state === 'ready') || [])
const checked = computed(() => ready.value.filter(r => selected.value.has(r.id)).length)
const syncing = computed(() => loading.value || term.value !== query.value.trim())
const locked = computed(() => !props.enabled || props.busy || syncing.value || !!fault.value ||
  !props.summary?.complete || result.value?.summary?.scan_id !== props.summary.scan_id ||
  result.value.summary.revision !== props.summary.revision)

async function load() {
  // 搜索、翻页和后台任务轮询可并发返回；只接受最后一次请求。
  const current = ++ticket
  loading.value = false
  fault.value = ''
  if (!props.active || !props.summary) return
  loading.value = true
  try {
    const url = root + '/results?page=' + page.value + '&size=30&state=' + state.value + '&q=' + encodeURIComponent(term.value)
    const data = unwrap<ResultsPage>(await props.api.get(url))
    if (current !== ticket) return
    if (!Array.isArray(data?.rows)) throw Error()
    if (data.summary?.scan_id !== props.summary?.scan_id) {
      fault.value = '扫描结果已更换，请刷新面板。'
      return
    }
    for (const row of data.rows) if (row.state !== 'ready') selected.value.delete(row.id)
    result.value = data
  } catch {
    if (current === ticket) fault.value = '读取扫描结果失败，请重试。'
  } finally {
    if (current === ticket) loading.value = false
  }
}

watch(query, value => {
  window.clearTimeout(timer)
  timer = window.setTimeout(() => { term.value = value.trim() }, 250)
})
watch(() => props.summary?.scan_id, () => {
  selected.value.clear()
  result.value = undefined
  state.value = query.value = term.value = ''
  page.value = 1
})
watch([term, state], () => { page.value = 1 })
watch([term, state, page], () => { if (list.value) list.value.scrollTop = 0 })
watch([() => props.active, () => props.summary?.scan_id, () => props.summary?.complete,
  () => props.summary?.revision, term, state, page], load, { immediate: true })
onBeforeUnmount(() => { ++ticket; window.clearTimeout(timer) })

function togglePage() {
  if (locked.value) return
  const remove = checked.value === ready.value.length
  for (const row of ready.value) {
    if (remove) selected.value.delete(row.id)
    else selected.value.add(row.id)
  }
}

function fill(mode: 'all' | 'selected' | Row) {
  if (locked.value || !props.summary?.ready) return
  const { scan_id, ready: count } = props.summary
  let text: string
  let request: Fill
  if (mode === 'all') {
    text = '补刮本次扫描的全部 ' + count + ' 个可补项？包含其他页和筛选外的项目。'
    request = { scan_id, all: true }
  } else if (mode === 'selected') {
    if (!selected.value.size) return
    text = '补刮已勾选的 ' + selected.value.size + ' 项？包含跨页和筛选前的选择。'
    request = { scan_id, ids: [...selected.value] }
  } else {
    if (mode.state !== 'ready') return
    text = '只补刮这一个项目？\n' + mode.video + '\n' + mode.item + ' · ' + mode.file
    request = { scan_id, ids: [mode.id] }
  }
  if (!window.confirm(text + '\n将实际写入缺失文件，已有文件不覆盖。')) return
  emit('fill', request)
  if (typeof mode === 'string') selected.value.clear()
  else selected.value.delete(mode.id)
}
</script>

<template>
  <section class="esf-box results" aria-label="扫描结果">
    <div v-if="!summary" class="esf-empty">
      <p>{{ busy ? '等待扫描结果…' : enabled ? '尚无扫描结果。扫描只检查缺失项，不写入媒体文件。' : '请先启用插件并选择媒体目录。' }}</p>
      <button v-if="enabled && !busy" type="button" class="esf-btn primary" @click="emit('scan')">
        <Icon name="search"/>开始扫描
      </button>
    </div>
    <template v-else>
      <div class="esf-row intro">
        <div>
          <h3><Icon name="log"/>扫描明细 <small>{{ stamp(summary.created, true) }}</small></h3>
          <div class="counts">共 {{ summary.total }} 项 <b>可补 {{ summary.ready }}</b> 已补 {{ summary.saved }}</div>
        </div>
        <div class="actions">
          <button type="button" class="esf-btn" :class="{primary:selected.size}" :disabled="locked || !selected.size"
                  @click="fill('selected')">补刮所选（{{ selected.size }}）</button>
          <button type="button" class="esf-btn" :class="{primary:!selected.size}" :disabled="locked || !summary.ready"
                  title="补刮本次扫描全部可补项，不限当前页或筛选条件" @click="fill('all')">全部补刮（{{ summary.ready }}）</button>
        </div>
      </div>
      <div v-if="summary.error" class="esf-alert" role="alert">{{ summary.error }}</div>
      <div v-if="fault" class="esf-alert" role="alert">
        {{ fault }} <button type="button" class="esf-btn" @click="load">重试</button>
      </div>
      <div v-else-if="!summary.complete || busy" class="esf-now" role="status">
        {{ !summary.complete ? '扫描中，结果陆续更新。扫描结束后可选择补刮。' : '任务进行中，请等待任务结束后再补刮。' }}
      </div>
      <div class="esf-row toolbar">
        <div class="selection">
          <label>
            <input type="checkbox" :disabled="locked || !ready.length" :checked="!!ready.length && checked === ready.length"
                   :indeterminate="checked > 0 && checked < ready.length" @change="togglePage" />
            本页全选
          </label>
          <button v-if="selected.size" type="button" class="clear" @click="selected.clear()">清空选择</button>
        </div>
        <div class="filters">
          <label class="esf-search"><Icon name="search"/><input v-model="query" type="search" aria-label="搜索扫描结果" placeholder="搜索片名或文件" /></label>
          <select v-model="state" aria-label="筛选结果状态">
            <option value="">全部状态</option>
            <option v-for="(title, value) in labels" :key="value" :value="value">{{ title }}</option>
          </select>
        </div>
      </div>
      <div v-if="result?.rows.length" ref="list" class="list" :aria-busy="loading">
        <table>
          <thead><tr>
            <th scope="col">视频 / 目录</th><th scope="col">补刮项目 / 目标文件</th>
            <th scope="col">状态 / 原因</th><th scope="col">操作</th>
          </tr></thead>
          <tbody>
            <tr v-for="row in result.rows" :key="row.id" :class="{picked:selected.has(row.id)}">
              <td>
                <label class="media">
                  <input type="checkbox" v-model="selected" :value="row.id" :disabled="locked || row.state !== 'ready'"
                         :aria-label="'选择 ' + row.video + ' 的' + row.item"/>
                  <span>{{ row.video }}<small v-if="row.folder">{{ row.folder }}</small></span>
                </label>
              </td>
              <td>{{ row.item }}<small v-if="row.file">{{ row.file }}</small></td>
              <td><span class="esf-kind" :class="row.state">{{ labels[row.state] || row.state }}</span>
                <small v-if="row.message">{{ row.message }}</small>
              </td>
              <td><button v-if="row.state === 'ready'" type="button" class="esf-btn" :disabled="locked"
                          :title="'只补刮此项：' + row.item" @click="fill(row)">补刮</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else-if="!fault" class="esf-empty">
        {{ syncing ? '读取中…' : term || state ? '没有匹配的项目' : !summary.complete ? '等待发现缺失项…'
          : summary.error ? '暂无可展示的结果' : '本次扫描未发现缺失项' }}
      </div>
      <footer v-if="result && result.matched > 0" class="esf-row">
        <span>共 {{ result.matched }} 项</span>
        <div>
          <button type="button" class="esf-btn" :disabled="syncing || result.page <= 1" @click="page = result.page - 1">上一页</button>
          {{ result.page }} / {{ result.pages }}
          <button type="button" class="esf-btn" :disabled="syncing || result.page >= result.pages" @click="page = result.page + 1">下一页</button>
        </div>
      </footer>
    </template>
  </section>
</template>

<style scoped>
.results { font-size: 13px; font-variant-numeric: tabular-nums; }
.intro, .toolbar { margin-bottom: 14px; flex-wrap: wrap; }
.actions, .selection, .filters, footer div, .selection label, .media { display: flex; align-items: center; gap: 9px; }
.counts, small, footer { color: var(--muted); font-size: 12px; font-weight: 400; }
.counts { margin-top: 5px; }
.counts b { display: inline-block; margin-inline: 10px; color: var(--brand); }
.selection label, input[type=checkbox]:enabled { cursor: pointer; }
input[type=checkbox] { appearance: auto; accent-color: var(--brand); flex: none; width: 16px; height: 16px; margin: 0; }
.selection .clear { color: var(--brand); background: none; border: 0; padding: 4px; }
.esf-search { width: min(25cqw, 256px); }
select { appearance: auto; padding: 6px 8px; color: inherit; background: var(--surface); border: 1px solid var(--line); border-radius: 7px; font: inherit; }
.list { max-height: clamp(235px, 45dvh, 550px); overflow: auto; border-block: 1px solid var(--line); }
table { table-layout: fixed; border-spacing: 0; width: 100%; text-align: left; }
th { padding: 9px; color: var(--muted); font-size: 12px; font-weight: 500; background: var(--soft); position: sticky; top: 0; }
th:first-child { width: 40%; padding-left: 26px; }
th:nth-child(2) { width: 27%; }
th:last-child { width: 80px; }
td { padding: 11px 9px; overflow-wrap: anywhere; }
td:first-child { padding-left: 0; }
td:last-child { text-align: center; }
tr + tr td { border-top: 1px solid var(--line); }
.media { align-items: flex-start; font-weight: 550; }
.media input { margin-top: 2px; }
td small { display: block; margin-top: 2px; }
.picked { background: var(--tint); }
.esf-kind.ready { background: var(--surface); border: 1px solid var(--line); }
.saved { color: var(--brand); background: var(--tint); }
.skip, .exists { color: var(--muted); background: var(--soft); }
.missing { color: var(--amber); background: var(--warn-bg); }
.failed { color: var(--danger); background: var(--red-bg); }
footer { padding-top: 13px; flex-wrap: wrap; }
.esf-empty p { margin-bottom: 12px; }
@container esf (max-width: 680px) {
  .actions, .filters { width: 100%; flex-wrap: wrap; }
  .actions .esf-btn { flex: 1; padding-inline: 7px; }
  .filters .esf-search { flex: 1; min-width: 120px; }
  .selection { order: 1; }
  table, tbody { display: block; }
  thead { display: none; }
  tr { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 7px 9px; align-items: center; padding: 12px 0; }
  tr + tr { border-top: 1px solid var(--line); }
  tr + tr td { border: none; }
  td { padding: 0; }
  td:first-child { grid-column: 1 / -1; }
  td:nth-child(2), td:nth-child(3) { padding-left: 25px; grid-column: 1; }
  td:last-child { grid-column: 2; grid-row: 2 / 4; }
  footer .esf-btn { padding-inline: 8px; }
}
</style>
