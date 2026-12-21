export interface Api {
  get: (path: string) => Promise<any>
  post: (path: string, body: object) => Promise<any>
  put: (path: string, body: object) => Promise<any>
}

export type ActionResult = { id?: number; success: boolean; message: string }
export type AppInfo = { agent_id: string; app_id: string; name: string }
export type RecordInfo = {
  name?: string; pending?: boolean; app_id?: string; error?: string; preview_error?: string;
  owned?: string; current?: string[]; preview?: string[]; before?: string[];
  after?: string[]; verified_at?: number; write_at?: number; synced?: string; target?: string; decision?: string
}
export type HistoryItem = { at: number; message: string; level: string; kind: string }
export type Status = {
  enabled: boolean; server_time?: number; error?: string; corp_id: string; corp_name: string; ip: string; ip_masked: string;
  ip_progress?: string; ip_result?: HistoryItem; wechat_issue?: string;
  cookie_source: string; cloud_enabled: boolean; cloud_configured: boolean; push_enabled: boolean; wechat_configured: boolean;
  login: {
    valid: boolean; active: boolean; state: string; label: string; message?: string;
    image?: string; batch?: number; created?: number; expires?: number;
    verification?: { nonce: string; remaining: number; expires: number }
  }
  health: Record<string, string>; times: Record<string, number>; events: Record<string, string>;
  catalog: AppInfo[]; agent_ids: string[]; apps: Record<string, RecordInfo>;
  pending: string[]; history: HistoryItem[]; scheduler: { running: string; next_at: number };
  poll_seconds: number; last_action: ActionResult
}

export type Config = {
  enabled: boolean; corp_id: string; agent_ids: string[]; ip_sources: string[];
  cc_enabled: boolean; cc_global: boolean; cc_host: string; cc_key: string; cc_password: string;
  cc_startup: boolean; cc_on_expiry: boolean; auto_login: boolean; auto_sync: boolean;
  browser_check: boolean; browser_path: string; push_enabled: boolean; push_reuse: boolean;
  push_token: string; wechat_source: string; admins: string[]; wechat_notify: boolean;
  site_notify: boolean; events: string[]; retry_delays: number[];
  ip_minutes: number; keepalive_minutes: number; cc_minutes: number; integrity_minutes: number;
  remind_minutes: number; poll_seconds: number; scan_seconds: number; qr_retries: number;
  timeout: number; retries: number; history_limit: number
}

export const numeric = [
  ['ip_minutes', '公网 IP 检测', '分钟', 1, 1440],
  ['keepalive_minutes', 'Cookie 保活', '分钟', 1, 1440],
  ['cc_minutes', 'CookieCloud 同步', '分钟', 1, 1440],
  ['integrity_minutes', '白名单完整性检查', '分钟', 1, 1440],
  ['remind_minutes', '持续失效提醒', '分钟', 1, 10080],
  ['poll_seconds', '扫码轮询', '秒', 1, 15],
  ['scan_seconds', '单轮扫码时长', '秒', 30, 300],
  ['qr_retries', '二维码自动重推', '次', 0, 5],
  ['timeout', 'HTTP 超时', '秒', 2, 60],
  ['retries', '网络重试', '次', 0, 5],
  ['history_limit', '运行记录上限', '条', 10, 1000],
] as const

export const tabs = ['运行概览', '登录管理', '应用管理', 'CookieCloud', '通知设置', '运行记录', '高级设置'] as const
export type Tab = (typeof tabs)[number]
export const root = 'plugin/WeComIPGuard'
export const unwrap = (data: any) => data && 'data' in data && !('success' in data) ? data.data : data
export const unique = (text: string) => [...new Set(text.split(/[\s,，;；]+/).filter(Boolean))]
export function stamp(at?: number, full = false) {
  if (!at) return '—'
  const date = new Date(at * 1000)
  const pad = (n: number) => String(n).padStart(2, '0')
  return (full ? pad(date.getMonth() + 1) + '-' + pad(date.getDate()) + ' ' : '') +
    [date.getHours(), date.getMinutes(), date.getSeconds()].map(pad).join(':')
}
export function addresses(values?: string[]) {
  if (values == null) return '尚未读取'
  return values.length ? values.join(' · ') : '空列表'
}
