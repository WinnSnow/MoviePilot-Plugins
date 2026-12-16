import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import federation from '@originjs/vite-plugin-federation'

export default defineConfig(({ mode }) => ({
  plugins: [
    vue(),
    federation({
      name: 'WeComIPGuard',
      filename: 'remoteEntry.js',
      exposes: {
        './Config': './src/Config.vue',
        './Page': './src/Page.vue',
      },
      shared: { vue: { requiredVersion: false, generate: false } },
    }),
  ],
  build: {
    outDir: mode === 'v3' ? '../plugins.v3/wecomipguard/dist' : '../plugins.v2/wecomipguard/dist',
    emptyOutDir: true,
    target: 'esnext',
    minify: false,
    cssMinify: 'esbuild',
    cssCodeSplit: true,
    rollupOptions: { input: './src/entry.ts' },
  },
}))
