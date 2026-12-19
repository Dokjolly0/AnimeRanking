import { existsSync } from "node:fs";
import path from "node:path";

import { defineConfig, devices } from "@playwright/test";

const frontendDir = process.cwd();
const repoRoot = path.resolve(frontendDir, "..");

function backendPython(): string {
  if (process.env.BACKEND_PYTHON) return process.env.BACKEND_PYTHON;
  const venvPython =
    process.platform === "win32"
      ? path.join(repoRoot, "backend", ".venv", "Scripts", "python.exe")
      : path.join(repoRoot, "backend", ".venv", "bin", "python");
  return existsSync(venvPython) ? venvPython : process.platform === "win32" ? "python" : "python3";
}

const backendScript = path.join(repoRoot, "scripts", "e2e", "start_backend.py");

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  // Il backend E2E viene seminato una sola volta per webServer: un retry
  // ripartirebbe su dati già modificati dal tentativo precedente.
  retries: 0,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  reporter: [
    ["list"],
    ["html", { open: "never", outputFolder: "playwright-report" }],
  ],
  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  webServer: [
    {
      command: `"${backendPython()}" "${backendScript}"`,
      url: "http://127.0.0.1:8000/api/v1/health/live",
      cwd: frontendDir,
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: "pnpm dev",
      url: "http://localhost:3000/login",
      cwd: frontendDir,
      reuseExistingServer: false,
      timeout: 180_000,
      env: {
        INTERNAL_API_URL: "http://127.0.0.1:8000",
        NEXT_TELEMETRY_DISABLED: "1",
      },
    },
  ],
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
