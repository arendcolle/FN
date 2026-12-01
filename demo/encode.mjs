// Turns the frames and log of record.mjs into out/lionet-demo.mp4: drawn pointer, eased camera, smooth speed changes.
import sharp from "sharp";
import {spawn} from "node:child_process";
import {mkdirSync, readFileSync} from "node:fs";
import {dirname, join} from "node:path";
import {fileURLToPath} from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const FPS = 30, OUT_W = 1920, RAMP = 0.25, RIPPLE = 0.45;
const take = JSON.parse(readFileSync(join(HERE, "take.json"), "utf8"));
const {frames, events, scale: S, width: W, height: H} = take;
const OUT_H = Math.round(OUT_W * H / W / 2) * 2;
const of = (type) => events.filter((e) => e.type === type);
const moves = of("move"), clicks = of("click"), speeds = of("speed"), cameras = of("camera");
const end = of("end")[0].t;

const ease = (k) => (k < 0.5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2);
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const mix = (a, b, k) => a + (b - a) * k;

// The playback speed at source time s, eased over RAMP seconds from the previous speed to the new one.
function factorAt(s) {
  const i = speeds.findLastIndex((e) => e.t <= s);
  if (i < 0) return 1;
  const before = i > 0 ? speeds[i - 1].factor : speeds[i].factor;
  return mix(before, speeds[i].factor, ease(clamp((s - speeds[i].t) / RAMP, 0, 1)));
}

function pointerAt(s) {
  const move = moves.findLast((m) => m.t0 <= s);
  if (!move) return moves[0]?.from ?? {x: W / 2, y: H / 2};
  const e = ease(clamp((s - move.t0) / (move.t1 - move.t0), 0, 1)), u = 1 - e;
  return {x: u * u * move.from.x + 2 * u * e * move.ctrl.x + e * e * move.to.x,
          y: u * u * move.from.y + 2 * u * e * move.ctrl.y + e * e * move.to.y};
}

// The camera rectangle in CSS px at source time s, eased between the first `upto` keyframes.
function cameraAt(s, upto = cameras.length) {
  const rect = (c) => {
    const w = clamp(c.w, 320, W), h = w * H / W;
    return {x: clamp(c.x, 0, W - w), y: clamp(c.y, 0, H - h), w};
  };
  const i = cameras.slice(0, upto).findLastIndex((c) => c.t <= s);
  if (i < 0) return {x: 0, y: 0, w: W};
  const to = rect(cameras[i]), from = i > 0 ? cameraAt(cameras[i].t, i) : to;
  const k = cameras[i].dur ? ease(clamp((s - cameras[i].t) / cameras[i].dur, 0, 1)) : 1;
  return {x: mix(from.x, to.x, k), y: mix(from.y, to.y, k), w: mix(from.w, to.w, k)};
}

function arrow(size) {
  return Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${Math.round(28 * size)}" height="${Math.round(36 * size)}" viewBox="0 0 28 36">
    <path d="M3 2 L3 27 L9.5 21 L14 32 L18.5 30 L14 19.5 L23 19.5 Z" fill="#111" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></svg>`);
}
const ARROWS = new Map();

function ripple(age) {
  const k = ease(age / RIPPLE), r = (6 + 24 * k) * S, size = Math.ceil(r * 2 + 8 * S);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}">
    <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="rgba(31,77,58,${0.16 * (1 - k)})" stroke="rgba(31,77,58,${0.6 * (1 - k)})" stroke-width="${2 * S}"/></svg>`;
  return {input: Buffer.from(svg), half: size / 2};
}

mkdirSync(join(HERE, "out"), {recursive: true});
const out = join(HERE, "out", "lionet-demo.mp4");
const ffmpeg = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", `${OUT_W}x${OUT_H}`,
  "-r", String(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
  "-movflags", "+faststart", out], {stdio: ["pipe", "inherit", "inherit"]});
const write = (buf) => new Promise((done) => (ffmpeg.stdin.write(buf) ? done() : ffmpeg.stdin.once("drain", done)));

let s = frames[0].t, i = 0, count = 0;
while (s < end) {
  while (i + 1 < frames.length && frames[i + 1].t <= s) i++;
  const p = pointerAt(s), cam = cameraAt(s);
  const press = clicks.find((c) => s >= c.t - 0.06 && s < c.t + 0.12);
  const size = press ? 0.86 : 1, key = String(size);
  if (!ARROWS.has(key)) ARROWS.set(key, arrow(size * S));
  const layers = clicks.filter((c) => s >= c.t && s - c.t < RIPPLE).map((c) => {
    const {input, half} = ripple(s - c.t);
    return {input, left: Math.round(c.x * S - half), top: Math.round(c.y * S - half)};
  });
  layers.push({input: ARROWS.get(key), left: clamp(Math.round((p.x - 3 * size) * S), 0, W * S - 28 * S),
               top: clamp(Math.round((p.y - 2 * size) * S), 0, H * S - 36 * S)});
  const composed = await sharp(join(HERE, "frames", frames[i].file)).resize(W * S, H * S, {fit: "fill"})
    .composite(layers).toBuffer();
  const region = {left: Math.round(cam.x * S), top: Math.round(cam.y * S), width: Math.round(cam.w * S),
                  height: Math.round(cam.w * H / W * S)};
  region.width = Math.min(region.width, W * S - region.left);
  region.height = Math.min(region.height, H * S - region.top);
  await write(await sharp(composed).extract(region).resize(OUT_W, OUT_H, {fit: "fill", kernel: "lanczos3"})
    .removeAlpha().raw().toBuffer());
  count++;
  s += factorAt(s) / FPS;
}
ffmpeg.stdin.end();
await new Promise((done, fail) => ffmpeg.on("close", (code) => (code ? fail(new Error(`ffmpeg ${code}`)) : done())));
console.log(`${out}: ${count} frames, ${(count / FPS).toFixed(1)}s`);
