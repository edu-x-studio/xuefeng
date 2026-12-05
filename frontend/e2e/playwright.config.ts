import { defineConfig, devices } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// H5 核心链路 E2E（C3）。
// - 用系统 Chromium（/usr/bin/chromium），不下载 playwright 自带浏览器；
// - 静态托管 frontend/dist/build/h5 产物（跑 E2E 前需先 npm run build:h5）；
// - 演示模式由测试通过 localStorage 预设，完全离线，不依赖后端。
const H5_DIR = path.resolve(__dirname, "..", "dist", "build", "h5");

export default defineConfig({
  testDir: "./tests",
  timeout: 30_000,
  expect: { timeout: 8_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:4179",
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
    launchOptions: {
      // 本地沙箱有系统 chromium 时用 CHROMIUM_PATH 指过去（跳过浏览器下载）；
      // CI 未设置该变量，走 playwright install 自带的 chromium。
      ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}),
      args: ["--no-sandbox", "--disable-dev-shm-usage"],
    },
  },
  webServer: {
    // 零依赖静态服务器（Node 内置），不受 npm registry 波动影响
    command: `node server.mjs`,
    cwd: __dirname,
    url: "http://127.0.0.1:4179",
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
  },
});
