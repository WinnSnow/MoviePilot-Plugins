import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { root, unwrap, type Api, type Status } from './types'

export function useStatus(api: Api, logs: boolean, allow = () => true) {
  const state = shallowRef<Status>()
  const fault = ref('')
  const loading = ref(false)
  const running = computed(() => !!state.value?.batch && !state.value.batch.finished)
  let disposed = false
  let timer = 0
  let repeat = false

  function schedule(ms: number) {
    window.clearTimeout(timer)
    if (!disposed && !document.hidden && allow()) timer = window.setTimeout(refresh, ms)
  }
  async function refresh() {
    if (disposed || document.hidden) return
    if (loading.value) { repeat = true; return }
    loading.value = true
    try {
      const result = unwrap<Status>(await api.get(root + '/status' + (logs ? '' : '?logs=false')))
      if (typeof result?.enabled !== 'boolean' || !Array.isArray(result.logs)) throw Error()
      if (!disposed) {
        state.value = result
        fault.value = ''
      }
    } catch {
      fault.value = '状态更新失败，请检查 MP 连接与管理员权限。'
    } finally {
      loading.value = false
      schedule(repeat ? 150 : fault.value ? 15000 : running.value ? 2000 : logs ? 6000 : 15000)
      repeat = false
    }
  }
  function visibility() {
    if (!document.hidden && allow()) void refresh()
    else window.clearTimeout(timer)
  }
  watch(allow, visibility)
  onMounted(() => {
    document.addEventListener('visibilitychange', visibility)
    void refresh()
  })
  onBeforeUnmount(() => {
    disposed = true
    window.clearTimeout(timer)
    document.removeEventListener('visibilitychange', visibility)
  })
  return { state, fault, loading, running, refresh }
}
