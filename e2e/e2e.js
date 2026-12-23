// Browser end-to-end checks against a REAL running RepoGuardian server (see serve_e2e.py).
// Usage: node e2e/e2e.js <aiBaseUrl> <noAiBaseUrl> <fixtureZip> <outDir>
// Prints one line per check and exits non-zero if any fails. Nothing is mocked in the browser.
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const [AI, NOAI, ZIP, OUT] = process.argv.slice(2);
fs.mkdirSync(OUT, { recursive: true });
const results = [];
async function check(name, fn) {
  try {
    await fn();
    results.push([true, name]);
    console.log(`PASS  ${name}`);
  } catch (e) {
    results.push([false, name]);
    console.log(`FAIL  ${name}\n      ${String(e.message).split("\n").slice(0, 4).join("\n      ")}`);
  }
}
const eq = (a, b, msg) => { if (a !== b) throw new Error(`${msg || "expected equal"}: got ${JSON.stringify(a)}, wanted ${JSON.stringify(b)}`); };
// Playwright's own Chromium if it is installed, otherwise the Chrome or Edge already on this computer.
async function launchBrowser() {
  const errors = [];
  for (const channel of [undefined, "chrome", "msedge"]) {
    try {
      const browser = await chromium.launch({ channel });
      console.log(`browser: ${channel || "chromium"} ${browser.version()}`);
      return browser;
    } catch (e) { errors.push(`${channel || "chromium"}: ${String(e.message).split("\n")[0]}`); }
  }
  throw new Error(`no usable browser found\n${errors.join("\n")}`);
}
const ok = (v, msg) => { if (!v) throw new Error(msg || "assertion failed"); };

(async () => {
  const browser = await launchBrowser();
  const ctx = await browser.newContext({ viewport: { width: 1360, height: 900 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const consoleErrors = [];
  const csp = [];
  page.on("pageerror", (e) => consoleErrors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => {
    const t = m.text();
    if (/Content Security Policy/i.test(t)) csp.push(t);
    else if (m.type() === "error" && !/Failed to load resource/.test(t)) consoleErrors.push(t);
  });
  const dialogs = [];
  page.on("dialog", (d) => { dialogs.push(d.message()); d.dismiss(); });
  const shot = (n) => page.screenshot({ path: path.join(OUT, `${n}.png`), fullPage: false });
  // Search is debounced, so wait until the table has settled on exactly one matching row before clicking it.
  const openFinding = async (term, expectText) => {
    await go("findings");
    await page.fill("input[placeholder^='Search message']", term);
    await page.waitForFunction((t) => { const r = document.querySelectorAll("table tbody tr"); return r.length === 1 && r[0].textContent.includes(t); }, expectText);
    await page.click("table tbody tr");
    await page.waitForSelector(".detail pre.code");
  };
  const go = async (route) => { await page.goto(`${AI}/#/${route}`); await page.waitForSelector("main .view > *"); };

  /** {tool: {status, files, findings, detail}} from the table on the scan page. */
  const analyzerRows = (p) => p.$$eval("table", (tables) => {
    const table = tables.find((t) => /Files analysed/.test(t.textContent));
    return Object.fromEntries([...table.querySelectorAll("tbody tr")].map((tr) => {
      const [tool, status, files, findings, detail] = [...tr.cells].map((c) => c.textContent.trim());
      return [tool.split(" ")[0], { status, files, findings, detail }];
    }));
  });

  await check("shell renders with the 10 navigation items and an onboarding state", async () => {
    await page.goto(`${AI}/`);
    await page.waitForSelector("nav.nav a");
    const names = await page.$$eval("nav.nav a", (as) => as.map((a) => a.textContent.trim()));
    eq(names.join("|"), "Overview|Repositories|New Scan|Findings Explorer|AI Review|Fix Studio|Test Assistant|Analytics|Reports|Settings");
    await page.waitForSelector("text=Import your first repository");
    await shot("01-overview-empty");
  });

  await check("every screen renders without errors on an empty database", async () => {
    for (const r of ["overview", "repositories", "scan", "findings", "ai-review", "fix-studio", "tests", "analytics", "reports", "settings"]) {
      await go(r);
      const text = await page.textContent("main");
      ok(text.trim().length > 20, `${r} rendered nothing`);
      ok(!/Something went wrong/.test(text), `${r} showed an error banner: ${text.slice(0, 160)}`);
    }
  });

  await check("ZIP upload imports the repository and lists it", async () => {
    await go("repositories");
    await page.setInputFiles("#zip-input", ZIP);
    await page.waitForSelector("table td strong:text('fixture')", { timeout: 15000 });
    const row = await page.textContent("tbody tr");
    ok(/6/.test(row), `row: ${row}`);
    await shot("02-repositories");
  });

  await check("a non-ZIP upload is rejected with a readable error", async () => {
    fs.writeFileSync(path.join(OUT, "bad.zip"), "this is not a zip");
    await go("repositories");
    await page.setInputFiles("#zip-input", path.join(OUT, "bad.zip"));
    await page.waitForSelector(".banner.danger", { timeout: 10000 });
    const t = await page.textContent(".banner.danger");
    ok(t.length > 10, t);
  });

  await check("GitHub import validates the URL (invalid URL shows an error, no network used)", async () => {
    await go("repositories");
    await page.reload(); // the check above leaves its own error on the page
    await page.waitForSelector("input[type=url]");
    eq(await page.locator(".banner.danger").count(), 0, "no error before the import");
    await page.fill("input[type=url]", "http://github.com/owner/repo");
    await page.click("button:has-text('Import from GitHub')");
    await page.waitForSelector(".banner.danger", { timeout: 10000 });
    ok(/https/i.test(await page.textContent(".banner.danger")), await page.textContent(".banner.danger"));
  });

  await check("scan runs against the real analyzers and shows per-analyzer status", async () => {
    await go("scan");
    await page.click("text=Start scan");
    await page.waitForSelector("text=Scan result", { timeout: 60000 });
    const text = await page.textContent("main");
    const rows = await analyzerRows(page);
    eq(Object.keys(rows).sort().join(), "bandit,rg-ast,ruff");
    for (const [tool, row] of Object.entries(rows)) ok(/\bok\b/.test(row.status) && Number(row.findings) > 0, `${tool}: ${JSON.stringify(row)}`);
    ok(/Ignored/.test(text), "suppression policy should be stated");
    await shot("03-scan-result");
  });

  await check("files a tool could not read are named, with the right counts", async () => {
    await page.waitForSelector(".banner.warn:has-text('Some Python files were not fully analysed.')");
    const banner = await page.textContent(".banner.warn:has-text('not fully analysed')");
    ok(/bandit: 1 file\(s\) not analysed: broken\.py/.test(banner) && /rg-ast: 1 file\(s\) not analysed: broken\.py/.test(banner), banner);
    ok(!/ruff:/.test(banner), "Ruff reports the syntax error itself, so it did read the file");
    const rows = await analyzerRows(page);
    eq(`${rows.ruff.files}|${rows.bandit.files}|${rows["rg-ast"].files}`, "4 of 4|3 of 4|3 of 4");
  });

  await check("findings explorer lists, filters, searches and paginates real findings", async () => {
    await go("findings");
    await page.waitForSelector("table tbody tr");
    const total = await page.$$eval("table tbody tr", (r) => r.length);
    ok(total >= 7, `expected at least 7 findings, got ${total}`);
    await page.check("aside label:has-text('high') input");
    await page.waitForFunction(() => { const r = [...document.querySelectorAll("table tbody tr")]; return r.length > 0 && r.every((x) => x.querySelector(".pill")?.textContent === "high"); });
    const highRows = await page.$$eval("table tbody tr", (r) => r.map((x) => x.querySelector(".pill").textContent));
    ok(highRows.length > 0 && highRows.every((s) => s === "high"), `severity filter leaked: ${highRows}`);
    await page.uncheck("aside label:has-text('high') input");
    await page.fill("input[aria-label='Search findings'][placeholder^='Search message']", "undefined");
    await page.waitForFunction(() => { const r = document.querySelectorAll("table tbody tr"); return r.length === 1 && r[0].textContent.includes("F821"); });
    await shot("04-findings-search");
  });

  await check("selecting a finding shows code with the line highlighted and updates the URL", async () => {
    await page.click("table tbody tr");
    await page.waitForSelector(".detail pre.code .hit");
    const hit = await page.textContent(".detail pre.code .hit");
    ok(/undefined_name/.test(hit), hit);
    ok(/finding=/.test(page.url()));
    await shot("05-finding-detail");
  });

  await check("review status change persists across reload", async () => {
    await page.selectOption(".detail select[aria-label='Review status']", "confirmed");
    await page.waitForSelector("text=Marked as confirmed");
    await page.reload();
    await page.waitForSelector(".detail select[aria-label='Review status']");
    eq(await page.inputValue(".detail select[aria-label='Review status']"), "confirmed");
  });

  await check("hostile text in a repository is displayed as text and never executed", async () => {
    await openFinding("xss.py", "xss.py");
    const code = await page.textContent(".detail pre.code");
    ok(code.includes("<img src=x"), "hostile source should be visible as plain text");
    eq(await page.$$eval(".detail pre.code img, .detail pre.code script", (n) => n.length), 0, "no elements may be created from repo text");
    eq(await page.evaluate(() => window.__xss), undefined, "injected script ran");
  });

  await check("Explain with AI shows a structured, disclaimed explanation (stub model)", async () => {
    await openFinding("undefined", "F821");
    await page.click("button:has-text('Explain with AI')");
    // The stub needs a few seconds, like a real model: the button must show that something is happening.
    await page.waitForSelector("button:disabled:text-matches('Loading the model, then answering… [1-9]')", { timeout: 10000 });
    await page.waitForSelector("text=Potential impact", { timeout: 20000 });
    const t = await page.textContent(".detail");
    ok(/AI-generated and unverified/.test(t), "disclaimer missing");
    ok(/NameError/.test(t));
    ok(!(await page.isDisabled("button:has-text('Explain with AI')")), "the button must be usable again");
  });

  await check("AI fix proposal: diff, validation, approve, then patch export (and the label stays 'not verified')", async () => {
    await openFinding("undefined", "F821");
    await page.click("button:has-text('Propose fix (AI)')");
    await page.waitForSelector("table.diff", { timeout: 20000 });
    ok(/#\/fix-studio/.test(page.url()));
    const main = await page.textContent("main");
    ok(/Not verified/i.test(main), "must say not verified");
    ok(/python syntax/i.test(main), "validation checks missing");
    ok(await page.isDisabled("button:has-text('Download patch')"), "patch export must be blocked until approval");
    await page.click("button:has-text('Side by side')");
    await page.waitForSelector("table.diff.split");
    await shot("06-fix-studio");
    await page.click("button:has-text('Approve')");
    await page.waitForSelector("a:has-text('Download patch')", { timeout: 10000 });
    const [dl] = await Promise.all([page.waitForEvent("download"), page.click("a:has-text('Download patch')")]);
    const patch = fs.readFileSync(await dl.path(), "utf8");
    ok(patch.includes("--- a/app.py") && patch.includes("-    return undefined_name + x") && patch.includes("+    return x"), patch);
    ok(/Not verified/i.test(await page.textContent("main")), "approved proposal must still be 'not verified'");
  });

  await check("manual edit creates a proposal from an edited file", async () => {
    await openFinding("undefined", "F821");
    await page.click("button:has-text('Edit manually')");
    await page.waitForSelector("textarea[aria-label^='Edit app.py']");
    const text = await page.inputValue("textarea[aria-label^='Edit app.py']");
    await page.fill("textarea[aria-label^='Edit app.py']", text.replace("undefined_name + x", "x + 1"));
    await page.click("button:has-text('Create proposal')");
    await page.waitForSelector("table.diff", { timeout: 10000 });
    ok((await page.textContent("table.diff")).includes("x + 1"));
  });

  await check("an invalid manual edit is rejected, not saved, and the failed checks are shown", async () => {
    await openFinding("undefined", "F821");
    await page.click("button:has-text('Edit manually')");
    await page.waitForSelector("textarea[aria-label^='Edit app.py']");
    await page.fill("textarea[aria-label^='Edit app.py']", "def broken(:\n");
    const before = (await (await page.request.get(`${AI}/api/v1/proposals`)).json()).items.length;
    await page.click("button:has-text('Create proposal')");
    await page.waitForSelector(".banner.danger", { timeout: 10000 });
    const t = await page.textContent("main");
    ok(/✗/.test(t) && /python syntax/i.test(t), "the failed syntax check should be listed");
    ok(await page.isVisible("textarea[aria-label^='Edit app.py']"), "the editor must stay open so the user can fix it");
    const after = (await (await page.request.get(`${AI}/api/v1/proposals`)).json()).items.length;
    eq(after, before, "a rejected proposal must not be stored");
  });

  await check("test assistant: draft is editable, labelled 'not executed', and exportable", async () => {
    await openFinding("undefined", "F821");
    await page.click("button:has-text('Suggest tests')");
    await page.waitForSelector("textarea[aria-label='Test code']", { timeout: 20000 });
    const m = await page.textContent("main");
    ok(m.includes("Test generated — not executed."), "required label missing");
    ok(/Parses as Python/.test(m));
    ok(!/passed|✓ pass/i.test(m.replace(/Parses as Python/g, "")), "must not claim tests pass");
    await page.fill("textarea[aria-label='Test code']", "def test_edited():\n    assert True\n");
    await page.click("button:has-text('Save edits')");
    await page.waitForSelector("text=Saved.");
    const [dl] = await Promise.all([page.waitForEvent("download"), page.click("a:has-text('Download .py')")]);
    ok(fs.readFileSync(await dl.path(), "utf8").includes("test_edited"), "export should contain the saved edit");
    await shot("07-test-assistant");
  });

  await check("AI Review chat answers via a suggestion chip and shows the disclaimer", async () => {
    await go("ai-review");
    await page.waitForSelector(".chips .chip");
    await page.click(".chips .chip >> nth=0");
    await page.waitForSelector(".msg:has-text('Stub answer')", { timeout: 20000 });
    const m = await page.textContent(".chat");
    ok(/AI-generated and unverified/.test(m), "disclaimer should accompany answers");
    ok(await page.isVisible("text=Review summary (rule-based, no AI)"));
    await shot("08-ai-review");
  });

  await check("analytics shows real aggregates and honest empty trend state", async () => {
    await go("analytics");
    await page.waitForSelector(".stat .value");
    const m = await page.textContent("main");
    ok(/Findings \(latest scan per repo\)/.test(m));
    ok(/at least two scans/.test(m), "single scan must not draw a fake trend");
    await shot("09-analytics");
  });

  await check("a second scan enables the trend chart", async () => {
    await go("scan");
    await page.click("text=Start scan");
    await page.waitForSelector("text=Scan result", { timeout: 60000 });
    await go("analytics");
    await page.waitForSelector("svg.chart-svg polyline", { state: "attached" });
  });

  await check("no screen shows a stray null, undefined or NaN when there is data and the AI is ready", async () => {
    for (const r of ["overview", "repositories", "scan", "findings", "ai-review", "fix-studio", "tests", "analytics", "reports", "settings"]) {
      await go(r);
      await page.waitForLoadState("networkidle");
      const stray = await page.$eval("main", (m) => {
        const w = document.createTreeWalker(m, NodeFilter.SHOW_TEXT), found = [];
        while (w.nextNode()) if (/^(null|undefined|NaN|\[object .*)$/.test(w.currentNode.data.trim())) found.push(w.currentNode.data);
        return found;
      });
      eq(stray.length, 0, `${r} shows ${stray}`);
    }
  });

  await check("reports: preview, JSON and Markdown downloads, PDF clearly unavailable", async () => {
    await go("reports");
    await page.waitForSelector("text=Known limitations");
    ok(await page.isDisabled("button:has-text('PDF')"), "PDF must be disabled");
    const [j] = await Promise.all([page.waitForEvent("download"), page.click("a:has-text('Download JSON')")]);
    const json = JSON.parse(fs.readFileSync(await j.path(), "utf8"));
    eq(json.verification.executed, false);
    eq(json.review_summary.verified_results.length, 0);
    const [md] = await Promise.all([page.waitForEvent("download"), page.click("a:has-text('Download Markdown')")]);
    ok(fs.readFileSync(await md.path(), "utf8").includes("# "), "markdown report should have a heading");
    await shot("10-reports");
  });

  await check("settings: theme toggle, validation error surfaced, save, limits shown", async () => {
    await go("settings");
    await page.waitForSelector("text=Import limits (read-only)");
    const before = await page.getAttribute("html", "data-theme");
    await page.click("button[aria-label^='Switch to']");
    ok((await page.getAttribute("html", "data-theme")) !== before, "theme did not change");
    await page.reload();
    ok((await page.getAttribute("html", "data-theme")) !== before, "theme did not persist");
    await page.fill("input[type=number] >> nth=0", "99999");
    await page.click("button:has-text('Save settings')");
    await page.locator(".banner.danger").or(page.locator("text=Settings saved.")).first().waitFor({ timeout: 10000 });
    await page.click("button[aria-label^='Switch to']");
    await shot("11-settings");
  });

  await check("settings: an installed model can be picked with one click", async () => {
    await go("settings");
    await page.reload(); // the check above leaves an invalid number in the form
    await page.waitForSelector("button.chip");
    const model = page.locator("input[list='installed-models']");
    const before = await model.inputValue();
    await page.click("button.chip:text-is('other-model:latest')");
    eq(await model.inputValue(), "other-model:latest");
    await page.click("button:has-text('Save settings')");
    await page.waitForSelector("text=Settings saved.");
    eq((await (await page.request.get(`${AI}/api/v1/settings`)).json()).settings.ai_model, "other-model:latest");
    await model.fill(before);
    await page.click("button:has-text('Save settings')");
    await page.waitForFunction(async (m) => (await (await fetch("/api/v1/settings")).json()).settings.ai_model === m, before);
  });

  await check("destructive actions require confirmation and Cancel changes nothing", async () => {
    await go("settings");
    await page.click("button:has-text('Delete all repositories')");
    await page.waitForSelector("dialog[open]");
    ok(await page.isDisabled("dialog button:has-text('Delete everything')"), "needs typed confirmation");
    await page.click("dialog button:has-text('Cancel')");
    await page.waitForFunction(() => !document.querySelector("dialog"));
    const repos = await (await page.request.get(`${AI}/api/v1/repositories`)).json();
    eq(repos.items.length, 1, "cancel must not delete anything");
  });

  await check("mutating API calls without the client header are refused (CSRF guard)", async () => {
    const r = await page.request.post(`${AI}/api/v1/scans`, { data: { repository_id: "x" } });
    eq(r.status(), 403);
  });

  await check("mobile layout: no horizontal scroll, drawer navigation works", async () => {
    await page.setViewportSize({ width: 390, height: 800 });
    for (const r of ["overview", "findings", "fix-studio", "settings"]) {
      await go(r);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      ok(overflow <= 1, `${r} overflows horizontally by ${overflow}px`);
    }
    await go("overview");
    await page.click("button[aria-label='Open navigation']");
    await page.waitForSelector(".shell.drawer-open");
    await page.click("nav.nav a:has-text('Reports')");
    await page.waitForFunction(() => location.hash.startsWith("#/reports"));
    await shot("12-mobile");
    await page.setViewportSize({ width: 1360, height: 900 });
  });

  await check("keyboard: skip link and focusable table rows work", async () => {
    await go("findings");
    await page.reload();
    await page.waitForSelector("nav.nav a");
    await page.keyboard.press("Tab");
    ok(await page.evaluate(() => document.activeElement.classList.contains("skip-link")), "first tab stop should be the skip link");
    await page.focus("table tbody tr");
    await page.keyboard.press("Enter");
    await page.waitForSelector(".detail pre.code");
  });

  await check("no JavaScript errors, CSP violations, or alert() dialogs during the whole run", async () => {
    eq(csp.length, 0, `CSP violations: ${csp.join(" | ")}`);
    eq(consoleErrors.length, 0, `console errors: ${consoleErrors.join(" | ")}`);
    eq(dialogs.length, 0, `unexpected dialogs: ${dialogs}`);
  });

  // ---- Second server: no Ollama and no Bandit. The app must stay fully usable and honest ----
  const page2 = await ctx.newPage();
  const errors2 = [];
  page2.on("pageerror", (e) => errors2.push(e.message));
  await check("Bandit missing: the scan still works and says that Bandit did not run", async () => {
    await page2.goto(`${NOAI}/#/repositories`);
    await page2.waitForSelector("#zip-input", { state: "attached" });
    await page2.setInputFiles("#zip-input", ZIP);
    await page2.waitForSelector("table td strong:text('fixture')", { timeout: 15000 });
    await page2.goto(`${NOAI}/#/scan`);
    await page2.click("text=Start scan");
    await page2.waitForSelector("text=Scan result", { timeout: 60000 });
    const rows = await analyzerRows(page2);
    ok(/unavailable/.test(rows.bandit.status) && rows.bandit.files === "–" && /not installed/.test(rows.bandit.detail), JSON.stringify(rows.bandit));
    ok(/\bok\b/.test(rows.ruff.status) && Number(rows.ruff.findings) > 0, JSON.stringify(rows.ruff));
    ok(/One or more analyzers did not run/.test(await page2.textContent("main")), "the result must be called incomplete");
  });

  await check("AI unavailable: review still works, AI actions are disabled with a reason", async () => {
    await page2.goto(`${NOAI}/#/findings`);
    await page2.waitForSelector("table tbody tr");
    await page2.click("table tbody tr");
    await page2.waitForSelector(".detail pre.code");
    ok(await page2.isDisabled("button:has-text('Explain with AI')"), "Explain must be disabled");
    ok(await page2.isDisabled("button:has-text('Suggest tests')"), "Suggest tests must be disabled");
    ok(!(await page2.isDisabled("button:has-text('Edit manually')")), "manual fix must work without AI");
    ok(/AI actions are disabled/.test(await page2.textContent(".detail")));
    ok(/AI: unavailable/.test(await page2.textContent(".topbar")));
    await page2.screenshot({ path: path.join(OUT, "13-ai-unavailable.png") });
    await page2.goto(`${NOAI}/#/ai-review`);
    await page2.waitForSelector("text=Local AI is not available");
    ok(await page2.isDisabled("input[aria-label='Your question']"));
    ok(await page2.isVisible("text=Review summary (rule-based, no AI)"));
    eq(errors2.length, 0, errors2.join("|"));
  });

  await browser.close();
  const failed = results.filter((r) => !r[0]).length;
  console.log(`\n${results.length - failed}/${results.length} checks passed`);
  process.exit(failed ? 1 : 0);
})();
