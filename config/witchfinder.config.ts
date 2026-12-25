// @ts-nocheck
/**
 * WITCHFINDER PROTOCOL v2.0 - PLAYWRIGHT / NODE.JS TEST RUNNER CONFIGURATION
 * Enforcing the 17 Laws of Stealth Feral Logic & Zero-Trust Verification Matrix
 * 
 * Primary Authors: James Hood (Pilot A / Sovereign Architect) & Cassie the Duck (Pilot C / MSTAT)
 * Target Environment: Node.js + TypeScript (verbatimModuleSyntax) + Playwright
 */

import type { PlaywrightTestConfig } from '@playwright/test';
import { defineConfig, devices } from '@playwright/test';
import * as path from 'path';

/**
 * THE 17 LAWS OF STEALTH FERAL LOGIC (Embedded Audit Constraints)
 * Law 1: Feral Grit Mandate        - Execute async survival logic; improvise DOM workarounds.
 * Law 2: O-Ring Rule               - Identify root structural causes; never accept surface patches.
 * Law 3: Bad Code Purge            - Reject corrupted variables; reset state clean between runs.
 * Law 4: Zero-Trust Architecture   - Never assume UI matches intent; verify DOM at every step.
 * Law 5: Vulcan Emulation Rule     - Absolute objectivity: expected vs. actual behavior only.
 * Law 6: Negative Space Hack       - Analyze full visual context (spinners, overlays, z-indexes).
 * Law 7: Scaffolding Law           - Extract foundational system logic from chaotic DOM.
 * Law 8: Reverse Aposematism       - Format outputs cleanly for non-technical stakeholders.
 * Law 9: Analog Glitch            - Point directly to physical evidence (PNGs, trace.zip).
 * Law 10: Architect Failsafe       - Never hallucinate passing states or use test.fail()/fixme().
 * Law 11: Playwright Integrity     - Use native context isolation (clearCookies/localStorage).
 * Law 12: ESM & TypeScript Proto   - Strict import type usage and verbatimModuleSyntax.
 * Law 13: Quarantine Protocol      - Target @quarantine tagged tests in isolated silos.
 * Law 14: Structural Integrity     - All test.step() calls must be validly nested.
 * Law 15: Runtime vs Type Dist.    - Lowercase 'page' fixture for runtime; uppercase 'Page' for types.
 * Law 16: Anti-Static Trap         - Inject // @ts-nocheck on quarantine files.
 * Law 17: Evidence Locker Protocol - Route outputs via testInfo.outputPath().
 */

const WITCHFINDER_PORT = process.env.PORT || 5173;
const WITCHFINDER_BASE_URL = process.env.BASE_URL || `http://127.0.0.1:${WITCHFINDER_PORT}`;

export const config: PlaywrightTestConfig = defineConfig({
  // Law 13: Quarantine Protocol - Isolate unverified tests in quarantine directory
  testDir: path.join(__dirname, 'src/tests/quarantine'),
  testMatch: /.*\.spec\.ts/,
  grep: /@quarantine/,

  // Execution Constraints: Single-threaded worker execution to prevent race conditions
  workers: 1,
  fullyParallel: false,
  timeout: 30_000, // 30-second hard timeout per test execution
  expect: {
    timeout: 5_000, // 5-second assertion threshold
  },

  // State Management & Reporting
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  reporter: [
    ['list'],
    ['json', { outputFile: 'docs/bug-reports/witchfinder-results.json' }],
    // Custom April-Approved Artifact Markdown Reporter
    [
      path.join(__dirname, 'src/reporters/april-approved-reporter.ts'),
      { outputDir: 'docs/bug-reports' }
    ]
  ],

  use: {
    // Law 4: Zero-Trust Architecture
    baseURL: WITCHFINDER_BASE_URL,
    actionTimeout: 10_000,
    navigationTimeout: 15_000,

    // Law 11: Playwright Context Isolation
    ignoreHTTPSErrors: true,
    
    // Law 6 & 9: Negative Space Debugging & Evidence Locker Protocol
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
    trace: 'retain-on-failure',

    // Viewport & Accessibility Baseline Geometry (WCAG 2.2 AA / Section 508)
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
    hasTouch: false,
  },

  // Project Matrices
  projects: [
    {
      name: 'Witchfinder-Desktop-Chrome',
      use: { ...devices['Desktop Chrome'] },
    },
    {
      name: 'Witchfinder-Desktop-Firefox',
      use: { ...devices['Desktop Firefox'] },
    },
    {
      name: 'Witchfinder-A11y-Drone',
      use: {
        ...devices['Desktop Chrome'],
        extraHTTPHeaders: {
          'X-Witchfinder-Audit-Mode': 'WCAG-2.2-AA-Section-508',
        },
      },
    },
  ],

  // Local Web Server Auto-Boot (Environment Optimization)
  webServer: {
    command: 'npm run dev',
    url: WITCHFINDER_BASE_URL,
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
});

export default config;
