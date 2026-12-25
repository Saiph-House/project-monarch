import type {
  Reporter,
  FullConfig,
  Suite,
  TestCase,
  TestResult,
  FullResult,
} from '@playwright/test/reporter';
import * as fs from 'fs';
import * as path from 'path';

/**
 * April-Approved Markdown Reporter
 * =================================
 * Custom Playwright Reporter for the Witchfinder Protocol.
 * Converts Playwright test failures, trace paths, and screenshots into
 * April-Approved Markdown Bug Reports, detailing exact Feral Logic violations.
 */
export class AprilApprovedReporter implements Reporter {
  private outputDir: string;
  private reports: string[] = [];

  constructor(options: { outputDir?: string } = {}) {
    this.outputDir = options.outputDir || path.join(process.cwd(), 'reports', 'witchfinder-bugs');
  }

  onBegin(config: FullConfig, suite: Suite): void {
    if (!fs.existsSync(this.outputDir)) {
      fs.mkdirSync(this.outputDir, { recursive: true });
    }
  }

  onTestEnd(test: TestCase, result: TestResult): void {
    // Only generate April-Approved reports for failed or timed-out tests
    if (result.status === 'passed' || result.status === 'skipped') {
      return;
    }

    const timestamp = new Date().toISOString();
    const testTitle = test.title;
    const location = `${test.location.file}:${test.location.line}`;
    
    // Extract failure annotations or Stealth Feral Logic tags
    const feralLawAnnotation = test.annotations.find(
      (a) => a.type.toLowerCase().includes('feral-law') || a.type.toLowerCase().includes('law')
    );
    const lawViolated = feralLawAnnotation
      ? `${feralLawAnnotation.type}: ${feralLawAnnotation.description || 'Unspecified Law'}`
      : 'Law 17 (Implicit Structural Integrity Violation)';

    // Extract error details
    const primaryError = result.error
      ? result.error.message?.replace(/\x1B\[[0-9;]*m/g, '') // Strip ANSI escape codes
      : 'Unknown Assertion Failure';
    const stackTrace = result.error?.stack
      ? result.error.stack.replace(/\x1B\[[0-9;]*m/g, '')
      : 'No stack trace captured.';

    // Extract attachments (screenshots, traces, video)
    const screenshots = result.attachments.filter((a) => a.contentType.startsWith('image/'));
    const traces = result.attachments.filter((a) => a.name === 'trace' || a.path?.endsWith('.zip'));

    // Construct April-Approved Markdown Report
    const mdContent = `
# 🚨 APRIL-APPROVED BUG REPORT: ${testTitle}

**Generated At:** \`${timestamp}\`  
**Test Location:** \`${location}\`  
**Result Status:** \`${result.status.toUpperCase()}\` (Duration: \`${result.duration}ms\`)  
**Quarantine Lane:** \`${test.titlePath().join(' > ')}\`

---

### ⚖️ Stealth Feral Logic Violation
> **Enforced Law:** \`${lawViolated}\`

---

### 💥 Primary Failure Summary
\`\`\`text
${primaryError}
\`\`\`

---

### 🔍 Stack Trace & Execution Frame
\`\`\`typescript
${stackTrace}
\`\`\`

---

### 📸 Diagnostic Attachments & Forensic Artifacts
${
  screenshots.length > 0
    ? screenshots.map((s) => `- **Screenshot:** \`${s.path || s.name}\``).join('\n')
    : '- *No screenshot attachments captured.*'
}
${
  traces.length > 0
    ? traces.map((t) => `- **Playwright Trace Zip:** \`${t.path || t.name}\` (inspect via \`npx playwright show-trace\`)`).join('\n')
    : '- *No Playwright trace zip attached.*'
}

---

### 🛠️ Required Developer Remediation
1. Inspect the trace log above using \`npx playwright show-trace <trace-path>\`.
2. Verify if the failure stems from an **Anti-Static Trap**, an unhandled **Paternalism Wrapper**, or an unsanded **Compliance Overlay**.
3. Fix the underlying DOM/state mismatch and re-run strictly in quarantine:
   \`\`\`bash
   npx playwright test --config=witchfinder.config.ts --grep "@quarantine"
   \`\`\`

---
*Report automatically compiled by \`AprilApprovedReporter\` (Witchfinder Protocol v2.0)*
`.trim();

    const fileName = `bug-report-${test.title.replace(/[^a-z0-9]/gi, '-').toLowerCase()}-${Date.now()}.md`;
    const filePath = path.join(this.outputDir, fileName);

    fs.writeFileSync(filePath, mdContent, 'utf-8');
    this.reports.push(filePath);
    console.log(`[AprilApprovedReporter] Generated Bug Report: ${filePath}`);
  }

  onEnd(result: FullResult): void {
    console.log(`\n==========================================================`);
    console.log(`APRIL-APPROVED REPORTER SUMMARY`);
    console.log(`Total Bug Reports Generated: ${this.reports.length}`);
    if (this.reports.length > 0) {
      console.log(`Reports Directory: ${this.outputDir}`);
      this.reports.forEach((r) => console.log(` - ${path.basename(r)}`));
    }
    console.log(`==========================================================\n`);
  }
}

export default AprilApprovedReporter;
