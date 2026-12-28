'use strict';
// A spike: the blood-diameter C library called from Node through koffi.
//
//   const { Diameter } = require('./index');
//   const d = new Diameter(process.env.LIBDIAMETER);   // path to libdiameter.dylib / .so
//   const msg = d.decode(buffer);                       // a lazy view; nothing is copied or turned into objects
//   msg.status === 0 && msg.findName('Origin-Host') !== -1 && msg.str(msg.findName('Origin-Host'));
//
// The result table (a Uint32Array) is filled by the library. See diameter-c/c_api.blood for its layout.
const koffi = require('koffi');

const HDR = 9;
const REC = 6;
const KIND = { UNKNOWN: 0, GROUPED: 1, UTF8: 2, U32: 3, I32: 4, U64: 5, I64: 6, OCTETS: 7, ADDRESS: 8, TIME: 9, APPID: 10 };
const ERRORS = { 0: 'ok', 1: 'truncated', 2: 'bad version', 3: 'bad length', 4: 'bad AVP', 5: 'nesting too deep', 6: 'too long' };

class Message {
  // table: the shared Uint32Array; at: where this message's block starts; input: the Buffer the library read.
  constructor(table, at, input) {
    this.table = table;
    this.at = at;
    this.input = input;
  }
  get status() { return (this.table[this.at] | 0) === 0 ? 0 : -(this.table[this.at] | 0); }
  get error() { return ERRORS[this.status] || `error ${this.status}`; }
  get command() { return this.table[this.at + 3]; }
  get appId() { return this.table[this.at + 4]; }
  get hopByHop() { return this.table[this.at + 5]; }
  get endToEnd() { return this.table[this.at + 6]; }
  get flags() { return this.table[this.at + 7]; }
  get count() { return this.table[this.at + 8]; }
  // Index i is an AVP's position in the message, 0-based, in document order.
  rec(i) { return this.at + HDR + i * REC; }
  code(i) { return this.table[this.rec(i)]; }
  vendor(i) { return this.table[this.rec(i) + 1]; }
  kind(i) { return this.table[this.rec(i) + 5] >>> 8; }
  mandatory(i) { return (this.table[this.rec(i) + 5] & 0x40) !== 0; }
  end(i) { return this.table[this.rec(i) + 4]; }
  // The first top-level AVP with this code and vendor, or -1.
  find(code, vendor = 0) {
    for (let i = 0, n = this.count; i < n;) {
      const r = this.rec(i);
      if (this.table[r] === code && this.table[r + 1] === vendor) return i;
      const e = this.end(i);
      if (e <= i) break;    // a stale view over a reused table: stop rather than loop
      i = e;
    }
    return -1;
  }
  // The first direct child of the group at `parent` with this code and vendor, or -1.
  findChild(parent, code, vendor = 0) {
    for (let i = parent + 1, e = this.end(parent); i < e;) {
      const r = this.rec(i);
      if (this.table[r] === code && this.table[r + 1] === vendor) return i;
      const next = this.end(i);
      if (next <= i) break;
      i = next;
    }
    return -1;
  }
  children(parent) {
    const out = [];
    for (let i = parent + 1, e = this.end(parent); i < e;) {
      out.push(i);
      const next = this.end(i);
      if (next <= i) break;
      i = next;
    }
    return out;
  }
  u32(i) { return this.input.readUInt32BE(this.table[this.rec(i) + 2]); }
  bytes(i) {
    const r = this.rec(i);
    const off = this.table[r + 2];
    return this.input.subarray(off, off + this.table[r + 3]);
  }
  str(i) {
    const r = this.rec(i);
    const off = this.table[r + 2];
    return this.input.toString('utf8', off, off + this.table[r + 3]);
  }
}

class Diameter {
  constructor(libPath) {
    this.lib = koffi.load(libPath);
    this.noop = this.lib.func('uint64_t diam_noop(uint64_t x)');
    // Pointers are passed as Buffers and typed arrays; the library fills the table in place.
    this.decodeOne = this.lib.func('int64_t diam_decode(const uint8_t *msg, size_t len, _Out_ uint32_t *table, size_t table_len)');
    this.decodeMany = this.lib.func('int64_t diam_decode_batch(const uint8_t *buf, size_t len, _Out_ uint32_t *table, size_t table_len)');
    this.encodeBlock = this.lib.func('int64_t diam_encode(const uint8_t *buf, size_t buf_len, const uint32_t *block, size_t block_len, _Out_ uint8_t *out, size_t out_len)');
    this.out = Buffer.allocUnsafe(1 << 16);
    this.avpKey = this.lib.func('int64_t diam_avp_key(const uint8_t *name, size_t len, _Out_ uint32_t *out, size_t out_len)');
    this.trapCode = this.lib.func('int32_t blood_last_trap_code(void)');
    this.table = new Uint32Array(1 << 16);
    this.keys = new Map();
    this.keyOut = new Uint32Array(2);
  }

  // The library answers a call it refused (a trap: an overlapping buffer, a null pointer with a length,
  // arithmetic overflow) with 0 and records why. 0 is never a valid answer from decode or encode.
  _checkTrap(n, what) {
    if (n === 0) {
      const code = this.trapCode();
      if (code !== 0) throw new Error(`${what} trapped (trap code ${code})`);
    }
    return n;
  }

  _grow(words) {
    let n = this.table.length;
    while (n < words) n *= 2;
    this.table = new Uint32Array(n);
  }

  // One message. The returned view is valid until the next call.
  decode(buf) {
    for (;;) {
      const w = this._checkTrap(this.decodeOne(buf, buf.length, this.table, this.table.length), 'diam_decode');
      if (w === -7) { this._grow(this.table.length * 2); continue; }
      return new Message(this.table, 0, buf);
    }
  }

  // `framed` holds messages each preceded by its length (4 bytes, big endian). Returns the views, in order.
  decodeFramed(framed) {
    for (;;) {
      const w = this.decodeMany(framed, framed.length, this.table, this.table.length);
      if (w === 0 && framed.length > 0) this._checkTrap(w, 'diam_decode_batch');
      if (w === -7) { this._grow(this.table.length * 2); continue; }
      if (w < 0) throw new Error(`batch failed: ${w}`);
      const out = [];
      for (let at = 0; at < w; at += HDR + this.table[at + 8] * REC) out.push(new Message(this.table, at, framed));
      return out;
    }
  }

  // Frame several buffers into one and decode them with a single call.
  decodeBatch(bufs) {
    let total = 0;
    for (const b of bufs) total += 4 + b.length;
    if (!this.frame || this.frame.length < total) this.frame = Buffer.allocUnsafe(Math.max(total, 1 << 16));
    let off = 0;
    for (const b of bufs) { this.frame.writeUInt32BE(b.length, off); b.copy(this.frame, off + 4); off += 4 + b.length; }
    return this.decodeFramed(this.frame.subarray(0, total));
  }

  // Write a decoded message back out as a new Buffer. Fails with an Error for a table that is not valid.
  encode(msg) {
    return this._encode(msg.input, msg.table.subarray(msg.at));
  }

  _encode(data, block) {
    for (;;) {
      const n = this._encodeInto(data, block, this.out);
      if (n === -7) { this.out = Buffer.allocUnsafe(this.out.length * 4); continue; }
      if (n < 0) throw new Error(`diam_encode failed: ${n}`);
      return Buffer.from(this.out.subarray(0, n));
    }
  }

  _encodeInto(data, block, out) {
    return this._checkTrap(this.encodeBlock(data, data.length, block, block.length, out, out.length), 'diam_encode');
  }

  // Build a message from scratch. The library does the lengths, padding and nesting.
  builder(command, appId, flags = 0x80, hopByHop = 0, endToEnd = 0) {
    return new Builder(this, command, appId, flags, hopByHop, endToEnd);
  }

  // [vendor, code] for a dictionary name such as "Origin-Host", or undefined. Cached.
  key(name) {
    let k = this.keys.get(name);
    if (k === undefined) {
      const nb = Buffer.from(name, 'utf8');
      const r = this._checkTrap(this.avpKey(nb, nb.length, this.keyOut, 2), 'diam_avp_key');
      k = r === 1 ? [this.keyOut[0], this.keyOut[1]] : null;
      if (this.keys.size >= 10000) this.keys.clear();   // names come from the caller: keep the cache bounded
      this.keys.set(name, k);
    }
    return k === null ? undefined : k;
  }
}

class Builder {
  constructor(d, command, appId, flags, hopByHop, endToEnd) {
    this.d = d;
    this.head = [command, appId, hopByHop, endToEnd, flags];
    this.recs = [];     // [code, vendor, off, len, end, flags | kind << 8]
    this.open = [];     // indexes of groups still open
    this.data = Buffer.allocUnsafe(256);
    this.used = 0;
  }
  _put(buf) {
    if (this.used + buf.length > this.data.length) {
      const bigger = Buffer.allocUnsafe(Math.max(this.data.length * 2, this.used + buf.length));
      this.data.copy(bigger, 0, 0, this.used);
      this.data = bigger;
    }
    buf.copy(this.data, this.used);
    this.used += buf.length;
    return this.used - buf.length;
  }
  _avp(code, vendor, mandatory, off, len, kind) {
    for (const [name, v] of [['code', code], ['vendor', vendor]]) {
      if (!Number.isInteger(v) || v < 0 || v > 0xFFFFFFFF) throw new RangeError(`${name} must be an integer from 0 to 4294967295`);
    }
    const flags = (vendor !== 0 ? 0x80 : 0) | (mandatory ? 0x40 : 0);
    this.recs.push([code, vendor, off, len, this.recs.length + 1, flags | (kind << 8)]);
    return this;
  }
  bytes(code, vendor, mandatory, data) { return this._avp(code, vendor, mandatory, this._put(data), data.length, 0); }
  text(code, vendor, mandatory, s) { return this.bytes(code, vendor, mandatory, Buffer.from(s, 'utf8')); }
  u32(code, vendor, mandatory, v) {
    if (!Number.isInteger(v) || v < 0 || v > 0xFFFFFFFF) throw new RangeError('value must be an integer from 0 to 4294967295');
    const b = Buffer.allocUnsafe(4); b.writeUInt32BE(v);
    return this.bytes(code, vendor, mandatory, b);
  }
  beginGroup(code, vendor, mandatory) { this.open.push(this.recs.length); return this._avp(code, vendor, mandatory, 0, 0, 1); }
  endGroup() { if (this.open.length > 0) this.recs[this.open.pop()][4] = this.recs.length; return this; }
  finish() {
    while (this.open.length > 0) this.endGroup();
    const t = new Uint32Array(HDR + this.recs.length * REC);
    const [command, appId, hopByHop, endToEnd, flags] = this.head;
    t[3] = command; t[4] = appId; t[5] = hopByHop; t[6] = endToEnd; t[7] = flags; t[8] = this.recs.length;
    this.recs.forEach((r, i) => t.set(r, HDR + i * REC));
    return this.d._encode(this.data.subarray(0, this.used), t);
  }
}

// Message.findName needs the library to resolve names, so it lives here as a helper.
function findName(d, msg, name) {
  const k = d.key(name);
  return k === undefined ? -1 : msg.find(k[1], k[0]);
}

module.exports = { Diameter, Message, Builder, findName, KIND, ERRORS, HDR, REC };
