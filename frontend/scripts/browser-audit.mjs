#!/usr/bin/env node
/**
 * Real-browser audit of every QuantLab route.
 *
 * Loads each page in headless Chromium, records the HTTP status, heading,
 * interactive-element counts, chart mounts, console/page errors, and failed
 * requests, then checks for horizontal overflow at desktop and phone widths.
 * Screenshots are written to docs/screenshots so the README can show the app as
 * it actually renders.
 *
 * Usage (frontend must be running on the base URL):
 *   node frontend/scripts/browser-audit.mjs [--base http://127.0.0.1:3000]
 *
 * Exit code is non-zero when a page errors, returns >= 400, or overflows at
 * mobile width. Console warnings are recorded but not fatal.
 */

import { mkdir, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { chromium } from "playwright";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const SHOT_DIR = path.join(ROOT, "docs", "screenshots");
const argumentsList = process.argv.slice(2);
const baseIndex = argumentsList.indexOf("--base");
const BASE = baseIndex >= 0 ? argumentsList[baseIndex + 1] : "http://127.0.0.1:3000";

const ROUTES = [
  { path: "/", name: "Landing", fullPage: true },
  { path: "/market", name: "Market overview", fullPage: true },
  { path: "/data", name: "Data explorer", fullPage: false },
  { path: "/backtest", name: "Backtesting", fullPage: true },
  { path: "/strategy-lab", name: "Strategy lab", fullPage: false },
  { path: "/volatility", name: "Volatility lab", fullPage: false },
  { path: "/risk", name: "Risk engine", fullPage: false },
  { path: "/monte-carlo", name: "Monte Carlo", fullPage: false },
  { path: "/derivatives", name: "Derivatives", fullPage: false },
  { path: "/portfolio", name: "Portfolio lab", fullPage: false },
  { path: "/factors", name: "Factor research", fullPage: false },
  { path: "/ml", name: "ML lab", fullPage: false },
  { path: "/long-run", name: "Long-run real data", fullPage: true },
  { path: "/macro", name: "Macro intelligence", fullPage: false },
  { path: "/research", name: "Research studio", fullPage: false },
  { path: "/research/experiments", name: "Legacy experiments", fullPage: false },
  { path: "/academy", name: "Academy", fullPage: false },
  { path: "/developers", name: "Developer platform", fullPage: false },
  { path: "/methodology", name: "Methodology", fullPage: false },
  { path: "/systemic-risk", name: "Systemic risk lab", fullPage: false },
  { path: "/strategy-builder", name: "Strategy builder", fullPage: false },
  { path: "/diagnostics", name: "Research diagnostics", fullPage: false },
  { path: "/showcase", name: "Product tour", fullPage: true },
];

const MOBILE_CHECK_ROUTES = [
  "/",
  "/market",
  "/long-run",
  "/backtest",
  "/research",
  "/academy",
  "/systemic-risk",
  "/strategy-builder",
  "/diagnostics",
];

function slug(route) {
  return route === "/" ? "landing" : route.replace(/^\//, "").replace(/\//g, "-");
}

/**
 * Wait for two identical layout samples before reporting overflow.
 *
 * Mobile emulation briefly reports a 3px horizontal overflow while the page
 * settles (scrollbar/layout transition) even though no element is wider than
 * the viewport; measuring twice avoids failing the audit on that transient.
 */
async function stableOverflow(page, attempts = 8) {
  let previous = null;
  const samples = [];
  for (let index = 0; index < attempts; index += 1) {
    await page.waitForTimeout(300);
    const value = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    samples.push(value);
    if (value === previous) break;
    previous = value;
  }
  return { overflow: samples.at(-1) ?? 0, samples };
}

async function inspect(page) {
  return page.evaluate(() => {
    const labelled = (element) => {
      const aria = element.getAttribute("aria-label");
      if (aria && aria.trim()) return true;
      const labelledBy = element.getAttribute("aria-labelledby");
      if (labelledBy && document.getElementById(labelledBy)) return true;
      if (element.id && document.querySelector(`label[for="${CSS.escape(element.id)}"]`)) return true;
      if (element.closest("label")) return true;
      const title = element.getAttribute("title");
      if (title && title.trim()) return true;
      const text = (element.innerText || "").trim();
      return text.length > 0;
    };
    const controls = [...document.querySelectorAll("input, select, textarea")];
    const unlabelledControls = controls
      .filter((element) => !labelled(element))
      .map((element) => element.outerHTML.slice(0, 120));
    const buttons = [...document.querySelectorAll("button")];
    const unlabelledButtons = buttons
      .filter((element) => !labelled(element))
      .map((element) => element.outerHTML.slice(0, 120));
    const imagesWithoutAlt = [...document.querySelectorAll("img")].filter(
      (element) => !element.hasAttribute("alt"),
    ).length;
    const h1s = [...document.querySelectorAll("h1")].map((element) => element.innerText.trim());
    const linkTexts = [...document.querySelectorAll("a")].map((element) => (element.innerText || "").trim());
    const emptyLinks = [...document.querySelectorAll("a")].filter(
      (element) => !(element.innerText || "").trim() && !element.getAttribute("aria-label"),
    ).length;
    return {
      title: document.title,
      h1s,
      h1Count: h1s.length,
      bodyText: (document.body.innerText || "").trim().length,
      buttons: buttons.length,
      links: linkTexts.filter(Boolean).length,
      controls: controls.length,
      charts: document.querySelectorAll(".js-plotly-plot").length,
      tables: document.querySelectorAll("table").length,
      unlabelledControls,
      unlabelledButtons,
      emptyLinks,
      imagesWithoutAlt,
      theme: document.documentElement.dataset.theme ?? null,
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      consoleText: document.body.innerText.includes("Application error") ||
        document.body.innerText.includes("Unhandled Runtime Error"),
    };
  });
}

async function main() {
  await mkdir(SHOT_DIR, { recursive: true });
  const browser = await chromium.launch();
  const results = [];
  const interactions = {};
  const consoleWarnings = [];

  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "dark" });
  const page = await context.newPage();
  let consoleErrors = [];
  let pageErrors = [];
  let failedRequests = [];
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
    if (message.type() === "warning") consoleWarnings.push(message.text());
  });
  page.on("pageerror", (error) => pageErrors.push(String(error.message ?? error)));
  page.on("requestfailed", (request) => {
    failedRequests.push(`${request.url()} :: ${request.failure()?.errorText ?? "failed"}`);
  });

  for (const route of ROUTES) {
    consoleErrors = [];
    pageErrors = [];
    failedRequests = [];
    const url = `${BASE}${route.path}`;
    let status = null;
    let error = null;
    let info = null;
    try {
      const response = await page.goto(url, { waitUntil: "networkidle", timeout: 120_000 });
      status = response?.status() ?? null;
      await page.waitForTimeout(1200);
      info = await inspect(page);
      await page.screenshot({
        path: path.join(SHOT_DIR, `${slug(route.path)}.png`),
        fullPage: route.fullPage,
      });
    } catch (exception) {
      error = String(exception.message ?? exception);
    }
    results.push({
      route: route.path,
      name: route.name,
      url,
      status,
      error,
      screenshot: `docs/screenshots/${slug(route.path)}.png`,
      ...info,
      consoleErrors: [...consoleErrors],
      pageErrors: [...pageErrors],
      failedRequests: [...failedRequests].filter((entry) => !entry.includes("favicon")),
    });
    const label = status ? `${status}` : "ERR";
    console.log(`${label}  ${route.path}  h1=${info?.h1s?.[0] ?? "none"}  buttons=${info?.buttons ?? 0}  charts=${info?.charts ?? 0}  overflow=${info?.overflow ?? "?"}`);
  }

  // Light theme + a second screenshot of the real-data page.
  try {
    await page.goto(`${BASE}/long-run`, { waitUntil: "networkidle", timeout: 120_000 });
    await page.waitForTimeout(800);
    const toggle = page.getByRole("button", { name: /Switch to (light|dark) theme/i }).first();
    const before = await page.evaluate(() => document.documentElement.dataset.theme);
    await toggle.click();
    await page.waitForTimeout(500);
    const after = await page.evaluate(() => document.documentElement.dataset.theme);
    interactions.themeToggle = { before, after, changed: before !== after };
    await page.screenshot({ path: path.join(SHOT_DIR, "long-run-light.png"), fullPage: true });

    await page.keyboard.press("Control+k");
    await page.waitForTimeout(400);
    interactions.commandPaletteOpened = await page.evaluate(() => {
      const dialog = document.querySelector('[role="dialog"]');
      const input = document.querySelector('input[role="combobox"], [role="dialog"] input');
      return Boolean(dialog || input);
    });
    await page.screenshot({ path: path.join(SHOT_DIR, "command-palette.png"), fullPage: false });
    await page.keyboard.press("Escape");
    await page.waitForTimeout(300);
    interactions.commandPaletteClosed = await page.evaluate(() => !document.querySelector('[role="dialog"]'));

    const glossary = page.getByRole("button", { name: /glossary/i }).first();
    if (await glossary.count()) {
      await glossary.click();
      await page.waitForTimeout(400);
      interactions.glossaryOpened = await page.evaluate(() => Boolean(document.querySelector('[role="dialog"]')));
      await page.keyboard.press("Escape");
    } else {
      interactions.glossaryOpened = false;
    }

    // Restore the dark theme for the remaining screenshots.
    await page.evaluate(() => {
      document.documentElement.dataset.theme = "dark";
      window.localStorage.setItem("quantlab.theme", "dark");
    });

    // Export controls: a client-side CSV, a JSON report, and a chart PNG.
    const expectDownload = async (locator, label) => {
      const [download] = await Promise.all([
        page.waitForEvent("download", { timeout: 20_000 }),
        locator.click(),
      ]);
      const filePath = await download.path();
      const info = filePath ? await stat(filePath) : null;
      interactions[label] = {
        filename: download.suggestedFilename(),
        bytes: info?.size ?? 0,
      };
    };

    await page.goto(`${BASE}/data`, { waitUntil: "networkidle", timeout: 120_000 });
    await page.waitForTimeout(1200);
    await expectDownload(page.getByRole("button", { name: /Series CSV/i }).first(), "csvExport");
    await expectDownload(page.getByRole("button", { name: /Quality JSON/i }).first(), "jsonExport");

    await page.goto(`${BASE}/market`, { waitUntil: "networkidle", timeout: 120_000 });
    await page.waitForTimeout(2500);
    await expectDownload(page.getByRole("button", { name: /Download chart as PNG/i }).first(), "chartPngExport");
    await page.evaluate(() => {
      document.documentElement.dataset.theme = "dark";
      window.localStorage.setItem("quantlab.theme", "dark");
    });

    // 5.0 laboratories: exercise a real calculation on each new route.
    await page.goto(`${BASE}/systemic-risk`, { waitUntil: "networkidle", timeout: 120_000 });
    await page.waitForTimeout(1500);
    interactions.systemicRiskNodes = await page.locator("svg circle").count();
    const compareButton = page.getByRole("button", { name: /^Compare$/ }).first();
    if (await compareButton.count()) {
      await compareButton.click();
      await page.waitForTimeout(3000);
      interactions.topologyComparisonRows = await page.evaluate(
        () => (document.body.innerText.match(/Ring of six banks|Fragile funding chain/g) || []).length,
      );
    }
    await page.screenshot({ path: path.join(SHOT_DIR, "systemic-risk-comparison.png"), fullPage: false });

    await page.goto(`${BASE}/diagnostics`, { waitUntil: "networkidle", timeout: 120_000 });
    await page.waitForTimeout(2000);
    const diagnosticsRun = page.getByRole("button", { name: /Run diagnostics/i }).first();
    if (await diagnosticsRun.count()) {
      await diagnosticsRun.click();
      await page.waitForTimeout(3500);
      interactions.diagnosticsRendered = await page.evaluate(() =>
        (document.body.innerText || "").includes("checks passed"),
      );
    }
    await page.screenshot({ path: path.join(SHOT_DIR, "diagnostics-findings.png"), fullPage: false });

    await page.goto(`${BASE}/strategy-builder`, { waitUntil: "networkidle", timeout: 120_000 });
    await page.waitForTimeout(2500);
    interactions.workflowGraphNodes = await page.locator("svg g[role='button']").count();
    interactions.workflowExecutionLog = await page.evaluate(() =>
      (document.body.innerText || "").includes("Execution log"),
    );
    await page.screenshot({ path: path.join(SHOT_DIR, "strategy-builder-graph.png"), fullPage: false });
  } catch (exception) {
    interactions.error = String(exception.message ?? exception);
  }

  // Responsive pass: phone width, horizontal overflow, mobile navigation drawer.
  const mobile = await browser.newContext({
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
    colorScheme: "dark",
  });
  const mobilePage = await mobile.newPage();
  const mobileResults = [];
  for (const route of MOBILE_CHECK_ROUTES) {
    try {
      await mobilePage.goto(`${BASE}${route}`, { waitUntil: "networkidle", timeout: 120_000 });
      await mobilePage.waitForTimeout(900);
      const settled = await stableOverflow(mobilePage);
      const metrics = await mobilePage.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        clientWidth: document.documentElement.clientWidth,
        bodyText: (document.body.innerText || "").trim().length,
      }));
      metrics.overflow = settled.overflow;
      metrics.overflowSamples = settled.samples;
      await mobilePage.screenshot({ path: path.join(SHOT_DIR, `mobile-${slug(route)}.png`), fullPage: false });
      mobileResults.push({ route, ...metrics });
      console.log(`mobile ${route}  width=${metrics.clientWidth}  overflow=${metrics.overflow}`);
    } catch (exception) {
      mobileResults.push({ route, error: String(exception.message ?? exception) });
    }
  }
  try {
    await mobilePage.goto(`${BASE}/market`, { waitUntil: "networkidle", timeout: 120_000 });
    await mobilePage.waitForTimeout(500);
    const menu = mobilePage.getByRole("button", { name: /open navigation/i }).first();
    if (await menu.count()) {
      await menu.click();
      await mobilePage.waitForTimeout(400);
      interactions.mobileNavOpened = await mobilePage.evaluate(() =>
        Boolean(document.querySelector('nav[aria-label="Primary navigation"]')),
      );
      await mobilePage.screenshot({ path: path.join(SHOT_DIR, "mobile-navigation.png"), fullPage: false });
    }
  } catch (exception) {
    interactions.mobileNavError = String(exception.message ?? exception);
  }

  // Tablet width sanity check on two representative pages.
  const tablet = await browser.newContext({ viewport: { width: 768, height: 1024 }, colorScheme: "dark" });
  const tabletPage = await tablet.newPage();
  const tabletResults = [];
  for (const route of ["/market", "/long-run"]) {
    await tabletPage.goto(`${BASE}${route}`, { waitUntil: "networkidle", timeout: 120_000 });
    await tabletPage.waitForTimeout(800);
    const settled = await stableOverflow(tabletPage);
    const metrics = { overflow: settled.overflow };
    await tabletPage.screenshot({ path: path.join(SHOT_DIR, `tablet-${slug(route)}.png`), fullPage: false });
    tabletResults.push({ route, ...metrics });
  }

  await browser.close();

  const failures = results.filter(
    (entry) => entry.error || (entry.status ?? 500) >= 400 || entry.pageErrors.length || entry.consoleText,
  );
  const overflowFailures = mobileResults.filter((entry) => (entry.overflow ?? 0) > 2);
  const report = {
    generatedAt: new Date().toISOString(),
    base: BASE,
    browser: browser.version?.(),
    routes: results,
    interactions,
    mobile: mobileResults,
    tablet: tabletResults,
    consoleWarningCount: consoleWarnings.length,
    failures: failures.map((entry) => entry.route),
    overflowFailures: overflowFailures.map((entry) => entry.route),
  };
  await writeFile(path.join(ROOT, "docs", "browser_audit.json"), `${JSON.stringify(report, null, 2)}\n`);

  const lines = [
    "# Browser audit",
    "",
    `Generated ${report.generatedAt} against \`${BASE}\` with headless Chromium (Playwright ${report.browser}).`,
    "",
    "Every route was loaded, its heading and control counts recorded, and a screenshot captured in",
    "`docs/screenshots/`. The JSON evidence is in `docs/browser_audit.json`.",
    "",
    "## Routes",
    "",
    "| Route | Name | Status | H1 | Buttons | Inputs | Charts | Tables | Overflow | Screenshot |",
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ...results.map((entry) =>
      `| \`${entry.route}\` | ${entry.name} | ${entry.status ?? "error"} | ${entry.h1s?.[0] ?? "—"} | ${
        entry.buttons ?? "—"
      } | ${entry.controls ?? "—"} | ${entry.charts ?? "—"} | ${entry.tables ?? "—"} | ${
        entry.overflow ?? "—"
      }px | \`${entry.screenshot}\` |`,
    ),
    "",
    "## Interactions",
    "",
    "| Check | Result |",
    "| --- | --- |",
    ...Object.entries(interactions).map(([key, value]) => `| ${key} | ${JSON.stringify(value)} |`),
    "",
    "## Responsive",
    "",
    "| Viewport | Route | Client width | Horizontal overflow |",
    "| --- | --- | --- | --- |",
    ...mobileResults.map((entry) => `| 390px | \`${entry.route}\` | ${entry.clientWidth ?? "—"} | ${entry.overflow ?? "—"}px |`),
    ...tabletResults.map((entry) => `| 768px | \`${entry.route}\` | 768 | ${entry.overflow ?? "—"}px |`),
    "",
    "## Findings",
    "",
  ];
  if (!failures.length && !overflowFailures.length) {
    lines.push("- No HTTP errors, page errors, application error overlays, or horizontal overflow were found.");
  } else {
    for (const entry of failures) {
      lines.push(`- **${entry.route}** failed: status ${entry.status ?? "n/a"}, error ${entry.error ?? "none"}.`);
      for (const error of entry.pageErrors) lines.push(`  - Page error: \`${error}\``);
      for (const error of entry.consoleErrors) lines.push(`  - Console error: \`${error.slice(0, 300)}\``);
      for (const request of entry.failedRequests) lines.push(`  - Failed request: \`${request.slice(0, 300)}\``);
    }
    for (const entry of overflowFailures) {
      lines.push(`- **${entry.route}** overflows horizontally at 390px by ${entry.overflow}px.`);
    }
  }
  const unlabelled = results.flatMap((entry) =>
    [...(entry.unlabelledControls ?? []), ...(entry.unlabelledButtons ?? [])].map((html) => ({
      route: entry.route,
      html,
    })),
  );
  lines.push(
    "",
    "## Accessibility observations",
    "",
    unlabelled.length
      ? `${unlabelled.length} control(s) without a programmatic name were found.`
      : "Every button, input, and select on every route exposes a programmatic name.",
    "",
  );
  for (const item of unlabelled.slice(0, 20)) lines.push(`- \`${item.route}\`: \`${item.html}\``);
  if (results.some((entry) => entry.h1Count > 1)) {
    lines.push("", "Routes with more than one `h1`:", "");
    for (const entry of results.filter((item) => item.h1Count > 1)) {
      lines.push(`- \`${entry.route}\`: ${entry.h1Count} headings`);
    }
  }
  await writeFile(path.join(ROOT, "docs", "BROWSER_AUDIT.md"), `${lines.join("\n")}\n`);

  console.log(`\nwrote docs/BROWSER_AUDIT.md and docs/browser_audit.json (${results.length} routes)`);
  console.log(`failures=${failures.length} overflowFailures=${overflowFailures.length} unlabelledControls=${unlabelled.length}`);
  if (failures.length || overflowFailures.length) process.exitCode = 1;
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
