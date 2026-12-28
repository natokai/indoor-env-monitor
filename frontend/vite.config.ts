import react from '@vitejs/plugin-react';
import { loadEnv } from 'vite';
import { defineConfig } from 'vitest/config';

// 開発中は /api と、見本の /sample/api を FastAPI へ中継する（DSN-0007）。ポートを変えたときは、環境変数 BACKEND_URL で指定する
const DEFAULT_BACKEND_URL = 'http://127.0.0.1:8000';

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: {
    proxy: {
      '/api': loadEnv(mode, '.', 'BACKEND_').BACKEND_URL ?? DEFAULT_BACKEND_URL,
      '/sample/api': loadEnv(mode, '.', 'BACKEND_').BACKEND_URL ?? DEFAULT_BACKEND_URL,
    },
  },
  // 色のテスト（src/theme.test.ts）が index.css の中身を読む（既定では空になる）
  test: { css: true },
}));
