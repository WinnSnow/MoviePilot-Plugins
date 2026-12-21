<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { codeCommand, statusCommand, v3, version } from './target'
import CloudStatus from './CloudStatus.vue'
import Icon from './Icon.vue'
import IpActivity from './IpActivity.vue'
import Settings from './Settings.vue'
import { addresses, root, stamp, tabs, unwrap, type Api, type Config, type Status, type Tab } from './types'
import './guard.css'

const props = defineProps<{ api: Api; configMode?: boolean; initial?: Config }>()
const emit = defineEmits(['close', 'save', 'switch', 'layout'])
const current = ref<Tab>('运行概览')
const status = ref<Status>()
const fault = ref('')
const stoppedChecks = ref(0)
const rechecking = computed(() => stoppedChecks.value > 0 && stoppedChecks.value <= 3)
const message = ref('')
const recentId = ref(0)
const busy = ref(false)
const ipRequest = ref<'sending' | 'accepted' | ''>('')
const ipError = ref('')
const ipProgress = computed(() => ipRequest.value === 'sending' ? '正在提交 IP 任务…'
  : status.value?.ip_progress || (ipRequest.value ? '已提交，正在获取同步进度…' : ''))
const reveal = ref(false)
const verifying = ref('')
const now = ref(0)
let received = 0
const body = ref<HTMLElement>()
const filter = ref('全部')
let timer = 0
let clock = 0
let fetching = false
let disposed = false
let followIp = false
const history = computed(() => [...(status.value?.history || [])].reverse())
const lastReply = computed(() => history.value.find(row => row.kind === '企微回复' && row.message.startsWith('/wx')))
const logs = computed(() => history.value.filter(
  row => filter.value === '全部' || (filter.value === '异常' ? row.level !== 'info' : row.kind.includes(filter.value)),
))
const managed = computed(() => Object.entries(status.value?.apps || {}))
const login = computed(() => status.value?.login)
const remaining = computed(() => Math.max(0, Math.ceil((login.value?.expires || 0) - now.value)))
const isDisabled = computed(() => !status.value?.enabled || busy.value)
const loading = computed(() => !!status.value?.scheduler?.running || busy.value || !!ipProgress.value)
const summary = computed(() => {
  const s = status.value
  if (!s) return []
  const cloud = s.health?.cloud_status || '待检查'
  const standby = !v3 && s.login?.valid && s.cloud_enabled && s.cloud_configured
  return [
    ['登录状态', s.login?.label || '未登录', s.login?.valid ? 'ok' : 'wait'],
    ['CookieCloud', cloud.split('。')[0], standby ? 'off' : ''],
    ['Cookie 保活', s.health?.keepalive || '待检查', ''],
    ['PushPlus', !s.push_enabled ? '未启用' : s.health?.push || '待测试', ''],
  ].map(([name, value, color]) => ({
    name, value, color: color || (value === '正常' ? 'ok' : /^(待|未)/.test(value) ? 'off' : 'wait'),
  }))
})
const options: [string, string, string][] = [
  ['check', '立即检查', 'refresh'], ['ip', '同步 IP', 'sync'], ['login', '扫码登录', 'qr'],
  ['qr', '推送二维码', 'send'], ['sync', '同步 CC', 'cloud'], ['test', '测试通知', 'send'],
]

function select(tab: Tab) {
  followIp = false
  current.value = tab
  verifying.value = ''
  reveal.value = false
  if (body.value) body.value.scrollTop = 0
}
function showIpLogs() {
  filter.value = 'IP'
  select('运行记录')
}
function refreshAfter(ms: number) {
  clearTimeout(timer)
  if (!disposed) timer = window.setTimeout(refresh, ms)
}
async function refresh() {
  if (fetching || disposed) return
  fetching = true
  const afterSubmit = ipRequest.value === 'accepted'
  try {
    const data: Status = unwrap(await props.api.get(root + '/status'))
    if (disposed) return
    if (!data || typeof data.enabled !== 'boolean') throw Error()
    if (data.login?.state !== status.value?.login?.state && data.login?.active) message.value = ''
    received = performance.now()
    now.value = data.server_time ?? 0
    status.value = data
    if (afterSubmit) ipRequest.value = ''
    // A pre-2.0.3 route can still answer while MP replaces the runtime and its routes.
    stoppedChecks.value = v3 && !data.enabled && data.error === '插件已停止' ? stoppedChecks.value + 1 : 0
    fault.value = stoppedChecks.value
      ? '暂未获取到插件运行状态。若插件已启用，请点击「高级操作 → 重新加载」。'
      : data.error || ''
    if (v3 && !data.enabled) {
      if (recentId.value || message.value === data.error) message.value = ''
      recentId.value = 0
      if (ipError.value === data.error) ipError.value = ''
    }
    if (recentId.value && data.last_action?.id === recentId.value) {
      message.value = data.last_action.message
      recentId.value = 0
    }
  } catch {
    stoppedChecks.value = 0
    fault.value = '暂时未能读取状态，请检查 MoviePilot 连接和管理员权限。'
  } finally {
    fetching = false
    const seconds = rechecking.value || recentId.value || loading.value ? 1 : login.value?.active ? status.value?.poll_seconds || 2 : 15
    refreshAfter(seconds * 1000)
  }
}
async function act(action: string, app_id = '') {
  if (isDisabled.value) return
  const ipTask = ['ip', 'retry', 'preview'].includes(action)
  if (ipTask && ipProgress.value) return
  if (action === 'logout' && !window.confirm('清除插件本地登录并暂停自动恢复？已保存的白名单记录将保留。')) return
  if (['login', 'qr'].includes(action)) select('登录管理')
  if (ipTask) {
    followIp = true
    ipError.value = ''
    ipRequest.value = 'sending'
    message.value = ''
    recentId.value = 0
    if (action === 'retry' && body.value) body.value.scrollTop = 0
  }
  busy.value = true
  try {
    let result
    if (action === 'verify') {
      const payload = { nonce: login.value?.verification?.nonce, code: verifying.value }
      verifying.value = ''
      result = unwrap(await props.api.post(root + '/verify', payload))
    } else {
      result = unwrap(await props.api.post(root + '/action', { action, app_id }))
    }
    if (v3 && !result.success && result.message === '插件已停止') {
      ipRequest.value = ''
      recentId.value = 0
      message.value = '本次操作未执行，请在状态恢复后重试。'
    } else if (ipTask) {
      ipRequest.value = result.success ? 'accepted' : ''
      if (!result.success) ipError.value = result.message || 'IP 任务提交失败，请重试。'
    } else {
      message.value = result.message
      recentId.value = result.id || 0
    }
    refreshAfter(250)
  } catch {
    if (ipTask) {
      ipRequest.value = ''
      ipError.value = 'IP 任务请求失败，请刷新后检查运行记录。'
    } else message.value = '操作请求失败，请刷新后重试。'
  } finally {
    busy.value = false
  }
}
watch(ipProgress, progress => {
  if (!followIp) return
  const viewport = body.value
  const card = viewport?.querySelector('.wg-ip-activity')
  if (viewport && card) {
    const offset = card.getBoundingClientRect().bottom - viewport.getBoundingClientRect().bottom
    if (offset > 0) viewport.scrollTop += offset + 12
  }
  if (!progress) followIp = false
}, { flush: 'post' })
watch(() => login.value?.verification?.nonce, () => { verifying.value = '' })
onMounted(() => {
  emit('layout', { maxWidth: '62rem' })
  refresh()
  clock = window.setInterval(() => {
    if (status.value?.server_time != null) now.value = status.value.server_time + (performance.now() - received) / 1000
  }, 1000)
})
onBeforeUnmount(() => {
  disposed = true
  clearTimeout(timer)
  clearInterval(clock)
  verifying.value = ''
})
</script>

<template>
  <section class="wxg" aria-label="企微可信IP守护">
    <header class="wg-top">
      <div class="wg-mark"><Icon name="shield" :size="26"/></div>
      <div class="wg-title">
        <h2>企微可信IP守护</h2>
        <small>{{ configMode ? '插件配置' : status?.corp_name || status?.corp_id || '企业微信' }} · v{{ version }}</small>
      </div>
      <div class="wg-tools">
        <button type="button" class="wg-plain" aria-label="刷新状态" @click="refresh">
          <Icon name="refresh" :class="{ 'wg-spin': loading }"/>
        </button>
        <button type="button" class="wg-plain" :aria-label="configMode ? '查看详情' : '插件配置'" @click="emit('switch')">
          <Icon :name="configMode ? 'view' : 'gear'" :size="20"/>
        </button>
        <button class="wg-plain" type="button" aria-label="关闭" @click="emit('close')"><Icon name="close" :size="20"/></button>
      </div>
    </header>
    <nav class="wg-tabs" aria-label="管理栏目">
      <button v-for="tab in tabs" :key="tab" type="button" :aria-current="current === tab ? 'page' : undefined"
              @click="select(tab)">{{ tab }}<i v-if="tab === '登录管理' && login?.active"/></button>
    </nav>
    <div ref="body" class="wg-body">
      <p v-if="rechecking" class="wg-note" role="status">正在重新读取插件运行状态…</p>
      <p v-else-if="fault" class="wg-note wg-warn" role="alert">{{ fault }}</p>
      <p v-if="message" class="wg-note" role="status">
        <span>{{ message }}</span>
        <button class="wg-plain" type="button" aria-label="收起提醒" @click="message = ''"><Icon name="close"/></button>
      </p>
      <p v-if="!status && !fault" class="wg-empty">正在读取守护状态…</p>
      <template v-if="status && !configMode">
        <div v-if="!status.enabled && !(v3 && status.error)" class="wg-note wg-warn">
          插件未运行，保存并启用后开始维护。
          <button type="button" @click="emit('switch')">打开配置</button>
        </div>
        <template v-if="current === '运行概览' && login">
          <div class="wg-overview">
            <div class="wg-summary">
              <div class="wg-hero">
                <div class="wg-row">
                  <span class="wg-kicker">当前公网 IPv4</span>
                  <span class="wg-badge" :class="status.enabled ? 'ok' : 'off'">
                    <i/>{{ status.enabled ? '运行中' : '已停用' }}
                  </span>
                </div>
                <div class="wg-ip">
                  {{ reveal ? status.ip || '—' : status.ip_masked }}
                  <button v-if="status.ip" class="wg-plain" type="button" :aria-label="reveal ? '隐藏 IP' : '显示 IP'"
                          @click="reveal = !reveal"><Icon :name="reveal ? 'hidden' : 'view'" :size="18"/></button>
                </div>
                <small>Cookie 来源 · {{ status.cookie_source || '暂无会话' }}</small>
              </div>
              <div class="wg-counts">
                <button type="button" @click="select('应用管理')"><strong>{{ managed.length }}</strong>已管理应用</button>
                <button type="button" @click="select('应用管理')">
                  <strong>{{ managed.length - status.pending.length }}/{{ managed.length }}</strong>同步成功
                </button>
                <button type="button" @click="select('应用管理')">
                  <strong :class="{ 'wg-amber': status.pending.length }">{{ status.pending.length }}</strong>待同步
                </button>
              </div>
            </div>
            <div class="wg-panel wg-health">
              <div v-for="row in summary" :key="row.name" class="wg-row">
                <span>{{ row.name }}</span>
                <span class="wg-health-value" :class="row.color" :title="row.value"><i/>{{ row.value }}</span>
              </div>
            </div>
          </div>
          <div v-if="login.active" class="wg-note">
            登录任务 · {{ login.label }}
            <button type="button" @click="select('登录管理')">继续登录 <Icon name="arrow"/></button>
          </div>
          <div class="wg-row wg-heading"><h3>快捷操作</h3><small v-if="loading">后台任务执行中…</small></div>
          <div class="wg-actions">
            <button v-for="[key, label, icon] of options" :key="key" type="button"
                    :class="{ 'wg-primary': key === 'ip' }"
                    :disabled="isDisabled || (key === 'ip' && !!ipProgress) || (['sync','check'].includes(key) && login.active) || (key === 'sync' && !status.cloud_enabled)"
                    @click="act(key)"><Icon :name="icon"/>{{ key === 'ip' && ipProgress ? '处理中…' : label }}</button>
          </div>
          <p role="alert" v-if="ipError" class="wg-note wg-warn">{{ ipError }}</p>
          <IpActivity :progress="ipProgress" :result="status.ip_result" @logs="showIpLogs"/>
          <div class="wg-clockgrid">
            <span>上次 IP 检查<b>{{ stamp(status.times.ip) }}</b></span>
            <span>上次 Cookie 保活<b>{{ stamp(status.times.keepalive) }}</b></span>
            <span>上次云端核验<b>{{ stamp(status.times.cloud) }}</b></span>
            <span>下次计划执行<b>{{ stamp(status.scheduler.next_at) }}</b></span>
          </div>
          <div class="wg-row wg-heading"><h3>最近动态</h3>
            <button type="button" class="wg-link" @click="select('运行记录')">全部记录 <Icon name="arrow"/></button>
          </div>
          <div v-if="!history.length" class="wg-empty">暂无运行记录</div>
          <div v-for="(row, i) in history.slice(0, 3)" :key="i" class="wg-line">
            <i :class="row.level === 'info' ? 'ok' : 'wait'"/><span>{{ row.kind }}</span><time>{{ stamp(row.at) }}</time>
          </div>
        </template>
        <template v-else-if="current === '登录管理' && login">
          <div class="wg-panel">
            <div class="wg-row">
              <h3>{{ login.label }}</h3>
              <span v-if="login.active" class="wg-badge wait"><Icon name="clock"/>剩余 {{ remaining }} 秒</span>
            </div>
            <small>企业 · {{ status.corp_name || status.corp_id || '待核对' }}　会话来源 · {{ status.cookie_source || '—' }}</small>
            <div v-if="login.image && remaining" class="wg-center">
              <img class="wg-qr" :src="login.image" alt="企业微信登录二维码"/>
              <b>使用企业微信扫码并在手机确认</b><small>第 {{ login.batch }} 批 · {{ stamp(login.created) }} 生成</small>
            </div>
            <form v-else-if="login.verification && remaining" class="wg-center wg-verify" @submit.prevent="act('verify')">
              <h3>短信验证</h3>
              <small>请在此输入手机收到的 6 位验证码，还可尝试 {{ login.verification.remaining }} 次。</small>
              <small v-if="status.wechat_configured">也可在原企微应用发送{{ codeCommand }}。</small>
              <input v-model="verifying" aria-label="短信验证码" inputmode="numeric" autocomplete="one-time-code"
                     pattern="[0-9]{6}" maxlength="6" required placeholder="000000" />
              <button type="submit" class="wg-primary" :disabled="isDisabled || !/^[0-9]{6}$/.test(verifying)">确认验证</button>
            </form>
            <div v-else-if="login.active" class="wg-center">
              <Icon name="clock" :size="32"/>{{ login.state === 'WAIT_CONFIRM' ? '已扫码，请在手机上确认登录。' : '正在确认登录状态…' }}
            </div>
            <p v-if="login.message" class="wg-note wg-warn">{{ login.message }}</p>
            <div class="wg-buttons">
              <button v-if="!login.active" type="button" class="wg-primary" :disabled="isDisabled" @click="act('login')">
                <Icon name="qr"/>{{ login.valid ? '重新登录' : '扫码登录' }}
              </button>
              <button v-if="login.state === 'WAIT_SCAN'" type="button" :disabled="isDisabled" @click="act('qr')">刷新并推送</button>
              <button v-if="login.active" type="button" :disabled="isDisabled" @click="act('cancel')">取消登录</button>
              <button v-else type="button" :disabled="isDisabled" @click="act('check')">检查登录</button>
              <button v-if="login.valid && !login.active" type="button" class="wg-danger" :disabled="isDisabled" @click="act('logout')">退出登录</button>
            </div>
          </div>
          <p class="wg-hint">两个扫码入口共用当前会话。手机确认与短信验证期间暂停换码和 CookieCloud 替换。退出后可手动扫码或同步 CookieCloud 恢复。</p>
        </template>
        <template v-else-if="current === '应用管理'">
          <div class="wg-row wg-heading"><h3>已管理应用 · {{ managed.length }}</h3>
            <button class="wg-link" type="button" @click="emit('switch')">配置应用 <Icon name="arrow"/></button>
          </div>
          <div class="wg-buttons">
            <button type="button" :disabled="isDisabled || !login?.valid" @click="act('discover')">获取应用</button>
              <button type="button" :disabled="isDisabled || !!ipProgress || !login?.valid || !managed.length" @click="act('preview')">更新预览</button>
              <button type="button" class="wg-primary" :disabled="isDisabled || !!ipProgress || !managed.length" @click="act('ip')">{{ ipProgress ? '处理中…' : '同步 IP' }}</button>
          </div>
            <p role="alert" v-if="ipError" class="wg-note wg-warn">{{ ipError }}</p>
            <IpActivity :progress="ipProgress" :result="status.ip_result" @logs="showIpLogs"/>
            <p class="wg-hint">逐个核对企微白名单。已包含当前公网 IP 时跳过，缺少时才更新并回读。展开应用查看最近一次比对结果。</p>
          <p v-if="!managed.length" class="wg-empty">在插件配置的「应用管理」中勾选要维护的应用。</p>
          <details v-for="[id, app] in managed" :key="id" class="wg-panel">
            <summary>
              <span>{{ app.name || id }} <small v-if="app.name">{{ id }}</small></span>
              <span class="wg-badge" :class="app.pending === false ? 'ok' : 'wait'">{{ app.pending === false ? '已同步' : '待同步' }}</span>
            </summary>
            <p v-if="app.error || app.preview_error" class="wg-note wg-warn">{{ app.preview_error || app.error }}</p>
            <dl class="wg-mapping">
              <dt>管理 ID</dt><dd>{{ app.app_id || '—' }}</dd>
              <dt>上次同步</dt><dd>{{ app.decision || '尚未比对' }}</dd>
              <dt>管理的地址</dt><dd>{{ app.owned || '未认领' }}</dd>
              <dt>当前列表</dt><dd>{{ addresses(app.current) }}</dd>
              <dt>更新预览</dt><dd>{{ addresses(app.preview) }}</dd>
              <dt>上次写入前</dt><dd>{{ addresses(app.before) }}</dd>
              <dt>写入后回读</dt><dd>{{ addresses(app.after) }}</dd>
              <dt>最近确认</dt><dd>{{ stamp(app.verified_at, true) }}</dd>
            </dl>
            <button type="button" :disabled="isDisabled || !!ipProgress" @click="act('retry', id)">单独重试</button>
          </details>
        </template>
        <template v-else-if="current === '运行记录'">
          <div class="wg-row wg-heading">
            <h3>运行记录 · {{ logs.length }}</h3>
            <select v-model="filter" aria-label="筛选运行记录"><option v-for="s in ['全部','异常','企微','登录','IP','CookieCloud']" :key="s">{{ s }}</option></select>
          </div>
          <p v-if="!logs.length" class="wg-empty">暂无匹配的记录</p>
          <div v-for="(row, i) in logs" :key="i" class="wg-log">
            <div class="wg-line"><i :class="row.level === 'info' ? 'ok' : 'wait'"/><b>{{ row.kind }}</b><time>{{ stamp(row.at, true) }}</time></div>
            <p>{{ row.message }}</p>
          </div>
        </template>
        <template v-else-if="['CookieCloud','通知设置','高级设置'].includes(current)">
          <div class="wg-panel">
            <div class="wg-row"><h3>{{ current }}</h3><button class="wg-link" @click="emit('switch')">打开配置 <Icon name="arrow"/></button></div>
            <template v-if="current === 'CookieCloud'">
              <CloudStatus :status="status"/>
              <div class="wg-buttons">
                <button :disabled="isDisabled || !status.cloud_enabled || login?.active" @click="act('test_cloud')">测试连接</button>
                <button class="wg-primary" :disabled="isDisabled || !status.cloud_enabled || login?.active" @click="act('sync')">立即同步</button>
              </div>
            </template>
            <template v-else-if="current === '通知设置'">
              <div class="wg-row">
                <b>企微应用</b>
                <button class="wg-link" @click="filter = '企微'; select('运行记录')">查看企微记录 <Icon name="arrow"/></button>
              </div>
              <p>{{ status.wechat_configured ? status.health?.wechat || '等待首次发送' : '请先配置企微消息来源和管理员 UserID' }}</p>
              <p v-if="status.wechat_issue" class="wg-note wg-warn">{{ status.wechat_issue }}</p>
              <div v-if="lastReply" class="wg-log">
                <div class="wg-line"><i :class="lastReply.level === 'info' ? 'ok' : 'wait'"/><b>最近指令回复</b><time>{{ stamp(lastReply.at, true) }}</time></div>
                <p>{{ lastReply.message }}</p>
              </div>
              <p class="wg-hint">在企微应用发送 {{ statusCommand }} 测试收发。这里显示接口回执，手机收件情况请在应用内确认。</p>
              <div class="wg-row">
                <b>PushPlus</b>
                <button :disabled="isDisabled || !status.push_enabled" @click="act('test')">测试 PushPlus</button>
              </div>
              <p>{{ status.push_enabled ? status.health?.push || '待测试' : '未开启' }}</p>
              <p class="wg-hint">企微发送失败时转个人 PushPlus。可信 IP 与后台登录同时失效时，提醒扫码登录。备用推送失败请查看 MP 站内消息。</p>
            </template>
            <p v-else class="wg-hint">点击「打开配置」，进入高级设置检测公网 IP、恢复国内默认查询源或调整任务周期。</p>
          </div>
        </template>
      </template>
      <Settings v-if="configMode && initial" :api="api" :initial="initial" :status="status" :current="current"
                :busy="isDisabled" @select="select" @action="act" @save="emit('save', $event)" @switch="emit('switch')"/>
    </div>
  </section>
</template>
