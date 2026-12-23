// Chrome's MediaRecorder writes an MP4 in fragments and stores a wrong length in its header. This writes the real one.
// Usage: node scripts/demo/fix-mp4.js <video.mp4> [expected seconds]
const fs = require("fs");

const CONTAINERS = new Set(["moov", "trak", "mdia", "moof", "traf"]);

function* boxes(data, start, end) {
  while (start + 8 <= end) {
    const size = data.readUInt32BE(start);
    const type = data.toString("latin1", start + 4, start + 8);
    if (size < 8 || start + size > end) throw new Error(`unexpected box ${type} of size ${size}`);
    yield { type, body: start + 8 };
    if (CONTAINERS.has(type)) yield* boxes(data, start + 8, start + size);
    start += size;
  }
}

// Seconds from the start to the end of the last frame, summed from the frames themselves.
function fixDuration(file) {
  const data = fs.readFileSync(file);
  const all = [...boxes(data, 0, data.length)];
  const header = (type) => {
    const box = all.find((b) => b.type === type);
    if (!box || data[box.body] !== 1) throw new Error(`${type}: only the 64-bit header Chrome writes is supported`);
    return box.body;
  };
  const [mvhd, tkhd, mdhd] = [header("mvhd"), header("tkhd"), header("mdhd")];
  let end = 0;
  let base = 0;
  for (const { type, body } of all) {
    if (type === "tfdt") base = Number(data.readBigUInt64BE(body + 4));
    if (type !== "trun") continue;
    const flags = data.readUIntBE(body + 1, 3);
    if (!(flags & 0x100)) throw new Error("trun without frame durations");
    const count = data.readUInt32BE(body + 4);
    const step = 4 * [0x100, 0x200, 0x400, 0x800].filter((f) => flags & f).length;
    let at = body + 8 + (flags & 1 ? 4 : 0) + (flags & 4 ? 4 : 0);
    for (let i = 0; i < count; i++, at += step) base += data.readUInt32BE(at);
    end = Math.max(end, base);
  }
  const seconds = end / data.readUInt32BE(mdhd + 20);
  const movie = BigInt(Math.round(seconds * data.readUInt32BE(mvhd + 20)));
  data.writeBigUInt64BE(movie, mvhd + 24);
  data.writeBigUInt64BE(movie, tkhd + 28);
  data.writeBigUInt64BE(BigInt(end), mdhd + 24);
  fs.writeFileSync(file, data);
  return seconds;
}

module.exports = { fixDuration };

if (require.main === module) {
  const seconds = fixDuration(process.argv[2]);
  console.log(`${process.argv[2]}: ${seconds.toFixed(1)} s`);
  const expected = Number(process.argv[3] || 0);
  if (expected && Math.abs(seconds - expected) > 2) { console.error(`expected about ${expected} s`); process.exit(1); }
}
