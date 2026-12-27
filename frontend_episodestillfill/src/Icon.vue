<script setup lang="ts">
const shapes = {
  mark: 'M3 5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v8M3 5v14a2 2 0 0 0 2 2h6M7 3v18M17 3v7M3 8h4m-4 8h4M17 8h4M11 12l1.5-1.5M13 18l3 3 6-7',
  close: 'M6 6l12 12M6 18 18 6',
  refresh: 'M20 4v6h-6 M4 20v-6h6 M20 10a8.2 8.2 0 0 0-15-3 M4 14a8.2 8.2 0 0 0 15 3',
  settings: 'M4 7h5m5 0h6M4 17h9m5 0h2M9 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0 M13 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0',
  panel: 'M3 4h18v16H3zM3 10h18M10 10v10',
  search: 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
  play: 'M6 4l13 8-13 8z',
  pulse: 'M2 12h5l3-8 4 16 3-8h5',
  log: 'M4 5h1m4 0h11M4 12h1m4 0h11M4 19h1m4 0h11',
  monitor: 'M3 4h18v13H3zM8 21h8m-4-4v4M7 11h2l2-3 2 5 2-2h2',
}
defineProps<{name: keyof typeof shapes}>()
</script>

<template>
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true"
       stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
    <path :d="shapes[name]"/>
  </svg>
</template>
