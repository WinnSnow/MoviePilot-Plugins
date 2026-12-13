<script setup lang="ts">
import Console from './Console.vue'
import type { Api } from './types'
defineOptions({ inheritAttrs: false })
defineProps<{ api: Api }>()
defineEmits(['switch', 'close'])
</script>

<template>
  <Console :api="api" @switch="$emit('switch')" @close="$emit('close')" />
</template>
