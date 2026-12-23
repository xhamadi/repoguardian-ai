// Exports docs/documentation/index.html to docs/RepoGuardian_AI_Documentation.pdf with the installed Chrome.
// Usage: node scripts/demo/export-pdf.js     (needs the "playwright" package)
const { chromium } = require("playwright");
const path = require("path");
const { pathToFileURL } = require("url");
const docs = path.resolve(__dirname, "../../docs");
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  const page = await browser.newPage();
  await page.goto(pathToFileURL(path.join(docs, "documentation/index.html")).href);
  const missing = await page.$$eval("img", (n) => n.filter((i) => !i.naturalWidth).map((i) => i.src));
  if (missing.length) throw new Error(`missing images: ${missing}`);
  await page.pdf({
    path: path.join(docs, "RepoGuardian_AI_Documentation.pdf"), preferCSSPageSize: true, printBackground: true, tagged: true, outline: true,
    displayHeaderFooter: true, headerTemplate: "<span></span>",
    footerTemplate: '<div style="font:8px sans-serif;color:#4a5563;width:100%;padding:0 20mm;display:flex;justify-content:space-between"><span>Hammad Hassan, RepoGuardian AI</span><span class="pageNumber"></span></div>',
  });
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
