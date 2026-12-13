<script setup lang="ts">
import Console from './Console.vue'
import type { Api, Config } from './types'
defineOptions({ inheritAttrs: false })
defineProps<{ api: Api; initialConfig: Config }>()
defineEmits(['save', 'close', 'switch', 'layout'])
</script>

<template>
  <Console :api="api" :initial="initialConfig" config-mode
    @save="$emit('save', $event)" @close="$emit('close')" @switch="$emit('switch')"
    @layout="$emit('layout', $event)" />
</template>
