import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests",
  testMatch: "**/*.spec.ts",
  timeout: 45000,
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:3107",
    launchOptions: { executablePath: process.env.CINEXIS_CHROMIUM },
  },
  webServer: {
    command: "node node_modules/next/dist/bin/next start -H 127.0.0.1 -p 3107",
    url: "http://127.0.0.1:3107",
    timeout: 90000,
    env: {
      CINEXIS_API_URL: "http://127.0.0.1:1",
      NEXT_TELEMETRY_DISABLED: "1",
    },
  },
});
