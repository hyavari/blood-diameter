'use strict';
// Prints "<command> <fingerprint>" for every message, read through the C library: the same line as bench/node/verify.js.
const fs = require('fs');
const { Diameter, KIND } = require('./index');

function readFramed(path) {
  const b = fs.readFileSync(path);
  return b;
}

function fingerprint(m) {
  let h = 2166136261;
  const byte = (b) => { h = Math.imul(h ^ (b & 255), 16777619) >>> 0; };
  const u32 = (v) => { byte(v >>> 24); byte(v >>> 16); byte(v >>> 8); byte(v); };
  u32(m.command); u32(m.appId); u32(m.hopByHop); u32(m.endToEnd);
  const open = [];
  for (let i = 0; i < m.count; i++) {
    while (open.length > 0 && open[open.length - 1] === i) { byte(178); open.pop(); }
    const k = m.kind(i);
    if (k === KIND.UNKNOWN) { byte(162); continue; }
    byte(161); u32(m.vendor(i)); u32(m.code(i));
    if (k === KIND.GROUPED) { byte(177); open.push(m.end(i)); }
    else if (k === KIND.U32) u32(m.u32(i));
    else if (k === KIND.UTF8 || k === KIND.OCTETS) { const b = m.bytes(i); u32(b.length); for (const x of b) byte(x); }
  }
  while (open.length > 0) { byte(178); open.pop(); }
  return h;
}

if (require.main === module) {
  const d = new Diameter(process.env.LIBDIAMETER);
  const framed = readFramed(process.argv[2]);
  const out = [];
  for (const m of d.decodeFramed(framed)) out.push(m.status === 0 ? `${m.command} ${fingerprint(m)}` : 'ERROR');
  console.log(out.join('\n'));
}
module.exports = { fingerprint };
