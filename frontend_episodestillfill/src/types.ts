export interface Api {
  get(path: string): Promise<unknown>
  post(path: string, body: object): Promise<unknown>
}

export type Config = {
  enabled: boolean; preview: boolean; auto: boolean; strict: boolean; respect: boolean;
  scope: string; watch: string; delay: number; hours: number; libraries: string[];
  paths: string; server: string; mapping: string; _servers: string[]; _libraries: string[]
}

export type Entry = {
  id: number; at: number; kind: string; message: string; level: 'info' | 'success' | 'warn' | 'error'
}

export type Batch = {
  source: string; preview: boolean; started: number; finished: number | null;
  phase: 'discover' | 'scrape' | 'refresh' | 'done' | 'error';
  current: string; action: string; processed: number; total: number;
  counts: Record<string, number>; notified: number; pending: number; error: string
}

export type ResultSummary = {
  scan_id: string; created: number; total: number; ready: number; saved: number;
  revision: number; complete: boolean; error: string
}
export type Fill = {scan_id: string} & ({ids: number[]} | {all: true})

export type Status = {
  version: string; time: number; enabled: boolean; error: string; preview: boolean;
  scope: string; watcher: string; roots: number; auto: boolean; hours: number; delay: number;
  server: string; queued: number; retries: number; next: string; wait: number;
  batch: Batch | null; logs: Entry[]; results: ResultSummary | null
}

export const root = 'plugin/EpisodeStillFill'
export const unwrap = <T>(result: unknown): T => ((result as {data?: T})?.data ?? result) as T

export function stamp(at: number, date = false) {
  const d = new Date(at * 1000)
  const pad = (n: number) => String(n).padStart(2, '0')
  return (date ? pad(d.getMonth()+1) + '-' + pad(d.getDate()) + ' ' : '')
    + [d.getHours(), d.getMinutes(), d.getSeconds()].map(pad).join(':')
}
export function duration(seconds: number) {
  const n = Math.max(0, seconds)
  if (n >= 3600) return Math.floor(n/3600) + ' 小时 ' + Math.floor(n/60)%60 + ' 分'
  return (n >= 60 ? Math.floor(n/60) + ' 分 ' : '') + (n%60) + ' 秒'
}
