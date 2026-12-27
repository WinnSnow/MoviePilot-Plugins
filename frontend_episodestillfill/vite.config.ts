import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import federation from '@originjs/vite-plugin-federation'

export default defineConfig({
  plugins: [
    vue(),
    federation({
      name: 'EpisodeStillFill',
      filename: 'remoteEntry.js',
      exposes: {
        './Config': './src/Config.vue',
        './Page': './src/Page.vue',
        './Dashboard': './src/Dashboard.vue',
      },
      shared: { vue: { requiredVersion: false, generate: false } },
    }),
  ],
  build: {
    outDir: '../plugins.v2/episodestillfill/dist',
    emptyOutDir: true,
    target: 'esnext',
    minify: false,
    cssMinify: 'esbuild',
    cssCodeSplit: true,
    rollupOptions: { input: './src/entry.ts' },
  },
})
