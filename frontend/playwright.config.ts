import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 60000,
  expect: { timeout: 20000 },
  use: { baseURL: "http://127.0.0.1:3000", channel: "chrome" },
  webServer: {
    reuseExistingServer: process.env.REUSE_DASHBOARD === "1",
    command: "npm run start",
    url: "http://127.0.0.1:3000",
    env: { NEXT_TELEMETRY_DISABLED: "1" },
  },
});
