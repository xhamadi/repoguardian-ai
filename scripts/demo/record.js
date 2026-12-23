// Takes the README screenshots or records the demo, from a REAL running server and a real public repository.
//
//   node scripts/demo/record.js shots <serverUrl> <outDir>                 needs the scanned repository, an explanation and a proposal
//   node scripts/demo/record.js video <serverUrl> <outDir> <demo.mp4>      needs an EMPTY data folder and an Ollama model
//
// Needs Node.js and the "playwright" package, and uses the installed Chrome (its MediaRecorder writes the MP4, no ffmpeg).
// Waiting for the AI model is shown faster than it was; the real waiting time is printed.
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const [MODE, URL_, OUT, VIDEO] = process.argv.slice(2);
const REPO = "https://github.com/bottlepy/bottle";
const FPS = 10;
const WIDTH = 1280, HEIGHT = 720;
fs.mkdirSync(OUT, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function openFinding(page, term, rule) {
  await page.goto(`${URL_}/#/findings`);
  await page.waitForSelector("table tbody tr");
  await page.fill("input[placeholder^='Search message']", term);
  await page.waitForFunction((r) => [...document.querySelectorAll("table tbody tr")].every((x) => x.textContent.includes(r)), rule);
  await sleep(700);
  await page.click(`table tbody tr:has-text('${rule}')`);
  await page.waitForSelector(".detail pre.code .hit");
}

/** Edit the finding's file like a person would: replace one piece of text, then create a proposal. */
async function manualFix(page, from, to) {
  await page.click("button:has-text('Edit manually')");
  const box = page.locator("textarea[aria-label^='Edit ']");
  await box.waitFor();
  const text = await box.inputValue();
  if (text.split(from).length !== 2) throw new Error(`expected exactly one ${from}`);
  // Select the old text and type over it. fill() would replace the whole file, which takes too long for a large one.
  await box.evaluate((el, [start, end]) => {
    el.focus();
    el.setSelectionRange(start, end);
    el.scrollTop = (el.value.slice(0, start).split("\n").length - 8) * parseFloat(getComputedStyle(el).lineHeight);
  }, [text.indexOf(from), text.indexOf(from) + from.length]);
  await sleep(1000);
  await page.keyboard.insertText(to);
  await sleep(1200);
  await page.click("button:has-text('Create proposal')");
  await page.waitForSelector("table.diff");
}

async function shots(browser) {
  for (const theme of ["dark", "light"]) { // the light round ends with a new scan
    const ctx = await browser.newContext({ viewport: { width: 1360, height: 850 }, colorScheme: theme });
    const page = await ctx.newPage();
    const shot = (n) => page.screenshot({ path: path.join(OUT, theme === "dark" ? `${n}-dark.png` : `${n}.png`) });
    await page.goto(`${URL_}/#/overview`);
    await page.waitForSelector("main .view > *");
    await sleep(800);
    await shot("overview");
    await openFinding(page, "eval", "B307");
    await sleep(500);
    await shot("findings");
    if (theme === "dark") { await ctx.close(); continue; }
    await page.locator("text=Potential impact").first().scrollIntoViewIfNeeded();
    await sleep(300);
    await shot("ai-explanation");
    for (const [route, name] of [["fix-studio", "fix-studio"], ["reports", "reports"], ["settings", "settings"], ["analytics", "analytics"], ["scan", "scan"]]) {
      await page.goto(`${URL_}/#/${route}`);
      await page.waitForSelector("main .view > *");
      await sleep(1000);
      if (name === "fix-studio") { await page.click("main .card >> text=bottle.py"); await page.waitForSelector("table.diff"); await sleep(500); }
      if (name === "scan") { await page.click("text=Start scan"); await page.waitForSelector("text=Scan result", { timeout: 60000 }); await sleep(500); }
      await shot(name);
    }
    await ctx.close();
  }
}

async function video(browser) {
  const ctx = await browser.newContext({ viewport: { width: WIDTH, height: HEIGHT }, colorScheme: "light" });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  const frames = [];
  cdp.on("Page.screencastFrame", (e) => {
    const file = `${String(frames.length).padStart(5, "0")}.jpg`;
    fs.writeFileSync(path.join(OUT, file), Buffer.from(e.data, "base64"));
    frames.push({ file, t: Date.now() / 1000 });
    cdp.send("Page.screencastFrameAck", { sessionId: e.sessionId }).catch(() => {});
  });
  const segments = [];
  const now = () => Date.now() / 1000;
  /** Everything since the last mark becomes one part of the video; maxSeconds shortens a long wait. */
  let start;
  const mark = (name, maxSeconds) => { const end = now(); segments.push({ name, start, end, speed: maxSeconds ? Math.max(1, (end - start) / maxSeconds) : 1 }); start = end; };

  await page.goto(`${URL_}/#/repositories`);
  await page.waitForSelector("input[type=url]");
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 85, maxWidth: WIDTH, maxHeight: HEIGHT });
  await sleep(500);
  start = now();
  await sleep(1200);
  await page.click("input[type=url]");
  await page.keyboard.type(REPO, { delay: 45 });
  await sleep(500);
  await page.click("button:has-text('Import from GitHub')");
  await page.waitForSelector("table td strong:text('bottle')", { timeout: 120000 });
  await sleep(2000);
  mark("import", 8);
  await page.goto(`${URL_}/#/scan`);
  await sleep(1200);
  await page.click("text=Start scan");
  await page.waitForSelector("text=Scan result", { timeout: 120000 });
  await sleep(3500);
  mark("scan", 9);
  await page.goto(`${URL_}/#/findings`);
  await sleep(2000);
  await openFinding(page, "eval", "B307");
  await sleep(2500);
  mark("finding");
  const dry = Boolean(process.env.DRY_RUN); // everything except the AI model, to try the script quickly
  if (!dry) await page.click("button:has-text('Explain with AI')");
  await sleep(2000);
  mark("ask");
  if (!dry) await page.waitForSelector("text=Potential impact", { timeout: 600000 });
  const waited = now() - start;
  mark("model", 4);
  if (!dry) await page.locator("text=Potential impact").first().scrollIntoViewIfNeeded();
  await sleep(5000);
  mark("answer");
  await openFinding(page, "getattr", "B009");
  await sleep(1500);
  await manualFix(page, "getattr(server_cls, 'address_family')", "server_cls.address_family");
  await sleep(1500);
  await page.locator("table.diff").scrollIntoViewIfNeeded();
  await sleep(3000);
  await page.click("button:has-text('Approve')");
  await page.waitForSelector("a:has-text('Download patch')");
  await sleep(2500);
  mark("fix");
  await page.goto(`${URL_}/#/reports`);
  await page.waitForSelector("text=Known limitations", { state: "attached" });
  await sleep(1500);
  for (let i = 0; i < 24; i++) { await page.mouse.move(700, 450); await page.mouse.wheel(0, 30); await sleep(60); }
  await sleep(2500);
  mark("report");
  await cdp.send("Page.stopScreencast");
  await ctx.close();

  const schedule = [];
  let current = 0;
  for (const s of segments) {
    for (let k = 0, t; (t = s.start + (k * s.speed) / FPS) < s.end; k++) {
      while (current + 1 < frames.length && frames[current + 1].t <= t) current++;
      schedule.push(current);
    }
  }
  fs.writeFileSync(path.join(OUT, "timeline.json"), JSON.stringify({ fps: FPS, schedule, files: frames.map((f) => f.file) }));
  console.log(`frames ${frames.length}, video ${(schedule.length / FPS).toFixed(0)} s, the model needed ${waited.toFixed(0)} s`);
  for (const s of segments) console.log(`  ${s.name}: ${(s.end - s.start).toFixed(1)} s at ${s.speed.toFixed(1)}x`);

  const used = [...new Set(schedule)];
  const page2 = await browser.newPage();
  await page2.setContent("<!DOCTYPE html><title>encoder</title><body></body>");
  const data = await page2.evaluate(async ({ images, order, fps, width, height }) => {
    const canvas = Object.assign(document.createElement("canvas"), { width, height });
    document.body.append(canvas);
    const g = canvas.getContext("2d");
    const pics = await Promise.all(images.map(async (src) => createImageBitmap(await (await fetch(src)).blob())));
    g.drawImage(pics[order[0]], 0, 0, width, height);
    const rec = new MediaRecorder(canvas.captureStream(fps), { mimeType: "video/mp4;codecs=avc1.42E01F", videoBitsPerSecond: 700000 });
    const chunks = [];
    rec.ondataavailable = (e) => chunks.push(e.data);
    const done = new Promise((r) => { rec.onstop = r; });
    rec.start(1000);
    const t0 = performance.now();
    for (let k = 0; k < order.length; k++) {
      g.drawImage(pics[order[k]], 0, 0, width, height);
      await new Promise((r) => setTimeout(r, Math.max(0, t0 + ((k + 1) * 1000) / fps - performance.now())));
    }
    rec.stop();
    await done;
    const bytes = new Uint8Array(await new Blob(chunks).arrayBuffer());
    let s = "";
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(s);
  }, {
    images: used.map((i) => `data:image/jpeg;base64,${fs.readFileSync(path.join(OUT, frames[i].file)).toString("base64")}`),
    order: schedule.map((i) => used.indexOf(i)), fps: FPS, width: WIDTH, height: HEIGHT,
  });
  fs.mkdirSync(path.dirname(VIDEO), { recursive: true });
  fs.writeFileSync(VIDEO, Buffer.from(data, "base64"));
  const [length, expected] = [require("./fix-mp4.js").fixDuration(VIDEO), schedule.length / FPS];
  if (Math.abs(length - expected) > 2) throw new Error(`the video has ${length} s instead of ${expected} s`);
  console.log(`${VIDEO}: ${(fs.statSync(VIDEO).size / 1e6).toFixed(1)} MB`);
}

(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try { await (MODE === "video" ? video : shots)(browser); } finally { await browser.close(); }
})().catch((e) => { console.error(e); process.exit(1); });
