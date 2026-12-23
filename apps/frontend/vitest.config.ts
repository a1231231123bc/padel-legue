import { defineConfig, mergeConfig } from 'vitest/config'
import viteConfig from './vite.config'

// The Bloom build. deploy/bloom/deploy.sh passes the flags of the real deploy.
export default mergeConfig(viteConfig, defineConfig({
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.tsx'],
    pool: 'threads',
    maxWorkers: 1,
    minWorkers: 1,
    env: {
      VITE_THEME: 'bloom',
      VITE_CARD_PAYMENTS: process.env.VITE_CARD_PAYMENTS ?? 'off',
      VITE_TELEGRAM_BOT_USERNAME: 'bloompadel_bot',
    },
  },
}))
