/**
 * Client-side ESP-IDF NVS (V2) partition binary generator.
 * Matches esp-idf's nvs_partition_gen.py binary layout and CRC32 rules.
 */

const PAGE_SIZE = 4096;
const FIRST_ENTRY_OFFSET = 64;
const ENTRY_SIZE = 32;
const MAX_ENTRIES = 126;

const STATE_ACTIVE = 0xfffffffe;
const STATE_FULL = 0xfffffffc;
const VERSION2 = 0xfe;
const CHUNK_ANY = 0xff;

const TYPE_U8 = 0x01;
const TYPE_SZ = 0x21;

const CRC32_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let k = 0; k < 8; k++) {
      c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
    }
    table[i] = c >>> 0;
  }
  return table;
})();

/**
 * Matches Python `zlib.crc32(data, 0xFFFFFFFF)`:
 * initial state starts at `0xFFFFFFFF ^ 0xFFFFFFFF = 0`, then final XOR `0xFFFFFFFF`.
 */
function crc32InitFF(bytes) {
  let crc = 0x00000000;
  for (let i = 0; i < bytes.length; i++) {
    crc = CRC32_TABLE[(crc ^ bytes[i]) & 0xff] ^ (crc >>> 8);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function encodeUtf8(str) {
  if (typeof TextEncoder !== 'undefined') {
    return new TextEncoder().encode(str);
  }
  const out = [];
  for (let i = 0; i < str.length; i++) {
    let code = str.charCodeAt(i);
    if (code < 0x80) {
      out.push(code);
    } else if (code < 0x800) {
      out.push(0xc0 | (code >> 6), 0x80 | (code & 0x3f));
    } else if (code >= 0xd800 && code <= 0xdbff && i + 1 < str.length) {
      const next = str.charCodeAt(++i);
      code = 0x10000 + ((code - 0xd800) << 10) + (next - 0xdc00);
      out.push(
        0xf0 | (code >> 18),
        0x80 | ((code >> 12) & 0x3f),
        0x80 | ((code >> 6) & 0x3f),
        0x80 | (code & 0x3f)
      );
    } else {
      out.push(0xe0 | (code >> 12), 0x80 | ((code >> 6) & 0x3f), 0x80 | (code & 0x3f));
    }
  }
  return new Uint8Array(out);
}

function writeU32LE(buf, offset, val) {
  buf[offset] = val & 0xff;
  buf[offset + 1] = (val >>> 8) & 0xff;
  buf[offset + 2] = (val >>> 16) & 0xff;
  buf[offset + 3] = (val >>> 24) & 0xff;
}

function writeU16LE(buf, offset, val) {
  buf[offset] = val & 0xff;
  buf[offset + 1] = (val >>> 8) & 0xff;
}

function computeEntryHeaderCrc(entry) {
  const crcBuf = new Uint8Array(28);
  crcBuf.set(entry.subarray(0, 4), 0);
  crcBuf.set(entry.subarray(8, 32), 4);
  writeU32LE(entry, 4, crc32InitFF(crcBuf));
}

function writeKeyField(entry, key) {
  const keyBytes = encodeUtf8(key);
  if (keyBytes.length === 0 || keyBytes.length > 15) {
    throw new Error(`NVS key "${key}" must be 1 to 15 UTF-8 bytes`);
  }
  entry.fill(0x00, 8, 24);
  entry.set(keyBytes, 8);
}

class NvsPage {
  constructor(pageSeq, buf, pageOffset) {
    this.buf = buf;
    this.pageOffset = pageOffset;
    this.entryNum = 0;

    // Buffer starts prefilled with 0xFF
    writeU32LE(this.buf, this.pageOffset + 0, STATE_ACTIVE);
    writeU32LE(this.buf, this.pageOffset + 4, pageSeq);
    this.buf[this.pageOffset + 8] = VERSION2;

    const headerCrc = crc32InitFF(this.buf.subarray(this.pageOffset + 4, this.pageOffset + 28));
    writeU32LE(this.buf, this.pageOffset + 28, headerCrc);
  }

  markFull() {
    writeU32LE(this.buf, this.pageOffset + 0, STATE_FULL);
  }

  markEntryWritten(slotIdx) {
    const bitNum = slotIdx * 2;
    const byteIdx = 32 + (bitNum >>> 3);
    const bitOffset = bitNum & 7;
    this.buf[this.pageOffset + byteIdx] &= ~(1 << bitOffset);
  }

  writeRawEntries(data, entryCount) {
    const start = this.pageOffset + FIRST_ENTRY_OFFSET + this.entryNum * ENTRY_SIZE;
    this.buf.set(data, start);
    for (let i = 0; i < entryCount; i++) {
      this.markEntryWritten(this.entryNum);
      this.entryNum += 1;
    }
  }
}

/**
 * Generate a full NVS partition binary buffer (`Uint8Array`).
 * Reserves the final 4096-byte page as empty (all 0xFF) per ESP-IDF requirements.
 */
export function buildNvsPartition(entries, partitionSize = 0x6000) {
  if (!Number.isInteger(partitionSize) || partitionSize < PAGE_SIZE * 3 || partitionSize % PAGE_SIZE !== 0) {
    throw new Error(`Invalid NVS partition size: ${partitionSize} (must be multiple of 4096 and >= 12288)`);
  }

  const maxWritablePages = partitionSize / PAGE_SIZE - 1;
  const image = new Uint8Array(partitionSize);
  image.fill(0xff);

  let pageSeq = 0;
  let curPage = new NvsPage(pageSeq, image, 0);

  const openNextPage = () => {
    if (pageSeq + 1 >= maxWritablePages) {
      throw new Error('Configuration data exceeds available NVS partition capacity');
    }
    curPage.markFull();
    pageSeq += 1;
    curPage = new NvsPage(pageSeq, image, pageSeq * PAGE_SIZE);
  };

  const writePrimitiveU8 = (nsIdx, key, val) => {
    if (curPage.entryNum >= MAX_ENTRIES) {
      openNextPage();
    }
    const entry = new Uint8Array(ENTRY_SIZE);
    entry.fill(0xff);
    entry[0] = nsIdx & 0xff;
    entry[1] = TYPE_U8;
    entry[2] = 0x01;
    entry[3] = CHUNK_ANY;
    writeKeyField(entry, key);
    entry[24] = val & 0xff;
    computeEntryHeaderCrc(entry);
    curPage.writeRawEntries(entry, 1);
  };

  const writeString = (nsIdx, key, valStr) => {
    const strBytes = encodeUtf8(`${valStr}\0`);
    if (strBytes.length > 4000) {
      throw new Error(`NVS string "${key}" exceeds 4000 bytes`);
    }
    const dataEntries = Math.ceil(strBytes.length / ENTRY_SIZE);
    const totalEntries = 1 + dataEntries;

    if (curPage.entryNum + totalEntries >= MAX_ENTRIES) {
      openNextPage();
    }

    const header = new Uint8Array(ENTRY_SIZE);
    header.fill(0xff);
    header[0] = nsIdx & 0xff;
    header[1] = TYPE_SZ;
    header[2] = totalEntries;
    header[3] = CHUNK_ANY;
    writeKeyField(header, key);
    writeU16LE(header, 24, strBytes.length);
    writeU32LE(header, 28, crc32InitFF(strBytes));
    computeEntryHeaderCrc(header);

    const payload = new Uint8Array(dataEntries * ENTRY_SIZE);
    payload.fill(0xff);
    payload.set(strBytes, 0);

    curPage.writeRawEntries(header, 1);
    curPage.writeRawEntries(payload, dataEntries);
  };

  const namespaces = new Map();
  let nextNsIdx = 0;

  for (const item of entries) {
    if (!item || !item.namespace || !item.key) continue;

    let nsIdx = namespaces.get(item.namespace);
    if (!nsIdx) {
      nextNsIdx += 1;
      if (nextNsIdx > 254) {
        throw new Error('Too many NVS namespaces');
      }
      nsIdx = nextNsIdx;
      namespaces.set(item.namespace, nsIdx);
      writePrimitiveU8(0, item.namespace, nsIdx);
    }

    if (item.type === 'u8') {
      writePrimitiveU8(nsIdx, item.key, item.value);
    } else if (item.type === 'string') {
      writeString(nsIdx, item.key, String(item.value));
    } else {
      throw new Error(`Unsupported NVS entry type: ${item.type}`);
    }
  }

  return image;
}

/**
 * Normalize an endpoint URL to match firmware `sanitize_url()`:
 * trim whitespace, ensure http(s):// scheme, and append trailing slash.
 */
export function normalizeEndpointUrl(raw) {
  let u = String(raw || '').trim();
  if (!u) return '';
  if (!/^https?:\/\//i.test(u)) {
    u = `https://${u}`;
  }
  while (u.endsWith(' ') || u.endsWith('\r') || u.endsWith('\n')) {
    u = u.slice(0, -1);
  }
  if (u && !u.endsWith('/')) {
    u += '/';
  }
  return u;
}

/**
 * Build the Signal Scout Watcher NVS binary from user configuration fields.
 */
export function buildWatcherNvsPartition(config, partitionSize = 0x6000) {
  const entries = [];

  const apiKey = String(config.apiKey || '').trim();
  if (apiKey) {
    entries.push({ namespace: 'auth', key: 'api_key', type: 'string', value: apiKey });
  }

  const wifiCreds = String(config.wifiCreds || '').trim();
  if (wifiCreds) {
    entries.push({ namespace: 'config', key: 'wifi_creds', type: 'string', value: wifiCreds });
  }

  if (config.wifiVerified !== undefined && config.wifiVerified !== null) {
    entries.push({ namespace: 'config', key: 'wifi_verified', type: 'u8', value: config.wifiVerified ? 1 : 0 });
  }

  const apiUrl = normalizeEndpointUrl(config.apiUrl);
  if (apiUrl) {
    entries.push({ namespace: 'config', key: 'api_url', type: 'string', value: apiUrl });
  }

  const hbUrl = normalizeEndpointUrl(config.hbUrl);
  if (hbUrl) {
    entries.push({ namespace: 'config', key: 'hb_url', type: 'string', value: hbUrl });
  }

  const defsUrl = normalizeEndpointUrl(config.defsUrl);
  if (defsUrl) {
    entries.push({ namespace: 'config', key: 'defs_url', type: 'string', value: defsUrl });
  }

  if (entries.length === 0) {
    throw new Error('Enter at least one configuration value before generating an NVS partition.');
  }

  return buildNvsPartition(entries, partitionSize);
}
