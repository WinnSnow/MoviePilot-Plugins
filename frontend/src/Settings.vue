<script setup lang="ts">
import { computed, ref } from 'vue'
import { numeric, stamp, unique, type Api, type AppInfo, type Config, type Status, type Tab } from './types'
import Icon from './Icon.vue'
import CloudStatus from './CloudStatus.vue'
import IpSources from './IpSources.vue'
import { codeCommand, statusCommand, v3 } from './target'

type FormConfig = Config & { _ip_defaults?: string[]; _ip_pending?: boolean; _wechat_sources?: string[] | null }
const props = defineProps<{ api: Api; initial: FormConfig; status?: Status; current: Tab; busy: boolean }>()
const emit = defineEmits(['save', 'action', 'select', 'switch'])
const { _ip_defaults: defaults, _ip_pending: pending, _wechat_sources: channels, ...initial } = props.initial
const model = ref<Config>(JSON.parse(JSON.stringify(initial)))
const missingChannel = computed(() => channels && !!model.value.wechat_source && !channels.includes(model.value.wechat_source))
const join = (value: unknown, separator = ', ') => Array.isArray(value) ? value.join(separator) : String(value || '')
const admins = ref(join(model.value.admins))
const ids = ref(join(model.value.agent_ids))
const sources = ref(join(pending ? defaults : model.value.ip_sources, '\n'))
const delays = ref(join(model.value.retry_delays))
const error = ref('')
const selected = computed(() => unique(ids.value))
const cloudReady = computed(() => model.value.cc_enabled && !props.busy && !props.status?.login?.active)
const isSelected = (app: AppInfo) => selected.value.some(v => v === app.app_id || v === app.agent_id)
function toggle(app: AppInfo) {
  const remaining = selected.value.filter(v => v !== app.app_id && v !== app.agent_id)
  if (!isSelected(app)) remaining.push(app.agent_id || app.app_id)
  ids.value = remaining.join(', ')
}
function problem(text: string, tab: Tab) {
  emit('select', tab)
  error.value = text
}
function save() {
  const draft = JSON.parse(JSON.stringify(model.value)) as Config
  draft.agent_ids = selected.value
  draft.admins = unique(admins.value)
  draft.ip_sources = unique(sources.value)
  draft.retry_delays = delays.value.trim().split(/[\s,，;；]+/).map(Number)
  if (draft.corp_id && !/^[\w.-]{1,128}$/.test(draft.corp_id)) return problem('企业 ID 格式异常。', '运行概览')
  if (draft.agent_ids.length > 100 || draft.agent_ids.some(v => !/^[1-9][0-9]{0,19}$/.test(v)))
    return problem('应用 ID 应为正整数，最多选择 100 个。', '应用管理')
  if (draft.admins.some(v => v.startsWith('@') || !/^[A-Za-z0-9._@+-]{1,64}$/.test(v)))
    return problem('请检查个人管理员 UserID。', '通知设置')
  if (draft.cc_enabled && !draft.cc_global && (!/^https?:\/\/.+/.test(draft.cc_host) || !draft.cc_password || !draft.cc_key))
    return problem('请填写 CookieCloud 地址、UUID 和密码，或关闭独立配置。', 'CookieCloud')
  if (!draft.ip_sources.length || draft.ip_sources.length > 8 || draft.ip_sources.some(u => !/^https:\/\/[^\s#]+$/.test(u)))
    return problem('请提供 1 到 8 个 HTTPS 查询地址。', '高级设置')
  if (draft.retry_delays.length > 5 || draft.retry_delays.some(v => !Number.isInteger(v) || v < 1 || v > 3600))
    return problem('重试间隔需填写 1 到 5 个正整数，单位为秒，最大 3600。', '高级设置')
  for (const [key, name, unit, low, high] of numeric) {
    if (!Number.isInteger(draft[key]) || draft[key] < low || draft[key] > high)
      return problem(name + '应为 ' + low + ' 到 ' + high + ' ' + unit + '的整数。', '高级设置')
  }
  if (props.status?.login?.active && !window.confirm('保存配置将重载插件，并结束当前登录任务。仍要保存吗？')) return
  error.value = ''
  emit('save', draft)
}
</script>

<template>
  <form class="wg-settings" novalidate @submit.prevent="save">
    <p v-if="error" class="wg-note wg-warn" role="alert">{{ error }}</p>
    <template v-if="current === '运行概览'">
      <section class="wg-panel">
        <label class="wg-row wg-switch">
          <span><b>启用插件</b><small>保存后立即检查登录和公网 IP。</small></span>
          <input type="checkbox" role="switch" v-model="model.enabled" />
        </label>
        <label class="wg-field">企业 ID（可选）
          <input type="text" v-model.trim="model.corp_id" :placeholder="status?.corp_id || '首次登录后自动绑定企业'"/>
        </label>
        <p class="wg-hint">已绑定 {{ status?.corp_name || status?.corp_id || '—' }}。自动恢复和写入会核对登录企业。</p>
      </section>
      <div class="wg-panel">
        <h3>快速配置</h3>
        <button type="button" class="wg-tile" @click="emit('select', '应用管理')">
          <span>应用管理<small>已选择 {{ selected.length }} 个应用</small></span><Icon name="arrow"/>
        </button>
        <button type="button" class="wg-tile" @click="emit('select', 'CookieCloud')">
          <span>CookieCloud<small>{{ model.cc_enabled ? model.cc_global ? '复用 MoviePilot 全局配置' : '使用独立配置' : '已关闭' }}</small></span><Icon name="arrow"/>
        </button>
        <button type="button" class="wg-tile" @click="emit('select', '通知设置')">
          <span>个人通知与企微指令<small>{{ model.wechat_source || '尚未设置企微来源' }}</small></span><Icon name="arrow"/>
        </button>
      </div>
    </template>
    <template v-if="current === '登录管理'">
      <section class="wg-panel">
        <div class="wg-row"><h3>登录恢复</h3><button type="button" class="wg-link" @click="emit('switch')">进入详情扫码 <Icon name="arrow"/></button></div>
        <label class="wg-row wg-switch">
          <span>失效后自动发起扫码<small>本地和 CookieCloud 恢复失败后推送，达到上限后仅提醒。</small></span>
          <input type="checkbox" role="switch" v-model="model.auto_login"/>
        </label>
        <label class="wg-row wg-switch">
          <span>登录恢复后自动同步<small>重新获取最新公网 IP，补齐待同步应用。</small></span>
          <input type="checkbox" role="switch" v-model="model.auto_sync"/>
        </label>
        <label class="wg-row wg-switch">
          <span>启用浏览器复核<small>按需启动 Chromium 复核登录状态和可信 IP 列表。</small></span>
          <input type="checkbox" role="switch" v-model="model.browser_check"/>
        </label>
        <p v-if="model.browser_check && v3" class="wg-hint">由 MoviePilot V3 管理浏览器，复核完成后自动释放。</p>
        <label v-else-if="model.browser_check" class="wg-field">Chromium 可执行文件路径
          <input v-model.trim="model.browser_path" placeholder="留空使用 Playwright 默认浏览器"/>
        </label>
      </section>
    </template>
    <template v-if="current === '应用管理'">
      <section class="wg-panel">
        <div class="wg-row"><h3>选择应用</h3>
          <button type="button" :disabled="busy || !status?.login?.valid" @click="emit('action','discover')">
            <Icon name="refresh"/>获取应用
          </button>
        </div>
        <p class="wg-hint">勾选应用，或填写 AgentID 或后台管理 ID。首次运行只追加，已有地址不会被认领。</p>
        <div class="wg-checkgrid" v-if="status?.catalog?.length">
          <label v-for="app in status.catalog" :key="app.app_id" class="wg-choice">
            <input type="checkbox" :checked="isSelected(app)" @change="toggle(app)"/>
            <span>{{ app.name }}<small v-if="app.agent_id">AgentID {{ app.agent_id }}</small><small>管理 ID {{ app.app_id }}</small></span>
          </label>
        </div>
        <p v-else class="wg-note">首次使用可先留空，启用并登录后再获取应用列表。</p>
        <label class="wg-field">应用 ID · 已选择 {{ selected.length }} 个
          <textarea v-model="ids" rows="3" placeholder="多个 ID 使用逗号或换行分隔"/>
        </label>
      </section>
    </template>
    <template v-if="current === 'CookieCloud'">
      <section class="wg-panel">
        <label class="wg-row wg-switch"><span>启用 CookieCloud</span><input type="checkbox" role="switch" v-model="model.cc_enabled"/></label>
        <template v-if="model.cc_enabled">
          <label class="wg-row wg-switch"><span>复用 MoviePilot 全局配置<small>支持 MP 本地服务和远程加密服务。</small></span><input type="checkbox" role="switch" v-model="model.cc_global"/></label>
          <template v-if="!model.cc_global">
            <label class="wg-field">服务地址<input v-model.trim="model.cc_host" type="url" placeholder="https://host/cookiecloud"/></label>
            <div class="wg-fields">
              <label class="wg-field">用户 UUID<input v-model.trim="model.cc_key" autocomplete="off"/></label>
              <label class="wg-field">加密密码<input v-model="model.cc_password" type="password" autocomplete="new-password"/></label>
            </div>
          </template>
          <label class="wg-row wg-switch">{{ v3 ? '启动时检查' : '启动时本地无有效会话则尝试恢复' }}<input type="checkbox" role="switch" v-model="model.cc_startup"/></label>
          <label class="wg-row wg-switch">登录失效后立即同步<input type="checkbox" role="switch" v-model="model.cc_on_expiry"/></label>
          <CloudStatus :status="status"/>
          <div class="wg-buttons">
            <button type="button" :disabled="!cloudReady" @click="emit('action','test_cloud')">测试已保存配置</button>
            <button type="button" :disabled="!cloudReady" @click="emit('action','sync')">立即同步</button>
          </div>
        </template>
      </section>
    </template>
    <template v-if="current === '通知设置'">
      <section class="wg-panel">
        <label class="wg-row wg-switch"><span><b>PushPlus 个人通知</b><small>企微回复失败时，备用通知只发给 Token 所属个人。</small></span>
          <input type="checkbox" role="switch" v-model="model.push_enabled"/>
        </label>
        <template v-if="model.push_enabled">
          <label class="wg-row wg-switch">优先复用 PushPlusMsgs 的 Token<input type="checkbox" role="switch" v-model="model.push_reuse"/></label>
          <label class="wg-field">独立个人 Token
            <input v-model.trim="model.push_token" type="password" autocomplete="new-password"
                   :placeholder="model.push_reuse ? '未找到现有配置时使用' : '填写个人 Token'"/>
          </label>
          <button type="button" :disabled="busy" @click="emit('action','test')">测试已保存的 PushPlus</button>
        </template>
        <label class="wg-row wg-switch">同时发送 MP 站内通知<input type="checkbox" role="switch" v-model="model.site_notify"/></label>
      </section>
      <section class="wg-panel">
        <h3>企业微信指令与回复</h3>
        <div class="wg-fields">
          <label class="wg-field">企微消息来源
            <select v-if="channels?.length" v-model="model.wechat_source">
              <option value="">暂不接收指令</option>
              <option v-if="missingChannel" :value="model.wechat_source" disabled>{{ model.wechat_source }}（未匹配）</option>
              <option v-for="name in channels" :key="name" :value="name">{{ name }}</option>
            </select>
            <input v-else v-model.trim="model.wechat_source" placeholder="MP 中的通知渠道名称"/>
          </label>
          <label class="wg-field">管理员 UserID<input v-model="admins" placeholder="以逗号分隔个人 UserID"/></label>
        </div>
        <p v-if="channels?.length === 0" class="wg-note wg-warn">未找到可用的企微自建应用，请检查 MP 渠道是否启用、名称是否重复。</p>
        <p v-else-if="missingChannel" class="wg-note wg-warn">原来源与 MP 渠道名称不匹配，请重新选择并保存。</p>
        <p v-if="status?.wechat_issue" class="wg-hint">{{ status.wechat_issue }}</p>
        <p v-if="v3" class="wg-hint">选择 V3 中的企微自建应用连接，开启交互并允许该管理员使用指令。保存后发送 {{ statusCommand }} 测试，发送 /帮助 查看中英文指令。</p>
        <p v-else class="wg-hint">来源选 MP 日志「收到来自 … 的微信消息」中的渠道名称。保存后在应用发送 /wxstatus，插件会优先回复发起人。</p>
        <p class="wg-hint">单管理员时，自动登录二维码也优先发到企微。多人时，自动扫码通知走个人 PushPlus。</p>
        <p class="wg-hint">扫码后若需要短信验证，在原应用发送{{ codeCommand }}即可提交。企微会话和 MP 收信日志可能保留原文。</p>
        <label class="wg-row wg-switch"><span>额外发送日常企微通知<small>发给已配置的管理员。关闭后仍会回复指令。</small></span><input type="checkbox" role="switch" v-model="model.wechat_notify"/></label>
      </section>
      <section class="wg-panel">
        <h3>通知事件</h3>
        <div class="wg-checkgrid">
          <label v-for="(label, key) in status?.events" :key="key" class="wg-choice">
            <input type="checkbox" v-model="model.events" :value="key"/>{{ label }}
          </label>
        </div>
      </section>
    </template>
    <section class="wg-panel" v-if="current === '运行记录'">
      <label class="wg-field">运行记录保留条数<input v-model.number="model.history_limit" type="number" min="10" max="1000"/></label>
      <div class="wg-row"><h3>最近记录</h3><button class="wg-link" type="button" @click="emit('switch')">进入详情 <Icon name="arrow"/></button></div>
      <p v-if="!status?.history?.length" class="wg-empty">暂无运行记录</p>
      <div v-for="(row, index) of status?.history?.slice(-6).reverse()" :key="index" class="wg-line">
        <span>{{ row.kind }}</span><time>{{ stamp(row.at, true) }}</time>
      </div>
    </section>
    <template v-if="current === '高级设置'">
      <IpSources v-model="sources" :api="api" :defaults="defaults" :pending="pending" :timeout="model.timeout"/>
      <section class="wg-panel">
        <h3>任务周期和重试</h3>
        <div class="wg-fields">
          <label v-for="[key, name, unit, low, high] of numeric" :key="key" class="wg-field">{{ name }}（{{ unit }}）
            <input type="number" v-model.number="model[key]" :min="low" :max="high" step="1" inputmode="numeric"/>
          </label>
          <label class="wg-field">重试间隔（秒）<input v-model="delays" placeholder="30, 60, 120"/></label>
        </div>
      </section>
    </template>
    <footer class="wg-save">
      <span>更改将在保存后生效</span>
      <button type="submit" class="wg-primary"><Icon name="check"/>保存配置</button>
    </footer>
  </form>
</template>
