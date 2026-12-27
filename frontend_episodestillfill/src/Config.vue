<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { root, unwrap, type Config, type Api } from './types'
import Settings from './Settings.vue'
import Shell from './Shell.vue'
defineOptions({inheritAttrs:false})
const props = defineProps<{api: Api; initialConfig: Config}>()
const emit = defineEmits(['switch','close','save','layout'])
const initial = ref<Config>()
const fault = ref(false)
async function load() {
  fault.value = false
  const saved = props.initialConfig
  if (Array.isArray(saved?._libraries) && Array.isArray(saved?._servers)) {
    initial.value = saved
    return
  }
  try {
    // MP 2.12 可能仅返回旧配置，而不是与当前默认值合并的结果。
    const defaults = unwrap<Config>(await props.api.get(root + '/defaults'))
    if (!Array.isArray(defaults?._libraries) || !Array.isArray(defaults?._servers)) throw Error()
    const legacy = saved && Object.keys(saved).length && !('scope' in saved)
      ? {scope:'episode', watch:'off', respect:false} : {}
    initial.value = {...defaults, ...legacy, ...saved}
  } catch { fault.value = true }
}
onMounted(() => {
  emit('layout', {maxWidth:'58rem'})
  void load()
})
</script>

<template>
  <Shell :api="api" settings show-switch @switch="emit('switch')" @close="emit('close')">
    <Settings v-if="initial" :initial="initial" @save="emit('save',$event)"/>
    <div v-else-if="fault" class="esf-alert">读取配置选项失败。<button class="esf-btn" type="button" @click="load">重试</button></div>
    <div v-else class="esf-empty">正在读取配置…</div>
  </Shell>
</template>
