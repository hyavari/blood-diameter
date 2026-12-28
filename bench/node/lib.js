'use strict';
const fs = require('fs');
const diameter = require('diameter');
const codec = require('diameter/lib/diameter-codec');
const dd = require('diameter-dictionary');

const typeByName = new Map(dd.avps.map(a => [a.name, a]));

function readCorpus(path) {
  const b = fs.readFileSync(path);
  const msgs = [];
  let off = 0;
  while (off < b.length) {
    const n = b.readUInt32BE(off);
    msgs.push(b.subarray(off + 4, off + 4 + n));
    off += 4 + n;
  }
  return msgs;
}

// fingerprint: FNV-1a (32 bit) over a canonical byte stream, the same in every implementation.
//   header: command, application id, hop-by-hop id, end-to-end id (4 bytes each, big endian)
//   each AVP in document order: 0xA1 vendor code (known to the public dictionary) or
//   0xA2 alone (not known: the Node library drops the code of an AVP it does not know); then Unsigned32: the value (4 bytes); UTF8String and OctetString:
//   length (4 bytes) and the bytes; Grouped: 0xB1, the children, 0xB2.
// Strings are assumed to be valid UTF-8: Node decodes them through a JavaScript string, which would
// change invalid bytes. The test messages are ASCII.
// Other types contribute only their code. See README, "How the libraries are checked".
// Node replaces an enumerated Unsigned32 by the enum's name; turn it back into the number.
function enumCode(e, name) {
  const hit = (e.enums || []).find((x) => x.name === name);
  if (!hit) throw new Error(`no enum ${name} for ${e.name}`);
  return hit.code;
}

function fingerprint(msg) {
  let h = 2166136261;
  const byte = (b) => { h = Math.imul(h ^ (b & 255), 16777619) >>> 0; };
  const u32 = (v) => { byte(v >>> 24); byte(v >>> 16); byte(v >>> 8); byte(v); };
  const bytes = (buf) => { u32(buf.length); for (const b of buf) byte(b); };
  u32(msg.header.commandCode); u32(msg.header.applicationId);
  u32(msg.header.hopByHopId); u32(msg.header.endToEndId);
  const walk = (list) => {
    for (const [name, val] of list) {
      const e = typeof name === 'string' ? typeByName.get(name) : undefined;
      if (e === undefined) { byte(0xA2); continue; }
      byte(0xA1); u32(e.vendorId); u32(e.code);
      if (Array.isArray(val)) { byte(0xB1); walk(val); byte(0xB2); }
      else if (e.type === 'Unsigned32') u32(typeof val === 'string' ? enumCode(e, val) : val);
      else if (e.type === 'UTF8String') bytes(Buffer.from(val, 'utf8'));
      else if (e.type === 'OctetString') bytes(val);
    }
  };
  walk(msg.body);
  return h;
}

module.exports = { readCorpus, codec, fingerprint, diameter };
