<script setup lang="ts">
import { reactive, ref } from 'vue'
import type { Config } from './types'

type SavedConfig = Omit<Config, '_libraries' | '_servers'>
const props = defineProps<{ initial: Config }>()
const emit = defineEmits<{ save: [value: SavedConfig] }>()
const { _libraries: available, _servers: servers, ...saved } = props.initial
// 旧版的数字框可能存入字符串；保留暂时离线的媒体库和 Jellyfin 选项。
const model = reactive<SavedConfig>({
  ...saved,
  libraries: [...(saved.libraries || [])],
  paths: saved.paths || '',
  mapping: saved.mapping || '',
  server: saved.server || '',
  delay: Number(saved.delay),
  hours: Number(saved.hours),
})
const libraries = [...new Set([...(available || []), ...model.libraries])]
const error = ref('')

function validate() {
  if (!model.enabled) return ''
  const roots = [...model.libraries, ...model.paths.split(/\r?\n/)].map(s => s.trim()).filter(Boolean)
  if (!roots.length) return '请选择媒体库，或填写整理后的目录或视频路径。'
  if (roots.some(p => !p.startsWith('/') || p.includes('\0') || p.split('/').includes('..') ||
    !p.split('/').some(part => part && part !== '.')))
    return '请使用 MP 容器内的绝对路径，不能使用根目录或上级路径（..）。'
  if (!Number.isInteger(model.delay) || model.delay < 30 || model.delay > 3600)
    return '等待时间应为 30 至 3600 秒的整数。'
  if (!Number.isInteger(model.hours) || model.hours < 1 || model.hours > 720)
    return '全目录补漏间隔应为 1 至 720 小时的整数。'
  const seen = new Set<string>()
  for (const [index, line] of model.mapping.split(/\r?\n/).entries()) {
    if (!line.trim()) continue
    const [source, target, extra] = line.split('=>').map(part => part.trim())
    if (extra != null || line.includes('\0') || !source.startsWith('/') || source.split('/').includes('..') ||
      !target || !/^(?:\/|[A-Za-z]:[\\/]|\\\\[^\\]+\\[^\\]+)/.test(target) || target.split(/[\\/]/).includes('..'))
      return `路径映射第 ${index + 1} 行需填写两个绝对路径，以 => 分隔。`
    const key = source.split('/').filter(p => p && p !== '.').join('/')
    if (seen.has(key)) return `路径映射第 ${index + 1} 行的 MP 目录重复。`
    seen.add(key)
  }
  return ''
}

function save() {
  error.value = validate()
  if (!error.value) emit('save', { ...model, libraries: [...model.libraries] })
}
</script>

<template>
  <form class="esf-settings" novalidate @submit.prevent="save" @input="error = ''">
    <section class="pair">
      <label class="toggle">
        <input v-model="model.enabled" type="checkbox" role="switch" />
        <span>启用插件<small>等待 MoviePilot 先刮削，只补缺失文件。</small></span>
      </label>
      <label class="toggle">
        <input v-model="model.preview" :true-value="false" :false-value="true" type="checkbox" role="switch" />
        <span>自动补刮<small :class="{ warn: !model.preview }">{{ model.preview
          ? '后台只检查并记日志。仍可在扫描结果中手动补刮。' : '入库复查和定时检查会自动写入缺失文件。手动扫描始终只读。' }}</small></span>
      </label>
    </section>

    <section>
      <h3>媒体库 <small>选择 MP 本地媒体库或手填，两个来源合并检查。</small></h3>
      <div v-if="libraries.length" class="libraries">
        <label v-for="path in libraries" :key="path">
          <input v-model="model.libraries" type="checkbox" :value="path" />
          <span>{{ path }} <small v-if="!available?.includes(path)" class="warn">未在 MP 中列出</small></span>
        </label>
      </div>
      <label class="field">整理后的目录或视频（MP 容器内绝对路径，每行一个）
        <textarea v-model="model.paths" rows="2" spellcheck="false" placeholder="/library/电视剧&#10;/library/电影" />
      </label>
    </section>

    <section>
      <h3>补刮与监控</h3>
      <div class="pair">
        <label class="field">补刮范围
          <select v-model="model.scope">
            <option value="all">电影和电视剧 · 图片与 NFO</option>
            <option value="images">电影和电视剧 · 仅图片</option>
            <option value="episode">仅单集补图（旧版）</option>
          </select>
        </label>
        <label class="field">目录监控
          <select v-model="model.watch">
            <option value="auto">自动（本地监听、网络挂载轮询）</option>
            <option value="poll">兼容轮询（30 秒）</option>
            <option value="off">关闭目录监控</option>
          </select>
        </label>
        <label class="field">变更稳定后等待（秒）
          <input v-model.number="model.delay" type="number" min="30" max="3600" />
        </label>
        <label class="field">全目录补漏间隔（小时）
          <input v-model.number="model.hours" type="number" min="1" max="720" />
        </label>
        <label class="toggle">
          <input v-model="model.auto" type="checkbox" role="switch" />
          <span>接收 MP 入库与刮削事件<small>与目录监控独立，重复事件自动合并。</small></span>
        </label>
        <label class="toggle">
          <input v-model="model.respect" type="checkbox" role="switch" />
          <span>遵循 MP 目录和分项刮削开关<small>跳过 MP 明确禁用的目录和项目。</small></span>
        </label>
      </div>
      <label class="toggle">
        <input v-model="model.strict" type="checkbox" role="switch" />
        <span>电视剧必须核对单集 ID<small>使用过剧集组时建议开启。缺少单集 NFO 或其中的 TMDB ID 时会跳过该集。</small></span>
      </label>
    </section>

    <section>
      <h3>Jellyfin <small>只通知发生变化的路径，不触发整库扫描。</small></h3>
      <label class="field">补刮成功后通知
        <select v-model="model.server">
          <option value="">不通知</option>
          <option v-for="server in servers" :key="server" :value="server">{{ server }}</option>
          <option v-if="saved.server && !servers?.includes(saved.server)" :value="saved.server">
            {{ saved.server }}（未在 MP 中启用）
          </option>
        </select>
      </label>
      <label class="field">路径映射：MP 目录 =&gt; Jellyfin 目录（每行一条，路径相同留空）
        <textarea v-model="model.mapping" rows="2" spellcheck="false" placeholder="/library => /media" />
      </label>
    </section>
    <footer>
      <span v-if="error" role="alert">{{ error }}</span>
      <small v-else>保存会重载插件，清空扫描结果及待复查队列。</small>
      <button class="esf-btn primary" type="submit">保存配置</button>
    </footer>
  </form>
</template>

<style scoped>
.esf-settings { display: grid; gap: 14px; color: var(--ink); font-size: 14px; line-height: 1.5; }
section {
  display: grid; gap: 14px; min-width: 0; padding: 16px; background: var(--surface);
  border: 1px solid var(--line); border-radius: 12px;
}
h3 { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 10px; font-size: 15px; margin: 0; }
small { color: var(--muted); font-size: 12px; font-weight: 400; }
.warn { color: var(--amber); }
.pair { display: grid; gap: 14px 22px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 265px), 1fr)); }
.field { display: grid; gap: 5px; min-width: 0; font-size: 13px; }
.field :is(input, select, textarea) {
  display: block; box-sizing: border-box; width: 100%; min-width: 0; padding: 8px 10px;
  border-radius: 7px; border: 1px solid var(--line); color: var(--ink); background: var(--soft);
  font: inherit; font-size: 14px; line-height: 1.5;
}
select { appearance: auto; cursor: pointer; }
textarea { resize: vertical; }
textarea::placeholder { color: var(--muted); }
:is(input, select, textarea):focus-visible { outline: 2px solid var(--brand); outline-offset: 1px; }
.libraries { max-height: 144px; overflow: auto; display: grid; gap: 3px; padding: 2px; }
.libraries label, .toggle { display: flex; align-items: flex-start; gap: 10px; cursor: pointer; min-width: 0; }
.libraries label { padding-block: 3px; overflow-wrap: anywhere; }
input[type="checkbox"] { appearance: auto; flex: none; width: 16px; height: 16px; margin: 2px 0 0; accent-color: var(--brand); cursor: pointer; }
.toggle small { display: block; margin-top: 2px; }
.toggle input {
  appearance: none; width: 33px; height: 19px; padding: 3px; border-radius: 20px; background: var(--muted);
}
.toggle input::before { content: ''; display: block; width: 13px; height: 13px; border-radius: 50%; background: white; }
.toggle input:checked { background: var(--brand); }
.toggle input:checked::before { transform: translateX(14px); }
footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
footer button { flex: none; }
[role="alert"] { color: var(--danger); font-size: 13px; }
</style>
