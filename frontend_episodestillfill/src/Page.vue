<script setup lang="ts">
import type { Api } from './types'
import Shell from './Shell.vue'
defineOptions({inheritAttrs:false})
withDefaults(defineProps<{api: Api; show_switch?: boolean}>(), {show_switch:true})
defineEmits(['switch','close'])
</script>

<template>
  <Shell :api="api" :show-switch="show_switch" @switch="$emit('switch')" @close="$emit('close')"/>
</template>
