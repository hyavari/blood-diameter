'use strict';
// Round trip and build through the C library. Decodes every message of a corpus, encodes it again and
// compares bytes; then builds a message from scratch and has the diameter npm package read it back.
const fs = require('fs');
const path = require('path');
const assert = require('assert');
const { Diameter } = require('./index');
const npm = require(path.join(__dirname, '..', 'bench', 'node', 'node_modules', 'diameter', 'lib', 'diameter-codec'));

const d = new Diameter(process.env.LIBDIAMETER);
for (const file of process.argv.slice(2)) {
  const framed = fs.readFileSync(file);
  let same = 0, n = 0;
  for (const m of d.decodeFramed(framed)) {
    n++;
    const start = m.table[m.at + 1], len = m.table[m.at + 2];
    if (d.encode(m).equals(framed.subarray(start, start + len))) same++;
  }
  console.log(`${path.basename(file)}: ${same} of ${n} messages encode back to identical bytes`);
  assert.strictEqual(same, n);
}

const wire = d.builder(316, 16777251, 0x80 | 0x40, 11, 22)
  .text(263, 0, true, 'mme01.epc.example.org;100;7')
  .u32(277, 0, true, 1)
  .text(264, 0, true, 'mme01.epc.example.org')
  .text(296, 0, true, 'epc.example.org')
  .text(283, 0, true, 'hss.example.org')
  .text(1, 0, true, '302220123456789')
  .beginGroup(1400, 10415, true)
  .u32(1423, 10415, true, 1)
  .endGroup()
  .finish();
const back = d.decode(wire);
assert.strictEqual(back.status, 0);
assert.strictEqual(back.count, 8);
assert.strictEqual(back.str(back.find(1)), '302220123456789');
// The diameter npm package, a decoder written separately, reads it too.
const msg = npm.decodeMessage(wire);
const body = Object.fromEntries(msg.body.filter(([k]) => typeof k === 'string' && k !== 'Subscription-Data'));
assert.strictEqual(body['User-Name'], '302220123456789');
assert.strictEqual(body['Origin-Host'], 'mme01.epc.example.org');
assert.strictEqual(msg.header.hopByHopId, 11);
assert.deepStrictEqual(msg.body.find(([k]) => k === 'Subscription-Data')[1], [['Context-Identifier', 1]]);
console.log('built a message with a group; the C library and the diameter npm package read it the same way');

// A call the library refuses (here: an output buffer that overlaps the input) is reported, not taken for success.
{
  const buf = Buffer.alloc(64);
  const ok = d.decode(wire);
  assert.throws(() => d._encodeInto(wire, ok.table.subarray(0), wire), /trapped/);
}

// An encode of the block of a message that did not decode is refused, as is a command code above 24 bits.
{
  const bad = Buffer.from(wire); bad[0] = 9;
  const m = d.decode(bad);
  assert.notStrictEqual(m.status, 0);
  assert.throws(() => d.encode(m), /diam_encode failed: -9/);
  assert.throws(() => d.builder(16777217, 0).text(264, 0, true, 'x').finish(), /diam_encode failed: -6/);
}

// Numbers that do not fit 32 bits are refused, not wrapped.
assert.throws(() => d.builder(1, 0).u32(1, 0, true, 4294967296), RangeError);
assert.throws(() => d.builder(1, 0).u32(1, 0, true, -1), RangeError);
assert.throws(() => d.builder(1, 0).text(4294967296, 0, true, 'x'), RangeError);
console.log('a refused call, a failed block, an oversized command and out-of-range numbers are all reported');
