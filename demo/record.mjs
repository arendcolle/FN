// Plays the storyboard in notes/demo/plan.md and saves 2× frames plus the pointer, click, camera and speed log.
import {chromium} from "playwright";
import {mkdirSync, readFileSync, rmSync, writeFileSync} from "node:fs";
import {dirname, join} from "node:path";
import {fileURLToPath} from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const BASE = process.env.DEMO_URL ?? "http://127.0.0.1:8766";
const CAST = JSON.parse(readFileSync(join(HERE, "cast.json"), "utf8"));
const QUESTION = CAST.searches[0].question;
const PERSON = process.env.DEMO_PERSON ?? "Lotte Verhaeghe";
const WIDTH = 1440, HEIGHT = 900, SCALE = 2;
const FRAMES = join(HERE, "frames");
const BOSTON = [-71.075, 42.355], FLANDERS = [4.15, 51.0];
// Scrolls and map moves play this many times slower while recording and are sped back up in the edit, for more frames.
const SLOW = 2;

const now = () => Date.now() / 1000;
const pause = (s) => new Promise((done) => setTimeout(done, s * 1000));
const ease = (k) => (k < 0.5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2);
const events = [];
let pointer = {x: WIDTH * 0.62, y: HEIGHT * 0.3};
let side = 1;

rmSync(FRAMES, {recursive: true, force: true});
mkdirSync(FRAMES, {recursive: true});
const browser = await chromium.launch({args: ["--force-device-scale-factor=2"]});
const context = await browser.newContext({viewport: {width: WIDTH, height: HEIGHT}, deviceScaleFactor: SCALE});
// Keeps the page's map in window.demoMap, so the scenes can ease and fly it the way a person scrolls and drags it.
await context.addInitScript(() => {
  let lib;
  Object.defineProperty(window, "maplibregl", {configurable: true, get: () => lib, set(value) {
    const Base = value.Map;
    value.Map = class extends Base { constructor(options) { super(options); window.demoMap = this; } };
    lib = value;
  }});
});
const page = await context.newPage();

function mark(type, fields) {
  events.push({t: now(), type, ...fields});
}

// Moves along a slight arc that speeds up, cruises and slows down; longer distances take longer, up to 0.85s.
async function glide(x, y, seconds) {
  const from = pointer, dx = x - from.x, dy = y - from.y, dist = Math.hypot(dx, dy);
  if (dist < 2) return;
  const duration = seconds ?? Math.min(0.85, 0.3 + dist / 1800);
  side = -side;
  const ctrl = {x: (from.x + x) / 2 - dy * 0.12 * side, y: (from.y + y) / 2 + dx * 0.12 * side};
  const t0 = now();
  events.push({type: "move", t0, t1: t0 + duration, from, to: {x, y}, ctrl});
  for (;;) {
    const k = Math.min(1, (now() - t0) / duration), e = ease(k), u = 1 - e;
    await page.mouse.move(u * u * from.x + 2 * u * e * ctrl.x + e * e * x, u * u * from.y + 2 * u * e * ctrl.y + e * e * y);
    if (k >= 1) break;
    await pause(1 / 60);
  }
  pointer = {x, y};
}

async function centerOf(locator) {
  const box = await locator.boundingBox();
  if (!box) throw new Error(`not visible: ${locator}`);
  return {x: box.x + box.width / 2, y: box.y + box.height / 2};
}

async function glideTo(at, seconds) {
  await glide(at.x, at.y, seconds);
}

async function click(locator, seconds) {
  const at = await centerOf(locator);
  await glideTo(at, seconds);
  await pause(0.12);
  mark("click", at);
  await page.mouse.down();
  await pause(0.06);
  await page.mouse.up();
}

// Scrolls the nearest scrolling box of the element so the element's top sits `offset` px below the box's top.
async function scrollTo(locator, offset = 24, seconds = null) {
  await slowed(() => locator.evaluate(async (el, [offset, seconds, slow]) => {
    let box = el.parentElement;
    while (box && !(box.scrollHeight > box.clientHeight && /auto|scroll/.test(getComputedStyle(box).overflowY))) {
      box = box.parentElement;
    }
    box ??= document.scrollingElement;
    const top = box === document.scrollingElement ? 0 : box.getBoundingClientRect().top;
    const start = box.scrollTop, end = Math.max(0, Math.min(box.scrollHeight - box.clientHeight,
      start + el.getBoundingClientRect().top - top - offset));
    const duration = (seconds ?? Math.min(1.4, 0.55 + Math.abs(end - start) / 1600)) * 1000 * slow;
    const t0 = performance.now();
    const ease = (k) => (k < 0.5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2);
    await new Promise((done) => {
      const step = (t) => {
        const k = Math.min(1, (t - t0) / duration);
        box.scrollTop = start + (end - start) * ease(k);
        if (k < 1) requestAnimationFrame(step); else done();
      };
      requestAnimationFrame(step);
    });
  }, [offset, seconds, SLOW]));
}

// Points the camera at a region of the viewport `w` CSS px wide from (x, y); w = WIDTH shows the whole viewport.
function camera(x, y, w, seconds = 0.8) {
  mark("camera", {x, y, w, dur: seconds});
}

let current = 1;
function speed(factor) {
  current = factor;
  mark("speed", {factor});
}

// Runs a page animation SLOW times slower and marks it to play SLOW times faster, then returns to the earlier speed.
async function slowed(run) {
  const before = current;
  speed(before * SLOW);
  await run();
  speed(before);
}

async function mapIdle() {
  await page.waitForFunction(() => window.demoMap?.loaded() && window.demoMap.areTilesLoaded() && !window.demoMap.isMoving(),
    null, {timeout: 30_000, polling: 100});
}

async function mapPoint(lngLat) {
  return page.evaluate((lngLat) => {
    const map = window.demoMap, box = map.getContainer().getBoundingClientRect(), p = map.project(lngLat);
    return {x: box.x + p.x, y: box.y + p.y};
  }, lngLat);
}

// Runs one of the map's own eased camera moves (easeTo, flyTo, fitBounds) and waits for it to end.
async function mapMove(method, options) {
  options = {...options, duration: options.duration * SLOW};
  await slowed(() => page.evaluate(([method, options]) => new Promise((done) => {
    window.demoMap.once("moveend", done);
    if (method === "fitBounds") window.demoMap.fitBounds(options.bounds, options);
    else window.demoMap[method](options);
  }), [method, options]));
}

async function settled() {
  await page.waitForLoadState("networkidle").catch(() => {});
}

const TOUR = [["easeTo", {around: BOSTON, zoom: 11.4, duration: 2200}],
              ["flyTo", {center: FLANDERS, zoom: 8.3, duration: 3200, curve: 1.6}],
              ["fitBounds", {bounds: [[-124, 26], [9, 54]], padding: 60, duration: 1800}]];

// Warm-up: play the map moves of the take once, so every tile they pass is cached before recording.
await page.goto(BASE + "/people");
await mapIdle();
for (const [method, options] of TOUR) {
  await page.evaluate(([method, options]) => new Promise((done) => {
    window.demoMap.once("moveend", done);
    if (method === "fitBounds") window.demoMap.fitBounds(options.bounds, options);
    else window.demoMap[method](options);
  }), [method, {...options, duration: options.duration * SLOW}]);
  await mapIdle();
}

const cdp = await context.newCDPSession(page);
const frames = [];
cdp.on("Page.screencastFrame", async ({data, metadata, sessionId}) => {
  cdp.send("Page.screencastFrameAck", {sessionId}).catch(() => {});
  const file = `${String(frames.length).padStart(5, "0")}.jpg`;
  frames.push({t: metadata.timestamp, file});
  writeFileSync(join(FRAMES, file), Buffer.from(data, "base64"));
});

// 1. Home
await page.goto(BASE + "/");
await settled();
await mapIdle();
await page.mouse.move(pointer.x, pointer.y);
await cdp.send("Page.startScreencast", {format: "jpeg", quality: 90, maxWidth: WIDTH * SCALE, maxHeight: HEIGHT * SCALE});
const start = now();
speed(1);
camera(0, 0, WIDTH, 0);
await pause(1.1);

// 2. Zoom in on the search box, type the question, search
camera(0, 0, 960, 0.9);
await click(page.locator("textarea[name=question]"));
speed(1.6);
for (const char of QUESTION) {
  await page.keyboard.type(char);
  await pause(0.035 + Math.random() * 0.07);
}
speed(1);
await pause(0.35);
await click(page.getByRole("button", {name: "Search", exact: true}));

// 3. The search runs, sped up
await page.waitForURL(/\/searches\/[^/]+$/);
await pause(0.5);
speed(4);
// The count line with its Export link replaces the status line once the search is done.
await page.waitForSelector("[role=status] a[href$='export.csv']", {timeout: 120_000});
await mapIdle();
speed(1);
camera(0, 0, WIDTH, 0.9);
await pause(0.8);

// 4. In your network first, then the new people
const sections = page.locator(".lionet-results__list h2");
await glide(260, 420);
await pause(0.5);
await scrollTo(sections.nth(1), 16);
await pause(0.6);
const person = page.getByRole("link", {name: PERSON, exact: true}).first();
await scrollTo(person, 160);
await pause(0.3);

// 5. Open the new person, look at a fact and its source, add them
await click(person);
await page.waitForURL(/\/people\//);
await settled();
camera(0, 40, 980, 0.9);
await pause(1.1);
const source = page.locator("main a[href^='/sources/']").first();
if (await source.count()) {
  await glideTo(await centerOf(source));
  await pause(0.9);
}
await click(page.getByRole("button", {name: "Add", exact: true}).first());
await settled();
await pause(1.2);

// 6. To the Network page
camera(0, 0, WIDTH, 0.8);
await click(page.locator("header").getByRole("link", {name: "Network", exact: true}));
await page.waitForURL(/\/people/);
await settled();
await mapIdle();
await pause(0.7);

// 7. Into Boston, onto the new person's dot
await glideTo(await mapPoint(BOSTON));
await pause(0.2);
await mapMove(...TOUR[0]);
await mapIdle();
const added = CAST.people.find((p) => p.name === PERSON);
await glideTo(await mapPoint([added.lon, added.lat]));
await pause(1);

// 8. Fly to Flanders
await mapMove(...TOUR[1]);
await mapIdle();
const leuven = CAST.people.find((p) => p.city === "Leuven");
await glideTo(await mapPoint([leuven.lon, leuven.lat]));
await pause(1);

// 9. The whole network, on the map and in the list
await mapMove(...TOUR[2]);
await mapIdle();
await pause(0.4);
const rows = page.locator(".lionet-results__list h3");
await glide(250, 520);
await scrollTo(rows.nth(9), 16, 1.6);
await pause(0.4);
await scrollTo(rows.nth(19), 16, 1.6);
await pause(0.6);
await scrollTo(rows.first(), 120, 1.1);
await pause(1.6);

mark("end", {});
await cdp.send("Page.stopScreencast");
await pause(0.3);
writeFileSync(join(HERE, "take.json"), JSON.stringify({start, width: WIDTH, height: HEIGHT, scale: SCALE, frames, events}, null, 1));
await browser.close();
console.log(`${frames.length} frames over ${(now() - start).toFixed(1)}s`);
