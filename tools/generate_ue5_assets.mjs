import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const outRoot = path.resolve(__dirname, '..', 'UE5_PoolCore', 'RawAssets');
const texDir = path.join(outRoot, 'Textures');
const meshDir = path.join(outRoot, 'Meshes');
const audioDir = path.join(outRoot, 'Audio');

fs.mkdirSync(texDir, { recursive: true });
fs.mkdirSync(meshDir, { recursive: true });
fs.mkdirSync(audioDir, { recursive: true });

// ---------------- Fast CRC32 + Pure Node PNG Encoder ----------------
const CRC_TABLE = new Uint32Array(256);
for (let n = 0; n < 256; n++) {
  let c = n;
  for (let k = 0; k < 8; k++) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
  CRC_TABLE[n] = c >>> 0;
}
function crc32(buf) {
  let c = 0xffffffff;
  for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}
function pngChunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length, 0);
  const t = Buffer.from(type, 'ascii');
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(Buffer.concat([t, data])), 0);
  return Buffer.concat([len, t, data, crc]);
}
function writePngRGB(filePath, width, height, rgb) {
  const raw = Buffer.alloc(height * (1 + width * 3));
  for (let y = 0; y < height; y++) {
    const rowOff = y * (1 + width * 3);
    raw[rowOff] = 0;
    rgb.copy(raw, rowOff + 1, y * width * 3, (y + 1) * width * 3);
  }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8; // bit depth
  ihdr[9] = 2; // RGB
  ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;
  const sig = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  const compressed = zlib.deflateSync(raw, { level: 6 });
  const png = Buffer.concat([sig, pngChunk('IHDR', ihdr), pngChunk('IDAT', compressed), pngChunk('IEND', Buffer.alloc(0))]);
  fs.writeFileSync(filePath, png);
}

function seeded(seed) {
  let s = seed % 2147483647;
  if (s <= 0) s += 2147483646;
  return () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646;
}

function clampByte(v) {
  return v < 0 ? 0 : v > 255 ? 255 : (v | 0);
}

function periodicNoise(u, v, freq, seed) {
  const x = u * freq * Math.PI * 2;
  const y = v * freq * Math.PI * 2;
  return (
    Math.sin(x + seed * 1.7 + Math.cos(y * 1.0 + seed * 0.9) * 0.8) * 0.5 +
    Math.cos(y * 2.0 - seed * 1.3 + Math.sin(x + seed * 2.1) * 0.6) * 0.3 +
    Math.sin(x * 2.0 - y * 2.0 + seed * 3.1) * 0.2
  );
}

function heightToNormalRGB(heights, size, strength) {
  const out = Buffer.alloc(size * size * 3);
  for (let y = 0; y < size; y++) {
    const ym = (y - 1 + size) % size;
    const yp = (y + 1) % size;
    for (let x = 0; x < size; x++) {
      const xm = (x - 1 + size) % size;
      const xp = (x + 1) % size;
      const dx = (heights[y * size + xm] - heights[y * size + xp]) * strength;
      const dy = (heights[ym * size + x] - heights[yp * size + x]) * strength;
      const dz = 1.0;
      const inv = 1.0 / Math.sqrt(dx * dx + dy * dy + dz * dz);
      const i = (y * size + x) * 3;
      out[i] = clampByte((dx * inv * 0.5 + 0.5) * 255);
      // DirectX / Unreal Engine normal map flips green (-Y)
      out[i + 1] = clampByte((-dy * inv * 0.5 + 0.5) * 255);
      out[i + 2] = clampByte((dz * inv * 0.5 + 0.5) * 255);
    }
  }
  return out;
}

// ---------------- 1. 2048x2048 Warm Ivory-Cream Porcelain Tiles ----------------
function generatePorcelain() {
  const size = 2048;
  const cells = 8; // 8x8 tiles per 160cm repeat -> 20cm commercial swimming-pool porcelain tile
  const step = size / cells;
  const grout = 4;
  const bevel = 5;
  const rand = seeded(7331);

  const base = Buffer.alloc(size * size * 3);
  const orm = Buffer.alloc(size * size * 3);
  const heights = new Float32Array(size * size);

  const tileMeta = [];
  for (let r = 0; r < cells; r++) {
    for (let c = 0; c < cells; c++) {
      tileMeta.push({
        tone: (rand() - 0.5) * 10,
        warm: (rand() - 0.5) * 3,
        rough: 0.18 + rand() * 0.10,
        tiltX: (rand() - 0.5) * 0.032,
        tiltY: (rand() - 0.5) * 0.032,
        phase: rand() * 10
      });
    }
  }

  for (let y = 0; y < size; y++) {
    const row = Math.floor(y / step);
    const ly = y - row * step;
    const v = y / size;
    for (let x = 0; x < size; x++) {
      const col = Math.floor(x / step);
      const lx = x - col * step;
      const u = x / size;
      const idx = y * size + x;
      const p3 = idx * 3;
      const m = tileMeta[row * cells + col];

      const distEdge = Math.min(lx, step - 1 - lx, ly, step - 1 - ly);
      const grain = ((Math.sin(x * 12.9898 + y * 78.233) * 43758.5453) % 1);
      const gAbs = Math.abs(grain);

      if (distEdge <= grout) {
        // Crisp warm-grey recessed cement grout (#8c897c)
        const gv = (gAbs - 0.5) * 12;
        base[p3] = clampByte(140 + gv);
        base[p3 + 1] = clampByte(137 + gv);
        base[p3 + 2] = clampByte(124 + gv);
        const cornerAO = Math.min(1, (Math.min(lx, step - 1 - lx) + Math.min(ly, step - 1 - ly)) / 18);
        orm[p3] = clampByte(148 + cornerAO * 52); // AO
        orm[p3 + 1] = clampByte(0.86 * 255);        // Roughness
        orm[p3 + 2] = 0;                            // Metallic
        heights[idx] = 0.05 + gAbs * 0.02;
      } else {
        let h = 0.92;
        let bevelAO = 1.0;
        if (distEdge < grout + bevel) {
          const t = (distEdge - grout) / bevel;
          const s = t * t * (3 - 2 * t);
          h = 0.08 + s * 0.84;
          bevelAO = 0.90 + s * 0.10;
        }
        // Subtle organic kiln-fired glaze ripple
        const kiln = periodicNoise(u + m.phase * 0.05, v - m.phase * 0.03, 5, m.phase) * 0.016;
        const nx = (lx / step - 0.5) * 2;
        const ny = (ly / step - 0.5) * 2;
        heights[idx] = h + kiln + nx * m.tiltX + ny * m.tiltY;

        // Warm ivory-cream liminal Poolrooms porcelain (#e0dcc8)
        const macro = periodicNoise(u, v, 2, 1.4) * 4.0 + (gAbs - 0.5) * 2.5;
        const cr = (224 + m.tone + m.warm + macro) * bevelAO;
        const cg = (220 + m.tone + macro) * bevelAO;
        const cb = (204 + m.tone - m.warm * 0.5 + macro) * bevelAO;

        base[p3] = clampByte(cr);
        base[p3 + 1] = clampByte(cg);
        base[p3 + 2] = clampByte(cb);
        orm[p3] = clampByte(255 * bevelAO);
        orm[p3 + 1] = clampByte((m.rough + (gAbs - 0.5) * 0.02) * 255);
        orm[p3 + 2] = 0;
      }
    }
  }

  writePngRGB(path.join(texDir, 'T_Porcelain_BaseColor.png'), size, size, base);
  writePngRGB(path.join(texDir, 'T_Porcelain_ORM.png'), size, size, orm);
  writePngRGB(path.join(texDir, 'T_Porcelain_Normal.png'), size, size, heightToNormalRGB(heights, size, 3.0));
  console.log('Generated 2048x2048 warm ivory T_Porcelain_*');
}

// ---------------- 1b. 1024x1024 Smooth Matte Warm Plaster ----------------
function generatePlaster() {
  const size = 1024;
  const base = Buffer.alloc(size * size * 3);
  const orm = Buffer.alloc(size * size * 3);
  const heights = new Float32Array(size * size);

  for (let y = 0; y < size; y++) {
    const v = y / size;
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const idx = y * size + x;
      const p3 = idx * 3;
      const macro = periodicNoise(u, v, 3, 2.7);
      const mid = periodicNoise(u, v, 9, 6.1);
      const fine = Math.abs((Math.sin(x * 12.9898 + y * 78.233) * 43758.5453) % 1) - 0.5;
      const n = macro * 0.6 + mid * 0.3 + fine * 0.1;

      base[p3] = clampByte(222 + n * 10);
      base[p3 + 1] = clampByte(214 + n * 9);
      base[p3 + 2] = clampByte(196 + n * 8);
      orm[p3] = clampByte(244 + macro * 10);
      orm[p3 + 1] = clampByte((0.69 + mid * 0.05) * 255); // Matte 0.64..0.74
      orm[p3 + 2] = 0;
      heights[idx] = 0.5 + macro * 0.12 + mid * 0.08 + fine * 0.05;
    }
  }
  writePngRGB(path.join(texDir, 'T_Plaster_BaseColor.png'), size, size, base);
  writePngRGB(path.join(texDir, 'T_Plaster_ORM.png'), size, size, orm);
  writePngRGB(path.join(texDir, 'T_Plaster_Normal.png'), size, size, heightToNormalRGB(heights, size, 1.4));
  console.log('Generated 1024x1024 T_Plaster_*');
}

// ---------------- 1c. 1024x1024 Sunlit Sea of Clouds ----------------
function generateCloudSea() {
  const size = 1024;
  const base = Buffer.alloc(size * size * 3);
  const heights = new Float32Array(size * size);

  for (let y = 0; y < size; y++) {
    const v = y / size;
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const idx = y * size + x;
      const p3 = idx * 3;
      const n1 = periodicNoise(u, v, 3, 1.3);
      const n2 = periodicNoise(u, v, 6, 4.9);
      const n3 = periodicNoise(u, v, 12, 8.7);
      const n4 = periodicNoise(u, v, 24, 15.2);
      // Soft pillowy cumulus profile
      const raw = n1 * 0.50 + n2 * 0.28 + n3 * 0.15 + n4 * 0.07;
      const billow = Math.min(1, Math.max(0, Math.pow(Math.max(0, raw * 1.12 + 0.08), 0.72)));
      heights[idx] = billow;

      base[p3] = clampByte(188 + billow * 60);
      base[p3 + 1] = clampByte(204 + billow * 42);
      base[p3 + 2] = clampByte(218 + billow * 22);
    }
  }
  writePngRGB(path.join(texDir, 'T_CloudSea_BaseColor.png'), size, size, base);
  writePngRGB(path.join(texDir, 'T_CloudSea_Normal.png'), size, size, heightToNormalRGB(heights, size, 4.8));
  console.log('Generated 1024x1024 T_CloudSea_*');
}

// ---------------- 2. 1024x1024 Submerged Pool Mosaic ----------------
function generatePoolMosaic() {
  const size = 1024;
  const cells = 16;
  const step = size / cells;
  const grout = 3;
  const bevel = 5;
  const rand = seeded(9021);

  const base = Buffer.alloc(size * size * 3);
  const orm = Buffer.alloc(size * size * 3);
  const heights = new Float32Array(size * size);

  const meta = [];
  for (let i = 0; i < cells * cells; i++) {
    const pick = rand();
    const rgb = pick > 0.78 ? [118, 184, 194] : pick < 0.22 ? [190, 224, 228] : [154, 206, 214];
    meta.push({ rgb, jit: (rand() - 0.5) * 12, rough: 0.08 + rand() * 0.07 });
  }

  for (let y = 0; y < size; y++) {
    const row = Math.floor(y / step);
    const ly = y - row * step;
    for (let x = 0; x < size; x++) {
      const col = Math.floor(x / step);
      const lx = x - col * step;
      const idx = y * size + x;
      const p3 = idx * 3;
      const m = meta[row * cells + col];
      const d = Math.min(lx, step - 1 - lx, ly, step - 1 - ly);

      if (d <= grout) {
        base[p3] = 86; base[p3 + 1] = 128; base[p3 + 2] = 136;
        orm[p3] = 155; orm[p3 + 1] = 225; orm[p3 + 2] = 0;
        heights[idx] = 0.05;
      } else {
        let h = 0.92;
        let ao = 1.0;
        if (d < grout + bevel) {
          const t = (d - grout) / bevel;
          const s = t * t * (3 - 2 * t);
          h = 0.05 + s * 0.87;
          ao = 0.88 + s * 0.12;
        }
        heights[idx] = h;
        base[p3] = clampByte((m.rgb[0] + m.jit) * ao);
        base[p3 + 1] = clampByte((m.rgb[1] + m.jit) * ao);
        base[p3 + 2] = clampByte((m.rgb[2] + m.jit) * ao);
        orm[p3] = clampByte(255 * ao);
        orm[p3 + 1] = clampByte(m.rough * 255);
        orm[p3 + 2] = 0;
      }
    }
  }

  writePngRGB(path.join(texDir, 'T_PoolMosaic_BaseColor.png'), size, size, base);
  writePngRGB(path.join(texDir, 'T_PoolMosaic_ORM.png'), size, size, orm);
  writePngRGB(path.join(texDir, 'T_PoolMosaic_Normal.png'), size, size, heightToNormalRGB(heights, size, 3.2));
  console.log('Generated 1024x1024 T_PoolMosaic_*');
}

// ---------------- 3. Seamless Water Normal Maps & Caustics ----------------
function generateWaterMaps() {
  const size = 512;
  const genNormal = (file, freqA, freqB, phase) => {
    const h = new Float32Array(size * size);
    for (let y = 0; y < size; y++) {
      const v = y / size;
      for (let x = 0; x < size; x++) {
        const u = x / size;
        const a = Math.PI * 2;
        let val = 0;
        val += Math.sin(u * a * freqA + v * a * 2 + phase) * 0.42;
        val += Math.cos(v * a * freqB - u * a * 3 + phase * 1.4) * 0.34;
        val += Math.sin((u + v) * a * (freqA + 3) - phase * 0.7) * 0.16;
        val += Math.cos((u - v * 2) * a * (freqB + 4) + phase * 2.1) * 0.08;
        h[y * size + x] = val;
      }
    }
    writePngRGB(path.join(texDir, file), size, size, heightToNormalRGB(h, size, 5.2));
  };
  genNormal('T_WaterNormal_A.png', 3, 4, 0.4);
  genNormal('T_WaterNormal_B.png', 5, 3, 2.2);

  // Seamless crisp cellular Voronoi caustic map for LightFunction & bounce
  const rand = seeded(5519);
  const pts = [];
  const cells = 7;
  for (let cy = 0; cy < cells; cy++) {
    for (let cx = 0; cx < cells; cx++) {
      pts.push([cx + rand(), cy + rand()]);
    }
  }
  const cBuf = Buffer.alloc(size * size * 3);
  for (let y = 0; y < size; y++) {
    const py = (y / size) * cells;
    for (let x = 0; x < size; x++) {
      const px = (x / size) * cells;
      let d1 = 99, d2 = 99;
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          const cx = ((Math.floor(px) + dx) % cells + cells) % cells;
          const cy = ((Math.floor(py) + dy) % cells + cells) % cells;
          const pt = pts[cy * cells + cx];
          let ox = pt[0] - px;
          let oy = pt[1] - py;
          if (ox > cells / 2) ox -= cells;
          if (ox < -cells / 2) ox += cells;
          if (oy > cells / 2) oy -= cells;
          if (oy < -cells / 2) oy += cells;
          const d = Math.sqrt(ox * ox + oy * oy);
          if (d < d1) { d2 = d1; d1 = d; }
          else if (d < d2) { d2 = d; }
        }
      }
      const ridge = Math.pow(Math.max(0, 1 - (d2 - d1) * 2.4), 3.0);
      const val = clampByte(70 + ridge * 185);
      const i = (y * size + x) * 3;
      cBuf[i] = val; cBuf[i + 1] = val; cBuf[i + 2] = val;
    }
  }
  writePngRGB(path.join(texDir, 'T_Caustics.png'), size, size, cBuf);

  // Slotted stainless-steel drain grate
  const gw = 512, gh = 128;
  const gBase = Buffer.alloc(gw * gh * 3);
  const gH = new Float32Array(gw * gh);
  for (let y = 0; y < gh; y++) {
    for (let x = 0; x < gw; x++) {
      const inSlot = y > 18 && y < gh - 18 && (x % 28) > 8 && (x % 28) < 20;
      const i = (y * gw + x) * 3;
      if (inSlot) {
        gBase[i] = 32; gBase[i + 1] = 40; gBase[i + 2] = 44;
        gH[y * gw + x] = 0.05;
      } else {
        const brushed = Math.sin(y * 0.8) * 6;
        gBase[i] = clampByte(178 + brushed);
        gBase[i + 1] = clampByte(184 + brushed);
        gBase[i + 2] = clampByte(188 + brushed);
        gH[y * gw + x] = 0.92;
      }
    }
  }
  writePngRGB(path.join(texDir, 'T_DrainGrate_BaseColor.png'), gw, gh, gBase);
  writePngRGB(path.join(texDir, 'T_DrainGrate_Normal.png'), gw, gh, heightToNormalRGB(gH, gw, 2.0).subarray(0, gw * gh * 3));
  console.log('Generated Water normals, Caustics, and Drain Grate');
}

// Fix rectangular normal encoder helper for Drain Grate
function writeDrainGrateNormal() {
  const gw = 512, gh = 128;
  const h = new Float32Array(gw * gh);
  for (let y = 0; y < gh; y++) {
    for (let x = 0; x < gw; x++) {
      const inSlot = y > 18 && y < gh - 18 && (x % 28) > 8 && (x % 28) < 20;
      h[y * gw + x] = inSlot ? 0.05 : 0.92;
    }
  }
  const out = Buffer.alloc(gw * gh * 3);
  for (let y = 0; y < gh; y++) {
    const ym = (y - 1 + gh) % gh;
    const yp = (y + 1) % gh;
    for (let x = 0; x < gw; x++) {
      const xm = (x - 1 + gw) % gw;
      const xp = (x + 1) % gw;
      const dx = (h[y * gw + xm] - h[y * gw + xp]) * 3.0;
      const dy = (h[ym * gw + x] - h[yp * gw + x]) * 3.0;
      const dz = 1.0;
      const inv = 1.0 / Math.sqrt(dx * dx + dy * dy + dz * dz);
      const i = (y * gw + x) * 3;
      out[i] = clampByte((dx * inv * 0.5 + 0.5) * 255);
      out[i + 1] = clampByte((-dy * inv * 0.5 + 0.5) * 255);
      out[i + 2] = clampByte((dz * inv * 0.5 + 0.5) * 255);
    }
  }
  writePngRGB(path.join(texDir, 'T_DrainGrate_Normal.png'), gw, gh, out);
}

// ---------------- 4. Clean OBJ Mesh Builder (UE5 Z-up, cm) ----------------
class ObjBuilder {
  constructor(tileUnit = 160) {
    this.v = [];
    this.vt = [];
    this.vn = [];
    this.f = [];
    this.tileUnit = tileUnit;
    this.curMat = null;
  }
  setMat(name) {
    if (this.curMat !== name) {
      this.curMat = name;
      this.f.push(`usemtl ${name}`);
    }
  }
  addTri(a, b, c, nOpt) {
    const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2];
    const vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
    let nx = uy * vz - uz * vy;
    let ny = uz * vx - ux * vz;
    let nz = ux * vy - uy * vx;
    const len = Math.hypot(nx, ny, nz) || 1;
    nx /= len; ny /= len; nz /= len;
    if (nOpt && nx * nOpt[0] + ny * nOpt[1] + nz * nOpt[2] < 0) {
      [b, c] = [c, b];
      nx = -nx; ny = -ny; nz = -nz;
    }
    const ax = Math.abs(nx), ay = Math.abs(ny), az = Math.abs(nz);
    const uv = (p) => {
      if (az >= ax && az >= ay) return [p[0] / this.tileUnit, p[1] / this.tileUnit];
      if (ax >= ay && ax >= az) return [p[1] / this.tileUnit, p[2] / this.tileUnit];
      return [p[0] / this.tileUnit, p[2] / this.tileUnit];
    };
    const base = this.v.length + 1;
    for (const p of [a, b, c]) {
      this.v.push(p);
      this.vt.push(uv(p));
      this.vn.push(nOpt || [nx, ny, nz]);
    }
    this.f.push(`${base}/${base}/${base} ${base + 1}/${base + 1}/${base + 1} ${base + 2}/${base + 2}/${base + 2}`);
  }
  addQuad(a, b, c, d, nOpt) {
    this.addTri(a, b, c, nOpt);
    this.addTri(a, c, d, nOpt);
  }
  addTriUV(a, b, c, uvA, uvB, uvC, nOpt) {
    const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2];
    const vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
    let nx = uy * vz - uz * vy;
    let ny = uz * vx - ux * vz;
    let nz = ux * vy - uy * vx;
    const len = Math.hypot(nx, ny, nz) || 1;
    nx /= len; ny /= len; nz /= len;
    if (nOpt && nx * nOpt[0] + ny * nOpt[1] + nz * nOpt[2] < 0) {
      [b, c] = [c, b];
      [uvB, uvC] = [uvC, uvB];
      nx = -nx; ny = -ny; nz = -nz;
    }
    const base = this.v.length + 1;
    const pts = [a, b, c];
    const uvs = [uvA, uvB, uvC];
    for (let i = 0; i < 3; i++) {
      this.v.push(pts[i]);
      this.vt.push(uvs[i]);
      this.vn.push(nOpt || [nx, ny, nz]);
    }
    this.f.push(`${base}/${base}/${base} ${base + 1}/${base + 1}/${base + 1} ${base + 2}/${base + 2}/${base + 2}`);
  }
  addQuadUV(a, b, c, d, uvA, uvB, uvC, uvD, nOpt) {
    this.addTriUV(a, b, c, uvA, uvB, uvC, nOpt);
    this.addTriUV(a, c, d, uvA, uvC, uvD, nOpt);
  }
  addBox(cx, cy, cz, sx, sy, sz) {
    const x0 = cx - sx / 2, x1 = cx + sx / 2;
    const y0 = cy - sy / 2, y1 = cy + sy / 2;
    const z0 = cz - sz / 2, z1 = cz + sz / 2;
    this.addQuad([x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1], [0, 1, 0]);
    this.addQuad([x1, y0, z0], [x0, y0, z0], [x0, y0, z1], [x1, y0, z1], [0, -1, 0]);
    this.addQuad([x1, y1, z0], [x1, y0, z0], [x1, y0, z1], [x1, y1, z1], [1, 0, 0]);
    this.addQuad([x0, y0, z0], [x0, y1, z0], [x0, y1, z1], [x0, y0, z1], [-1, 0, 0]);
    this.addQuad([x0, y1, z1], [x1, y1, z1], [x1, y0, z1], [x0, y0, z1], [0, 0, 1]);
    this.addQuad([x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [0, 0, -1]);
  }
  addCylinder(a, b, radius, segs = 14) {
    const dx = b[0] - a[0], dy = b[1] - a[1], dz = b[2] - a[2];
    const len = Math.hypot(dx, dy, dz) || 1;
    const fx = dx / len, fy = dy / len, fz = dz / len;
    const ref = Math.abs(fz) < 0.9 ? [0, 0, 1] : [1, 0, 0];
    let ux = fy * ref[2] - fz * ref[1];
    let uy = fz * ref[0] - fx * ref[2];
    let uz = fx * ref[1] - fy * ref[0];
    const ul = Math.hypot(ux, uy, uz) || 1;
    ux /= ul; uy /= ul; uz /= ul;
    const vx = fy * uz - fz * uy;
    const vy = fz * ux - fx * uz;
    const vz = fx * uy - fy * ux;
    for (let i = 0; i < segs; i++) {
      const t0 = (i / segs) * Math.PI * 2;
      const t1 = ((i + 1) / segs) * Math.PI * 2;
      const c0 = Math.cos(t0), s0 = Math.sin(t0);
      const c1 = Math.cos(t1), s1 = Math.sin(t1);
      const n0 = [ux * c0 + vx * s0, uy * c0 + vy * s0, uz * c0 + vz * s0];
      const n1 = [ux * c1 + vx * s1, uy * c1 + vy * s1, uz * c1 + vz * s1];
      const p0a = [a[0] + n0[0] * radius, a[1] + n0[1] * radius, a[2] + n0[2] * radius];
      const p1a = [a[0] + n1[0] * radius, a[1] + n1[1] * radius, a[2] + n1[2] * radius];
      const p0b = [b[0] + n0[0] * radius, b[1] + n0[1] * radius, b[2] + n0[2] * radius];
      const p1b = [b[0] + n1[0] * radius, b[1] + n1[1] * radius, b[2] + n1[2] * radius];
      const nm = [(n0[0] + n1[0]) * 0.5, (n0[1] + n1[1]) * 0.5, (n0[2] + n1[2]) * 0.5];
      this.addQuad(p0a, p1a, p1b, p0b, nm);
    }
  }
  save(name) {
    const lines = ['# POOL CORE UE5 Asset'];
    for (const p of this.v) lines.push(`v ${p[0].toFixed(3)} ${p[1].toFixed(3)} ${p[2].toFixed(3)}`);
    for (const uv of this.vt) lines.push(`vt ${uv[0].toFixed(4)} ${uv[1].toFixed(4)}`);
    for (const n of this.vn) lines.push(`vn ${n[0].toFixed(4)} ${n[1].toFixed(4)} ${n[2].toFixed(4)}`);
    for (const face of this.f) lines.push(face.startsWith('usemtl ') ? face : `f ${face}`);
    fs.writeFileSync(path.join(meshDir, name), lines.join('\n') + '\n');
  }
}

// Extruded tiled arch wall centered at X=0, Y=0, base Z=0
function buildArchWall(file, width, depth, height, archW, springZ, segs = 36) {
  const b = new ObjBuilder(160);
  const hw = width / 2;
  const hd = depth / 2;
  const r = Math.min(archW / 2, hw - 10);

  // Left & right solid piers
  const pierW = hw - r;
  b.setMat('MatWorld');
  b.addBox(-hw + pierW / 2, 0, height / 2, pierW, depth, height);
  b.addBox(hw - pierW / 2, 0, height / 2, pierW, depth, height);

  // Spandrel & curved semicircular arch soffit (MatWorld on flat faces, MatCurve on arc-length soffit)
  const vArcTiles = Math.max(1, Math.round((Math.PI * r) / 20));
  const vArcMax = vArcTiles / 8;
  const vBase = springZ / 160;
  const u0 = -hd / 160;
  const u1 = hd / 160;
  for (let i = 0; i < segs; i++) {
    const a0 = Math.PI - (i / segs) * Math.PI;
    const a1 = Math.PI - ((i + 1) / segs) * Math.PI;
    const x0 = Math.cos(a0) * r;
    const z0 = springZ + Math.sin(a0) * r;
    const x1 = Math.cos(a1) * r;
    const z1 = springZ + Math.sin(a1) * r;
    b.setMat('MatWorld');
    // Front face (+Y)
    b.addQuad([x0, hd, z0], [x1, hd, z1], [x1, hd, height], [x0, hd, height], [0, 1, 0]);
    // Back face (-Y)
    b.addQuad([x1, -hd, z1], [x0, -hd, z0], [x0, -hd, height], [x1, -hd, height], [0, -1, 0]);
    // Top cap (+Z)
    b.addQuad([x0, hd, height], [x1, hd, height], [x1, -hd, height], [x0, -hd, height], [0, 0, 1]);
    // Inner curved soffit facing inward toward arch center
    const nx = -Math.cos((a0 + a1) * 0.5);
    const nz = -Math.sin((a0 + a1) * 0.5);
    const v0 = vBase + (i / segs) * vArcMax;
    const v1 = vBase + ((i + 1) / segs) * vArcMax;
    b.setMat('MatCurve');
    b.addQuadUV([x0, -hd, z0], [x1, -hd, z1], [x1, hd, z1], [x0, hd, z0], [u0, v0], [u0, v1], [u1, v1], [u1, v0], [nx, 0, nz]);
  }
  b.save(file);
}

// Unit 100x100x100 crisp architectural block (exact orthogonal normals -> seamless world-aligned tiles under any non-uniform scale!)
function buildBeveledBox() {
  const b = new ObjBuilder(160);
  b.addBox(0, 0, 0, 100, 100, 100);
  b.save('SM_BeveledBox.obj');
}

function buildAllMeshes() {
  buildArchWall('SM_ArchWall_Main.obj', 760, 90, 740, 580, 310, 36);
  buildArchWall('SM_ArchWall_Side.obj', 620, 90, 740, 340, 255, 28);
  buildArchWall('SM_ArchWall_Portal.obj', 440, 80, 740, 380, 260, 28);
  buildArchWall('SM_ArchWall_End.obj', 2120, 90, 740, 560, 310, 36);
  buildArchWall('SM_ArchWall_Basin.obj', 1260, 70, 680, 860, 280, 36);
  buildBeveledBox();

  // Overhanging bullnose coping rim
  const coping = new ObjBuilder(120);
  coping.addBox(0, 0, 0, 36, 100, 9);
  coping.save('SM_CopingRim.obj');

  // Aluminum skylight mullion grid (460 x 380 cm)
  const mul = new ObjBuilder(100);
  mul.addBox(0, -186, 0, 460, 10, 16);
  mul.addBox(0, 186, 0, 460, 10, 16);
  mul.addBox(-226, 0, 0, 10, 380, 16);
  mul.addBox(226, 0, 0, 10, 380, 16);
  mul.addBox(-76, 0, 0, 9, 380, 14);
  mul.addBox(76, 0, 0, 9, 380, 14);
  mul.addBox(0, 0, 0, 460, 9, 14);
  mul.save('SM_SkylightMullion.obj');

  // Tubular stainless steel pool ladder
  const lad = new ObjBuilder(100);
  for (const s of [-27, 27]) {
    lad.addCylinder([0, s, -120], [0, s, 68], 2.8, 12);
    lad.addCylinder([0, s, 68], [-38, s, 68], 2.8, 12);
    lad.addCylinder([-38, s, 68], [-38, s, 0], 2.8, 12);
    lad.addCylinder([-38, s, 0], [-38, s, 2], 6.5, 14);
  }
  for (let i = 0; i < 4; i++) {
    const z = -10 - i * 34;
    lad.addBox(3, 0, z, 8, 54, 3);
  }
  lad.save('SM_PoolLadder.obj');

  // Classic white plastic poolside chair
  const ch = new ObjBuilder(100);
  ch.addBox(0, 0, 44, 52, 50, 5);
  ch.addBox(-22, 0, 72, 5, 50, 56);
  for (const lx of [-21, 21]) {
    for (const ly of [-20, 20]) ch.addBox(lx, ly, 22, 5.5, 5.5, 44);
  }
  ch.addBox(0, -27, 63, 48, 6, 4);
  ch.addBox(0, 27, 63, 48, 6, 4);
  ch.save('SM_PoolChair.obj');

  // Industrial sluice valve wheel
  const wh = new ObjBuilder(100);
  const segs = 24;
  for (let i = 0; i < segs; i++) {
    const a0 = (i / segs) * Math.PI * 2;
    const a1 = ((i + 1) / segs) * Math.PI * 2;
    wh.addCylinder([Math.cos(a0) * 52, 0, Math.sin(a0) * 52], [Math.cos(a1) * 52, 0, Math.sin(a1) * 52], 4.5, 10);
  }
  wh.addCylinder([-52, 0, 0], [52, 0, 0], 3.2, 10);
  wh.addCylinder([0, 0, -52], [0, 0, 52], 3.2, 10);
  wh.addCylinder([0, -22, 0], [0, 6, 0], 4.0, 12);
  wh.save('SM_SluiceWheel.obj');

  // ---------- 8 New Iconic 6-Room Poolrooms Meshes ----------
  // Helper for rectangular slab with exact circular cutout (with exact corner vertices!)
  function buildRectWithHoleAngles(hx, hz, r, segs = 48) {
    const set = new Set();
    for (let i = 0; i < segs; i++) set.add((i / segs) * Math.PI * 2);
    const corners = [
      Math.atan2(hz, hx),
      Math.atan2(hz, -hx),
      Math.atan2(-hz, -hx) + Math.PI * 2,
      Math.atan2(-hz, hx) + Math.PI * 2
    ];
    for (const ca of corners) set.add(((ca % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2));
    return Array.from(set).sort((a, b) => a - b);
  }

  // 1. SM_TiledColumn.obj (radius 70, Z: 0..500, seamless 160cm cylindrical UVs)
  {
    const b = new ObjBuilder(160);
    const r = 70, h = 500, segs = 48;
    const uScale = 3.0; // 3 * 160 = 480 ~ circumference 439.8 -> crisp invisible seam!
    for (let i = 0; i < segs; i++) {
      const a0 = (i / segs) * Math.PI * 2;
      const a1 = ((i + 1) / segs) * Math.PI * 2;
      const c0 = Math.cos(a0), s0 = Math.sin(a0);
      const c1 = Math.cos(a1), s1 = Math.sin(a1);
      const u0 = (i / segs) * uScale, u1 = ((i + 1) / segs) * uScale;
      const n = [Math.cos((a0 + a1) * 0.5), Math.sin((a0 + a1) * 0.5), 0];
      b.addQuadUV(
        [c0 * r, s0 * r, 0], [c1 * r, s1 * r, 0], [c1 * r, s1 * r, h], [c0 * r, s0 * r, h],
        [u0, 0], [u1, 0], [u1, h / 160], [u0, h / 160], n
      );
      b.addTri([0, 0, h], [c0 * r, s0 * r, h], [c1 * r, s1 * r, h], [0, 0, 1]);
      b.addTri([0, 0, 0], [c1 * r, s1 * r, 0], [c0 * r, s0 * r, 0], [0, 0, -1]);
    }
    b.save('SM_TiledColumn.obj');
  }

  // 2. SM_CircularWindowWall.obj (1000 x 70 x 460, circular hole r=150 at (0, 230))
  {
    const b = new ObjBuilder(160);
    const hx = 500, hz = 230, hd = 35, r = 150, cz = 230;
    const angles = buildRectWithHoleAngles(hx, hz, r, 48);
    const outerPt = (a) => {
      const dx = Math.cos(a), dz = Math.sin(a);
      const tx = Math.abs(dx) > 1e-6 ? hx / Math.abs(dx) : 1e9;
      const tz = Math.abs(dz) > 1e-6 ? hz / Math.abs(dz) : 1e9;
      const t = Math.min(tx, tz);
      return [dx * t, cz + dz * t];
    };
    const uCirc = 6.0;
    for (let i = 0; i < angles.length; i++) {
      const a0 = angles[i];
      const a1 = i + 1 < angles.length ? angles[i + 1] : angles[0] + Math.PI * 2;
      const ix0 = Math.cos(a0) * r, iz0 = cz + Math.sin(a0) * r;
      const ix1 = Math.cos(a1) * r, iz1 = cz + Math.sin(a1) * r;
      const [ox0, oz0] = outerPt(a0);
      const [ox1, oz1] = outerPt(a1);
      // Front (+Y) and Back (-Y) faces
      b.setMat('MatWorld');
      b.addQuad([ix0, hd, iz0], [ox0, hd, oz0], [ox1, hd, oz1], [ix1, hd, iz1], [0, 1, 0]);
      b.addQuad([ix1, -hd, iz1], [ox1, -hd, oz1], [ox0, -hd, oz0], [ix0, -hd, iz0], [0, -1, 0]);
      // Curved inner window reveal facing inward toward hole center
      const u0 = (a0 / (Math.PI * 2)) * uCirc, u1 = (a1 / (Math.PI * 2)) * uCirc;
      const nIn = [-Math.cos((a0 + a1) * 0.5), 0, -Math.sin((a0 + a1) * 0.5)];
      b.setMat('MatCurve');
      b.addQuadUV(
        [ix0, -hd, iz0], [ix1, -hd, iz1], [ix1, hd, iz1], [ix0, hd, iz0],
        [u0, -hd / 160], [u1, -hd / 160], [u1, hd / 160], [u0, hd / 160], nIn
      );
      // Outer perimeter cap
      const omx = (ox0 + ox1) * 0.5, omz = (oz0 + oz1) * 0.5 - cz;
      const nOut = Math.abs(omx / hx) > Math.abs(omz / hz) ? [Math.sign(omx), 0, 0] : [0, 0, Math.sign(omz)];
      b.setMat('MatWorld');
      b.addQuad([ox0, hd, oz0], [ox0, -hd, oz0], [ox1, -hd, oz1], [ox1, hd, oz1], nOut);
    }
    b.save('SM_CircularWindowWall.obj');
  }

  // 3. SM_SpiralStaircase.obj (26 wedge steps, r_in=90, r_out=255, stepH=20 -> Z=520)
  {
    const b = new ObjBuilder(160);
    const steps = 26, rIn = 90, rOut = 255, stepH = 20.0, thick = 26.0;
    const startDeg = 195.0, deltaDeg = -12.7;
    for (let i = 0; i < steps; i++) {
      const a0 = ((startDeg + i * deltaDeg + 0.35) * Math.PI) / 180;
      const a1 = ((startDeg + (i + 1) * deltaDeg - 0.35) * Math.PI) / 180;
      const zTop = (i + 1) * stepH;
      const zBot = Math.max(0, zTop - thick);
      const c0 = Math.cos(a0), s0 = Math.sin(a0);
      const c1 = Math.cos(a1), s1 = Math.sin(a1);
      const p0i = [c0 * rIn, s0 * rIn], p0o = [c0 * rOut, s0 * rOut];
      const p1i = [c1 * rIn, s1 * rIn], p1o = [c1 * rOut, s1 * rOut];
      // Top tread
      b.addQuad([p0i[0], p0i[1], zTop], [p0o[0], p0o[1], zTop], [p1o[0], p1o[1], zTop], [p1i[0], p1i[1], zTop], [0, 0, 1]);
      // Bottom underside
      b.addQuad([p1i[0], p1i[1], zBot], [p1o[0], p1o[1], zBot], [p0o[0], p0o[1], zBot], [p0i[0], p0i[1], zBot], [0, 0, -1]);
      // Outer rim
      const am = (a0 + a1) * 0.5;
      b.addQuad([p0o[0], p0o[1], zBot], [p1o[0], p1o[1], zBot], [p1o[0], p1o[1], zTop], [p0o[0], p0o[1], zTop], [Math.cos(am), Math.sin(am), 0]);
      // Inner rim (buried inside central column)
      b.addQuad([p1i[0], p1i[1], zBot], [p0i[0], p0i[1], zBot], [p0i[0], p0i[1], zTop], [p1i[0], p1i[1], zTop], [-Math.cos(am), -Math.sin(am), 0]);
      // Front riser (a0) & back riser (a1)
      b.addQuad([p0i[0], p0i[1], zBot], [p0i[0], p0i[1], zTop], [p0o[0], p0o[1], zTop], [p0o[0], p0o[1], zBot], [-s0, c0, 0]);
      b.addQuad([p1o[0], p1o[1], zBot], [p1o[0], p1o[1], zTop], [p1i[0], p1i[1], zTop], [p1i[0], p1i[1], zBot], [s1, -c1, 0]);
    }
    b.save('SM_SpiralStaircase.obj');
  }

  // 4. SM_CeilingWell.obj (700 x 700 x 80 at Z=440..520, circular hole r=265)
  {
    const b = new ObjBuilder(160);
    const hx = 350, hy = 350, z0 = 440, z1 = 520, r = 265;
    const angles = buildRectWithHoleAngles(hx, hy, r, 48);
    const outerPt = (a) => {
      const dx = Math.cos(a), dy = Math.sin(a);
      const tx = Math.abs(dx) > 1e-6 ? hx / Math.abs(dx) : 1e9;
      const ty = Math.abs(dy) > 1e-6 ? hy / Math.abs(dy) : 1e9;
      const t = Math.min(tx, ty);
      return [dx * t, dy * t];
    };
    const uCirc = 10.0;
    for (let i = 0; i < angles.length; i++) {
      const a0 = angles[i];
      const a1 = i + 1 < angles.length ? angles[i + 1] : angles[0] + Math.PI * 2;
      const ix0 = Math.cos(a0) * r, iy0 = Math.sin(a0) * r;
      const ix1 = Math.cos(a1) * r, iy1 = Math.sin(a1) * r;
      const [ox0, oy0] = outerPt(a0);
      const [ox1, oy1] = outerPt(a1);
      // Top (+Z) and Bottom (-Z)
      b.setMat('MatWorld');
      b.addQuad([ix0, iy0, z1], [ox0, oy0, z1], [ox1, oy1, z1], [ix1, iy1, z1], [0, 0, 1]);
      b.addQuad([ix1, iy1, z0], [ox1, oy1, z0], [ox0, oy0, z0], [ix0, iy0, z0], [0, 0, -1]);
      // Curved inner well ring
      const u0 = (a0 / (Math.PI * 2)) * uCirc, u1 = (a1 / (Math.PI * 2)) * uCirc;
      const nIn = [-Math.cos((a0 + a1) * 0.5), -Math.sin((a0 + a1) * 0.5), 0];
      b.setMat('MatCurve');
      b.addQuadUV(
        [ix0, iy0, z0], [ix1, iy1, z0], [ix1, iy1, z1], [ix0, iy0, z1],
        [u0, 0], [u1, 0], [u1, (z1 - z0) / 160], [u0, (z1 - z0) / 160], nIn
      );
      // Outer edge cap
      const omx = (ox0 + ox1) * 0.5, omy = (oy0 + oy1) * 0.5;
      const nOut = Math.abs(omx / hx) > Math.abs(omy / hy) ? [Math.sign(omx), 0, 0] : [0, Math.sign(omy), 0];
      b.setMat('MatWorld');
      b.addQuad([ox0, oy0, z0], [ox1, oy1, z0], [ox1, oy1, z1], [ox0, oy0, z1], nOut);
    }
    b.save('SM_CeilingWell.obj');
  }

  // 5. SM_DarkArchWall.obj (600 x 70 x 440, archW=190, springZ=200, crown=295)
  buildArchWall('SM_DarkArchWall.obj', 600, 70, 440, 190, 200, 32);

  // 6. SM_BarrelTunnel.obj (X: 0..900, outer Y:-320..320 Z:0..380, inner vault spring Z=40 r=230 crown=270)
  {
    const b = new ObjBuilder(160);
    const len = 900, hyOut = 320, hOut = 380, zSpring = 40, r = 230, segs = 36;
    const u0 = 10 / 160;
    const u1 = (len + 10) / 160;
    const vBase = zSpring / 160;
    const vArcMax = Math.max(1, Math.round((Math.PI * r) / 20)) / 8;
    // Lower inner vertical walls (Z=0..40)
    b.setMat('MatWorld');
    b.addQuad([0, -r, 0], [len, -r, 0], [len, -r, zSpring], [0, -r, zSpring], [0, 1, 0]);
    b.addQuad([len, r, 0], [0, r, 0], [0, r, zSpring], [len, r, zSpring], [0, -1, 0]);
    // Outer shell (sides + roof)
    b.addQuad([0, -hyOut, 0], [len, -hyOut, 0], [len, -hyOut, hOut], [0, -hyOut, hOut], [0, -1, 0]);
    b.addQuad([len, hyOut, 0], [0, hyOut, 0], [0, hyOut, hOut], [len, hyOut, hOut], [0, 1, 0]);
    b.addQuad([0, -hyOut, hOut], [len, -hyOut, hOut], [len, hyOut, hOut], [0, hyOut, hOut], [0, 0, 1]);
    // Front & back lower side piers (Z=0..40)
    for (const [x, nx] of [[0, -1], [len, 1]]) {
      b.addQuad([x, -hyOut, 0], [x, -r, 0], [x, -r, zSpring], [x, -hyOut, zSpring], [nx, 0, 0]);
      b.addQuad([x, r, 0], [x, hyOut, 0], [x, hyOut, zSpring], [x, r, zSpring], [nx, 0, 0]);
      b.addQuad([x, -hyOut, zSpring], [x, -r, zSpring], [x, -r, hOut], [x, -hyOut, hOut], [nx, 0, 0]);
      b.addQuad([x, r, zSpring], [x, hyOut, zSpring], [x, hyOut, hOut], [x, r, hOut], [nx, 0, 0]);
    }
    for (let i = 0; i < segs; i++) {
      const a0 = Math.PI - (i / segs) * Math.PI;
      const a1 = Math.PI - ((i + 1) / segs) * Math.PI;
      const y0 = Math.cos(a0) * r, z0 = zSpring + Math.sin(a0) * r;
      const y1 = Math.cos(a1) * r, z1 = zSpring + Math.sin(a1) * r;
      const v0 = vBase + (i / segs) * vArcMax, v1 = vBase + ((i + 1) / segs) * vArcMax;
      const nIn = [0, -Math.cos((a0 + a1) * 0.5), -Math.sin((a0 + a1) * 0.5)];
      b.setMat('MatCurve');
      b.addQuadUV([0, y0, z0], [len, y0, z0], [len, y1, z1], [0, y1, z1], [u0, v0], [u1, v0], [u1, v1], [u0, v1], nIn);
      // Front & back curved spandrel fills up to roof Z=380
      b.setMat('MatWorld');
      b.addQuad([0, y0, z0], [0, y1, z1], [0, y1, hOut], [0, y0, hOut], [-1, 0, 0]);
      b.addQuad([len, y1, z1], [len, y0, z0], [len, y0, hOut], [len, y1, hOut], [1, 0, 0]);
    }
    b.save('SM_BarrelTunnel.obj');
  }

  // 7. SM_SlantedSkylightWall.obj (exact Room 4 span X:-1400..1400, base (Y=0, Z=140) -> ridge (Y=405, Z=740), 5 deep cutouts)
  {
    const b = new ObjBuilder(160);
    const xMin = -1400, xMax = 1400;
    const dyTot = 405, dzTot = 600, sLen = Math.hypot(dyTot, dzTot);
    const ty = dyTot / sLen, tz = dzTot / sLen;
    const thk = 75;
    const ny = tz, nz = -ty; // after UE5 OBJ Y-negate, d=thk face points inward & downward into Room 4
    const pt = (x, s, d) => [x, s * ty + d * ny, 140 + s * tz + d * nz];
    const addSlopeBox = (x0, x1, s0, s1) => {
      const u0 = (x0 + 700) / 160, u1 = (x1 + 700) / 160;
      const v0 = s0 / 160, v1 = s1 / 160;
      const w0 = 0, w1 = thk / 160;
      // Outer face (d=0), inner face (d=thk), plus 4 recessed edge caps with exact square 16x16cm UVs
      b.addQuadUV(pt(x0, s0, 0), pt(x1, s0, 0), pt(x1, s1, 0), pt(x0, s1, 0), [u0, v0], [u1, v0], [u1, v1], [u0, v1], [0, -ny, -nz]);
      b.addQuadUV(pt(x1, s0, thk), pt(x0, s0, thk), pt(x0, s1, thk), pt(x1, s1, thk), [u1, v0], [u0, v0], [u0, v1], [u1, v1], [0, ny, nz]);
      b.addQuadUV(pt(x0, s0, 0), pt(x0, s1, 0), pt(x0, s1, thk), pt(x0, s0, thk), [w0, v0], [w0, v1], [w1, v1], [w1, v0], [-1, 0, 0]);
      b.addQuadUV(pt(x1, s1, 0), pt(x1, s0, 0), pt(x1, s0, thk), pt(x1, s1, thk), [w0, v1], [w0, v0], [w1, v0], [w1, v1], [1, 0, 0]);
      b.addQuadUV(pt(x0, s0, thk), pt(x1, s0, thk), pt(x1, s0, 0), pt(x0, s0, 0), [u0, w1], [u1, w1], [u1, w0], [u0, w0], [0, -ty, -tz]);
      b.addQuadUV(pt(x0, s1, 0), pt(x1, s1, 0), pt(x1, s1, thk), pt(x0, s1, thk), [u0, w0], [u1, w0], [u1, w1], [u0, w1], [0, ty, tz]);
    };
    const sCut0 = 75, sCut1 = 415;
    addSlopeBox(xMin, xMax, 0, sCut0);       // bottom sill band
    addSlopeBox(xMin, xMax, sCut1, sLen);    // upper pitched roof band
    const centers = [-1015, -507.5, 0, 507.5, 1015];
    const hw = 150;
    let cursor = xMin;
    for (const cx of centers) {
      addSlopeBox(cursor, cx - hw, sCut0, sCut1);
      cursor = cx + hw;
    }
    addSlopeBox(cursor, xMax, sCut0, sCut1);
    b.save('SM_SlantedSkylightWall.obj');
  }

  // 8. SM_PlasterArchWindowWall.obj (1150 x 55 x 480, 2 tall arch windows at X=-220 and +220)
  {
    const b = new ObjBuilder(160);
    const hd = 27.5, h = 480, sillZ = 120, springZ = 305, r = 95, segs = 28;
    // Solid piers: [-575..-315], [-125..125], [315..575]
    b.setMat('MatWorld');
    b.addBox(-445, 0, h / 2, 260, hd * 2, h);
    b.addBox(0, 0, h / 2, 250, hd * 2, h);
    b.addBox(445, 0, h / 2, 260, hd * 2, h);
    const vArcMax = (Math.PI * r) / 160;
    for (const cx of [-220, 220]) {
      // Sill below window (Z=0..120)
      b.setMat('MatWorld');
      b.addBox(cx, 0, sillZ / 2, r * 2, hd * 2, sillZ);
      // Inner vertical jambs (Z=120..305)
      b.addQuad([cx - r, -hd, sillZ], [cx - r, hd, sillZ], [cx - r, hd, springZ], [cx - r, -hd, springZ], [1, 0, 0]);
      b.addQuad([cx + r, hd, sillZ], [cx + r, -hd, sillZ], [cx + r, -hd, springZ], [cx + r, hd, springZ], [-1, 0, 0]);
      // Curved arch spandrel & soffit (Z=305..480)
      for (let i = 0; i < segs; i++) {
        const a0 = Math.PI - (i / segs) * Math.PI;
        const a1 = Math.PI - ((i + 1) / segs) * Math.PI;
        const x0 = cx + Math.cos(a0) * r, z0 = springZ + Math.sin(a0) * r;
        const x1 = cx + Math.cos(a1) * r, z1 = springZ + Math.sin(a1) * r;
        b.setMat('MatWorld');
        b.addQuad([x0, hd, z0], [x1, hd, z1], [x1, hd, h], [x0, hd, h], [0, 1, 0]);
        b.addQuad([x1, -hd, z1], [x0, -hd, z0], [x0, -hd, h], [x1, -hd, h], [0, -1, 0]);
        b.addQuad([x0, hd, h], [x1, hd, h], [x1, -hd, h], [x0, -hd, h], [0, 0, 1]);
        const nIn = [-Math.cos((a0 + a1) * 0.5), 0, -Math.sin((a0 + a1) * 0.5)];
        const v0 = (i / segs) * vArcMax, v1 = ((i + 1) / segs) * vArcMax;
        b.setMat('MatCurve');
        b.addQuadUV([x0, -hd, z0], [x1, -hd, z1], [x1, hd, z1], [x0, hd, z0], [0, v0], [0, v1], [(hd * 2) / 160, v1], [(hd * 2) / 160, v0], nIn);
      }
    }
    b.save('SM_PlasterArchWindowWall.obj');
  }

  // 8b. SM_EchoDomeCeiling.obj (1400 x 1400 ceiling Z=760..800 + circular oculus drum r=260 Z=760..940 for Room 7)
  {
    const b = new ObjBuilder(160);
    const hx = 700, hy = 700, z0 = 760, z1 = 800, zDrum = 940, r = 260;
    const angles = buildRectWithHoleAngles(hx, hy, r, 48);
    const outerPt = (a) => {
      const dx = Math.cos(a), dy = Math.sin(a);
      const tx = Math.abs(dx) > 1e-6 ? hx / Math.abs(dx) : 1e9;
      const ty = Math.abs(dy) > 1e-6 ? hy / Math.abs(dy) : 1e9;
      const t = Math.min(tx, ty);
      return [dx * t, dy * t];
    };
    const uCircTiles = Math.max(1, Math.round((2 * Math.PI * r) / 20));
    const uCirc = uCircTiles / 8;
    const v0 = z0 / 160;
    const v1 = zDrum / 160;
    for (let i = 0; i < angles.length; i++) {
      const a0 = angles[i];
      const a1 = i + 1 < angles.length ? angles[i + 1] : angles[0] + Math.PI * 2;
      const ix0 = Math.cos(a0) * r, iy0 = Math.sin(a0) * r;
      const ix1 = Math.cos(a1) * r, iy1 = Math.sin(a1) * r;
      const [ox0, oy0] = outerPt(a0);
      const [ox1, oy1] = outerPt(a1);
      // Top (+Z) and Bottom (-Z) flat ceiling slab
      b.setMat('MatWorld');
      b.addQuad([ix0, iy0, z1], [ox0, oy0, z1], [ox1, oy1, z1], [ix1, iy1, z1], [0, 0, 1]);
      b.addQuad([ix1, iy1, z0], [ox1, oy1, z0], [ox0, oy0, z0], [ix0, iy0, z0], [0, 0, -1]);
      // Curved inner oculus drum rising from Z=760 to Z=940 (integer tile circumference!)
      const u0 = (a0 / (Math.PI * 2)) * uCirc, u1 = (a1 / (Math.PI * 2)) * uCirc;
      const nIn = [-Math.cos((a0 + a1) * 0.5), -Math.sin((a0 + a1) * 0.5), 0];
      b.setMat('MatCurve');
      b.addQuadUV(
        [ix0, iy0, z0], [ix1, iy1, z0], [ix1, iy1, zDrum], [ix0, iy0, zDrum],
        [u0, v0], [u1, v0], [u1, v1], [u0, v1], nIn
      );
      // Outer drum rim & top lip so looking up from inside shows clean thickness
      const oxD0 = Math.cos(a0) * (r + 36), oyD0 = Math.sin(a0) * (r + 36);
      const oxD1 = Math.cos(a1) * (r + 36), oyD1 = Math.sin(a1) * (r + 36);
      const nOutD = [Math.cos((a0 + a1) * 0.5), Math.sin((a0 + a1) * 0.5), 0];
      b.setMat('MatWorld');
      b.addQuad([ix0, iy0, zDrum], [oxD0, oyD0, zDrum], [oxD1, oyD1, zDrum], [ix1, iy1, zDrum], [0, 0, 1]);
      b.addQuad([oxD0, oyD0, z1], [oxD1, oyD1, z1], [oxD1, oyD1, zDrum], [oxD0, oyD0, zDrum], nOutD);
      // Outer ceiling slab perimeter cap
      const omx = (ox0 + ox1) * 0.5, omy = (oy0 + oy1) * 0.5;
      const nOut = Math.abs(omx / hx) > Math.abs(omy / hy) ? [Math.sign(omx), 0, 0] : [0, Math.sign(omy), 0];
      b.addQuad([ox0, oy0, z0], [ox1, oy1, z0], [ox1, oy1, z1], [ox0, oy0, z1], nOut);
    }
    b.save('SM_EchoDomeCeiling.obj');
  }

  // 9. SM_CloudSeaDeck.obj (80x80 single-sided 3D undulating cumulus cloud sea, cutout over Room 6)
  {
    const b = new ObjBuilder(2400);
    const N = 80;
    const half = 16000;
    const cell = (half * 2) / N;
    const cloudH = (x, y) => {
      const s = 0.00052;
      const w1 = Math.sin(x * s * 1.13 + y * s * 0.41 + 0.7) * Math.cos(y * s * 1.27 - x * s * 0.31 + 1.9);
      const w2 = Math.sin(x * s * 2.31 - y * s * 1.67 + 2.4) * 0.48;
      const w3 = Math.cos(x * s * 3.73 + y * s * 2.89 - 0.5) * 0.24;
      const w4 = Math.sin(x * s * 0.47 + 0.3) * Math.sin(y * s * 0.53 + 1.1) * 0.55;
      const raw = w1 * 0.95 + w2 + w3 + w4;
      // Soft pillowy cumulus peaks, rounded valleys
      const billow = Math.tanh(raw * 0.95) * 0.5 + 0.5;
      const edge = Math.max(0, Math.min(1, (Math.hypot(x, y) - 12500) / 3500));
      const zBase = 345 + Math.pow(billow, 0.78) * 165;
      return zBase * (1 - edge * 0.25) + 410 * (edge * 0.25);
    };
    const cloudN = (x, y) => {
      const eps = 120;
      const dx = (cloudH(x + eps, y) - cloudH(x - eps, y)) / (2 * eps);
      const dy = (cloudH(x, y + eps) - cloudH(x, y - eps)) / (2 * eps);
      // Soften slope so clouds read silky & puffy rather than creased
      const nx = -dx * 0.75, ny = -dy * 0.75, nz = 1.0;
      const l = Math.hypot(nx, ny, nz) || 1;
      return [nx / l, ny / l, nz / l];
    };
    for (let j = 0; j < N; j++) {
      const y0 = -half + j * cell;
      const y1 = y0 + cell;
      const yc = (y0 + y1) * 0.5;
      for (let i = 0; i < N; i++) {
        const x0 = -half + i * cell;
        const x1 = x0 + cell;
        const xc = (x0 + x1) * 0.5;
        // Cut out Room 6 footprint (-1150..550, -1150..550) so clouds never intersect terrace/pool
        if (xc > -1150 && xc < 550 && yc > -1150 && yc < 550) continue;
        const p00 = [x0, y0, cloudH(x0, y0)];
        const p10 = [x1, y0, cloudH(x1, y0)];
        const p11 = [x1, y1, cloudH(x1, y1)];
        const p01 = [x0, y1, cloudH(x0, y1)];
        const nm = cloudN(xc, yc);
        b.addQuadUV(
          p00, p10, p11, p01,
          [x0 / 4000, y0 / 4000], [x1 / 4000, y0 / 4000],
          [x1 / 4000, y1 / 4000], [x0 / 4000, y1 / 4000],
          nm
        );
      }
    }
    b.save('SM_CloudSeaDeck.obj');
  }

  // 10. SM_CloudBillow.obj (7 overlapping flattened organic cumulus domes ~750x650x220cm)
  {
    const b = new ObjBuilder(600);
    const lobes = [
      [0, 0, 10, 260, 220, 145],
      [-190, -80, -10, 200, 175, 115],
      [200, -50, -5, 210, 180, 120],
      [-110, 150, -15, 185, 165, 108],
      [130, 145, -12, 195, 160, 112],
      [-20, -180, -20, 175, 150, 102],
      [60, -10, 65, 165, 140, 110],
    ];
    const rings = 9, segs = 18;
    for (const [cx, cy, cz, rx, ry, rz] of lobes) {
      for (let r = 0; r < rings; r++) {
        // Upper hemisphere plus soft rounded shoulder (phi from -0.20*pi to +0.5*pi)
        const p0 = (-0.18 + (r / rings) * 0.68) * Math.PI;
        const p1 = (-0.18 + ((r + 1) / rings) * 0.68) * Math.PI;
        const cp0 = Math.cos(p0), sp0 = Math.sin(p0);
        const cp1 = Math.cos(p1), sp1 = Math.sin(p1);
        for (let s = 0; s < segs; s++) {
          const t0 = (s / segs) * Math.PI * 2;
          const t1 = ((s + 1) / segs) * Math.PI * 2;
          const ct0 = Math.cos(t0), st0 = Math.sin(t0);
          const ct1 = Math.cos(t1), st1 = Math.sin(t1);
          const v00 = [cx + ct0 * cp0 * rx, cy + st0 * cp0 * ry, cz + sp0 * rz];
          const v10 = [cx + ct1 * cp0 * rx, cy + st1 * cp0 * ry, cz + sp0 * rz];
          const v11 = [cx + ct1 * cp1 * rx, cy + st1 * cp1 * ry, cz + sp1 * rz];
          const v01 = [cx + ct0 * cp1 * rx, cy + st0 * cp1 * ry, cz + sp1 * rz];
          const pm = (p0 + p1) * 0.5, tm = (t0 + t1) * 0.5;
          const nx = Math.cos(tm) * Math.cos(pm) * 0.65;
          const ny = Math.sin(tm) * Math.cos(pm) * 0.65;
          const nz = Math.max(0.35, Math.sin(pm) + 0.35);
          const nl = Math.hypot(nx, ny, nz) || 1;
          b.addQuadUV(
            v00, v10, v11, v01,
            [s / segs, r / rings], [(s + 1) / segs, r / rings],
            [(s + 1) / segs, (r + 1) / rings], [s / segs, (r + 1) / rings],
            [nx / nl, ny / nl, nz / nl]
          );
        }
      }
    }
    b.save('SM_CloudBillow.obj');
  }

  console.log('Generated 21 UE5 StaticMesh .obj assets');
}

// ---------------- 5. 48kHz Stereo WAV Writer + Tiled Poolroom Reverb ----------------
function writeStereoWav(filePath, lBuf, rBuf, sr = 48000) {
  const frames = lBuf.length;
  // Soft limiter to prevent clipping while keeping lively dynamics
  let peak = 0;
  for (let i = 0; i < frames; i++) {
    const a = Math.abs(lBuf[i]);
    const b = Math.abs(rBuf[i]);
    if (a > peak) peak = a;
    if (b > peak) peak = b;
  }
  const gain = peak > 0.92 ? 0.92 / peak : 1.0;

  const dataSize = frames * 4;
  const wav = Buffer.alloc(44 + dataSize);
  wav.write('RIFF', 0);
  wav.writeUInt32LE(36 + dataSize, 4);
  wav.write('WAVE', 8);
  wav.write('fmt ', 12);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20); // PCM
  wav.writeUInt16LE(2, 22); // stereo
  wav.writeUInt32LE(sr, 24);
  wav.writeUInt32LE(sr * 4, 28);
  wav.writeUInt16LE(4, 32);
  wav.writeUInt16LE(16, 34);
  wav.write('data', 36);
  wav.writeUInt32LE(dataSize, 40);
  for (let i = 0; i < frames; i++) {
    const l = Math.max(-1, Math.min(1, lBuf[i] * gain));
    const r = Math.max(-1, Math.min(1, rBuf[i] * gain));
    wav.writeInt16LE(Math.round(l * 32767), 44 + i * 4);
    wav.writeInt16LE(Math.round(r * 32767), 46 + i * 4);
  }
  fs.writeFileSync(filePath, wav);
}

// ---------------- Upgraded Physically-Modeled Natatorium Acoustics & Liquid Foley DSP ----------------

// RBJ Biquad filter factory (supports lowpass, highpass, bandpass, peaking, lowshelf, highshelf)
function makeBiquad(sr, type, freq, q = 0.707, gainDb = 0) {
  const f = Math.max(10, Math.min(freq, sr * 0.46));
  const w0 = (2 * Math.PI * f) / sr;
  const cosw = Math.cos(w0);
  const sinw = Math.sin(w0);
  const alpha = sinw / (2 * Math.max(0.1, q));
  const A = Math.pow(10, gainDb / 40);
  let b0 = 1, b1 = 0, b2 = 0, a0 = 1, a1 = 0, a2 = 0;

  if (type === 'lowpass') {
    b0 = (1 - cosw) * 0.5;
    b1 = 1 - cosw;
    b2 = (1 - cosw) * 0.5;
    a0 = 1 + alpha;
    a1 = -2 * cosw;
    a2 = 1 - alpha;
  } else if (type === 'highpass') {
    b0 = (1 + cosw) * 0.5;
    b1 = -(1 + cosw);
    b2 = (1 + cosw) * 0.5;
    a0 = 1 + alpha;
    a1 = -2 * cosw;
    a2 = 1 - alpha;
  } else if (type === 'bandpass') {
    b0 = alpha;
    b1 = 0;
    b2 = -alpha;
    a0 = 1 + alpha;
    a1 = -2 * cosw;
    a2 = 1 - alpha;
  } else if (type === 'peaking') {
    b0 = 1 + alpha * A;
    b1 = -2 * cosw;
    b2 = 1 - alpha * A;
    a0 = 1 + alpha / A;
    a1 = -2 * cosw;
    a2 = 1 - alpha / A;
  } else if (type === 'lowshelf') {
    const sqA = Math.sqrt(A);
    const twoSqAa = 2 * sqA * alpha;
    b0 = A * ((A + 1) - (A - 1) * cosw + twoSqAa);
    b1 = 2 * A * ((A - 1) - (A + 1) * cosw);
    b2 = A * ((A + 1) - (A - 1) * cosw - twoSqAa);
    a0 = (A + 1) + (A - 1) * cosw + twoSqAa;
    a1 = -2 * ((A - 1) + (A + 1) * cosw);
    a2 = (A + 1) + (A - 1) * cosw - twoSqAa;
  } else if (type === 'highshelf') {
    const sqA = Math.sqrt(A);
    const twoSqAa = 2 * sqA * alpha;
    b0 = A * ((A + 1) + (A - 1) * cosw + twoSqAa);
    b1 = -2 * A * ((A - 1) + (A + 1) * cosw);
    b2 = A * ((A + 1) + (A - 1) * cosw - twoSqAa);
    a0 = (A + 1) - (A - 1) * cosw + twoSqAa;
    a1 = 2 * ((A - 1) - (A + 1) * cosw);
    a2 = (A + 1) - (A - 1) * cosw - twoSqAa;
  }

  const nb0 = b0 / a0, nb1 = b1 / a0, nb2 = b2 / a0;
  const na1 = a1 / a0, na2 = a2 / a0;
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
  return (x) => {
    const y = nb0 * x + nb1 * x1 + nb2 * x2 - na1 * y1 - na2 * y2;
    x2 = x1; x1 = x;
    y2 = y1; y1 = y;
    return y;
  };
}

// 8-channel modulated Walsh-Hadamard FDN natatorium reverb
// 16 stereo image-source early reflections -> 2 cascaded allpass diffusers -> 8 prime modulated damped FDN lines
function applyNatatoriumReverb(dryL, dryR, sr = 48000, opts = {}) {
  const {
    wet = 0.25,
    rt60 = 0.65,
    erWet = 0.50,
    hfDampHz = 4600,
    preDelayMs = 3.0,
    padTailSec = 0.0,
    wrapLoop = false
  } = opts;

  const baseFrames = dryL.length;
  const padFrames = wrapLoop ? 0 : Math.floor(padTailSec * sr);
  const frames = baseFrames + padFrames;
  const inL = new Float32Array(frames);
  const inR = new Float32Array(frames);
  inL.set(dryL);
  inR.set(dryR);

  // 16 image-source early reflections with natural ITD (0.20..0.55 ms) & progressive ceramic absorption
  const erTaps = [
    { ms: 7.3, itd: 0.28, gL: 0.20, gR: 0.14, fc: 7800 },
    { ms: 10.9, itd: -0.34, gL: 0.13, gR: 0.19, fc: 7200 },
    { ms: 14.2, itd: 0.41, gL: 0.16, gR: 0.11, fc: 6800 },
    { ms: 17.8, itd: -0.25, gL: 0.11, gR: 0.16, fc: 6400 },
    { ms: 21.4, itd: 0.37, gL: 0.14, gR: 0.10, fc: 6000 },
    { ms: 25.1, itd: -0.46, gL: 0.09, gR: 0.13, fc: 5600 },
    { ms: 28.9, itd: 0.22, gL: 0.12, gR: 0.09, fc: 5300 },
    { ms: 32.7, itd: -0.31, gL: 0.08, gR: 0.11, fc: 5000 },
    { ms: 36.8, itd: 0.49, gL: 0.10, gR: 0.07, fc: 4700 },
    { ms: 40.5, itd: -0.39, gL: 0.07, gR: 0.09, fc: 4400 },
    { ms: 44.3, itd: 0.32, gL: 0.08, gR: 0.06, fc: 4100 },
    { ms: 48.2, itd: -0.52, gL: 0.06, gR: 0.08, fc: 3900 },
    { ms: 52.0, itd: 0.27, gL: 0.07, gR: 0.05, fc: 3700 },
    { ms: 56.1, itd: -0.44, gL: 0.05, gR: 0.06, fc: 3500 },
    { ms: 60.2, itd: 0.35, gL: 0.06, gR: 0.04, fc: 3300 },
    { ms: 64.0, itd: -0.29, gL: 0.04, gR: 0.05, fc: 3100 }
  ];

  const makeAllpass = (ms, g) => {
    const len = Math.max(8, Math.floor(ms * 0.001 * sr));
    const buf = new Float32Array(len);
    let idx = 0;
    return (x) => {
      const d = buf[idx];
      const y = -g * x + d;
      buf[idx] = x + g * y;
      idx = (idx + 1) % len;
      return y;
    };
  };

  // Pre-delay + early reflections + 2 cascaded input allpass diffusers
  const preLen = Math.max(1, Math.floor(preDelayMs * 0.001 * sr));
  const erMaxBuf = Math.ceil(0.080 * sr) + 64;
  const erRingL = new Float32Array(erMaxBuf);
  const erRingR = new Float32Array(erMaxBuf);
  const erFiltersL = erTaps.map(t => makeLowpass(sr, t.fc));
  const erFiltersR = erTaps.map(t => makeLowpass(sr, t.fc * 0.96));
  const erDelL = erTaps.map(t => Math.max(1, Math.floor((t.ms + Math.max(0, t.itd)) * 0.001 * sr)));
  const erDelR = erTaps.map(t => Math.max(1, Math.floor((t.ms + Math.max(0, -t.itd)) * 0.001 * sr)));
  let erWrite = 0;

  const apL = [makeAllpass(4.7, 0.52), makeAllpass(11.3, 0.52)];
  const apR = [makeAllpass(5.1, 0.52), makeAllpass(12.1, 0.52)];

  // 8 mutually prime FDN delay lines with subtle uncorrelated LFO modulation (±0.22 ms)
  const fdnMs = [23.1, 29.7, 37.3, 44.9, 53.1, 61.7, 71.9, 83.3];
  const lfoRates = [0.17, 0.21, 0.24, 0.28, 0.31, 0.34, 0.38, 0.41];
  const modSamples = 0.00022 * sr;
  const fdnBaseDel = fdnMs.map(ms => ms * 0.001 * sr);
  const fdnCap = fdnBaseDel.map(d => Math.ceil(d + modSamples + 8));
  const fdnBufs = fdnCap.map(c => new Float32Array(c));
  const fdnIdx = new Int32Array(8);
  const fdnLp = new Float32Array(8);
  const lpAlpha = 1.0 - Math.exp((-2.0 * Math.PI * Math.min(hfDampHz, sr * 0.42)) / sr);
  const fdnG = fdnMs.map(ms => Math.min(0.96, Math.pow(10, (-3.0 * (ms * 0.001)) / Math.max(0.12, rt60))));
  const invSqrt8 = 1.0 / Math.sqrt(8.0);
  const v = new Float32Array(8);
  const m = new Float32Array(8);

  const hpWetL = makeHighpass(sr, 95);
  const hpWetR = makeHighpass(sr, 95);
  const outL = new Float32Array(frames);
  const outR = new Float32Array(frames);

  const passes = wrapLoop ? 2 : 1;
  for (let pass = 0; pass < passes; pass++) {
    const isFinalPass = pass === passes - 1;
    for (let i = 0; i < frames; i++) {
      const sL = inL[i];
      const sR = inR[i];
      erRingL[erWrite] = sL;
      erRingR[erWrite] = sR;

      let earlyL = 0, earlyR = 0;
      for (let t = 0; t < erTaps.length; t++) {
        const tap = erTaps[t];
        const iL = (erWrite - erDelL[t] + erMaxBuf) % erMaxBuf;
        const iR = (erWrite - erDelR[t] + erMaxBuf) % erMaxBuf;
        earlyL += erFiltersL[t](erRingL[iL]) * tap.gL;
        earlyR += erFiltersR[t](erRingR[iR]) * tap.gR;
      }

      const pdIdx = (erWrite - preLen + erMaxBuf) % erMaxBuf;
      let diffL = erRingL[pdIdx] + earlyL * 0.35;
      let diffR = erRingR[pdIdx] + earlyR * 0.35;
      diffL = apL[1](apL[0](diffL));
      diffR = apR[1](apR[0](diffR));
      erWrite = (erWrite + 1) % erMaxBuf;

      // Read 8 modulated FDN delay lines (linear interpolation)
      const timeSec = (pass * frames + i) / sr;
      for (let c = 0; c < 8; c++) {
        const cap = fdnCap[c];
        const d = fdnBaseDel[c] + Math.sin(2 * Math.PI * lfoRates[c] * timeSec + c * 1.1) * modSamples;
        let rPos = fdnIdx[c] - d;
        while (rPos < 0) rPos += cap;
        const r0 = Math.floor(rPos) % cap;
        const r1 = (r0 + 1) % cap;
        const frac = rPos - Math.floor(rPos);
        const raw = fdnBufs[c][r0] * (1 - frac) + fdnBufs[c][r1] * frac;
        fdnLp[c] += (raw - fdnLp[c]) * lpAlpha;
        v[c] = fdnLp[c] * fdnG[c];
      }

      // Lossless orthogonal 8x8 Walsh-Hadamard transform (FWHT)
      m[0] = v[0]; m[1] = v[1]; m[2] = v[2]; m[3] = v[3];
      m[4] = v[4]; m[5] = v[5]; m[6] = v[6]; m[7] = v[7];
      for (let h = 1; h < 8; h <<= 1) {
        for (let a = 0; a < 8; a += h << 1) {
          for (let b = a; b < a + h; b++) {
            const x = m[b], y = m[b + h];
            m[b] = x + y;
            m[b + h] = x - y;
          }
        }
      }
      for (let c = 0; c < 8; c++) {
        const inject = (c & 1) === 0 ? diffL : diffR;
        fdnBufs[c][fdnIdx[c]] = inject * 0.42 + m[c] * invSqrt8;
        fdnIdx[c] = (fdnIdx[c] + 1) % fdnCap[c];
      }

      if (isFinalPass) {
        // Decorrelated stereo tap sums (+ - + - + - + - / + + - - + + - -)
        const lateL = (v[0] - v[1] + v[2] - v[3] + v[4] - v[5] + v[6] - v[7]) * 0.24;
        const lateR = (v[0] + v[1] - v[2] - v[3] + v[4] + v[5] - v[6] - v[7]) * 0.24;
        const rawWetL = hpWetL(lateL + earlyL * erWet);
        const rawWetR = hpWetR(lateR + earlyR * erWet);
        outL[i] = sL + rawWetL * wet;
        outR[i] = sR + rawWetR * wet;
      }
    }
  }

  if (!wrapLoop) {
    const fade = Math.min(frames, Math.floor(sr * 0.025));
    for (let i = 0; i < fade; i++) {
      const k = i / fade;
      outL[frames - 1 - i] *= k;
      outR[frames - 1 - i] *= k;
    }
  }
  return [outL, outR];
}

// Seamless loop finalizer: DC removal -> wrap-safe 22 Hz HPF -> normalize -> circular zero-crossing rotation
function finalizeSeamlessLoop(lBuf, rBuf, sr = 48000, targetPeak = 0.50) {
  const frames = lBuf.length;

  // 1) Remove DC mean
  let meanL = 0, meanR = 0;
  for (let i = 0; i < frames; i++) {
    meanL += lBuf[i];
    meanR += rBuf[i];
  }
  meanL /= frames;
  meanR /= frames;
  for (let i = 0; i < frames; i++) {
    lBuf[i] -= meanL;
    rBuf[i] -= meanR;
  }

  // 2) Gentle wrap-safe 2-pass 22 Hz HPF
  const hpCoef = Math.exp((-2.0 * Math.PI * 22.0) / sr);
  let x1L = 0, y1L = 0, x1R = 0, y1R = 0;
  for (let p = 0; p < 2; p++) {
    for (let i = 0; i < frames; i++) {
      const xl = lBuf[i], xr = rBuf[i];
      y1L = hpCoef * (y1L + xl - x1L); x1L = xl;
      y1R = hpCoef * (y1R + xr - x1R); x1R = xr;
      if (p === 1) {
        lBuf[i] = y1L;
        rBuf[i] = y1R;
      }
    }
  }

  // 3) Normalize to targetPeak
  normalizeToPeak(lBuf, rBuf, targetPeak);

  // 4) Find optimal zero-crossing seam inside a 1-second search window and circularly rotate both channels
  const searchLen = Math.min(frames, sr);
  let bestIdx = 0;
  let bestScore = Infinity;
  for (let i = 0; i < searchLen; i++) {
    const prev = (i + frames - 1) % frames;
    const score = Math.abs(lBuf[i]) + Math.abs(rBuf[i]) + Math.abs(lBuf[prev]) + Math.abs(rBuf[prev]);
    if (score < bestScore) {
      bestScore = score;
      bestIdx = i;
    }
  }

  if (bestIdx > 0) {
    const rotL = new Float32Array(frames);
    const rotR = new Float32Array(frames);
    for (let i = 0; i < frames; i++) {
      const src = (i + bestIdx) % frames;
      rotL[i] = lBuf[src];
      rotR[i] = rBuf[src];
    }
    lBuf.set(rotL);
    rBuf.set(rotR);
  }

  // Tiny 48-sample endpoint guard blend to guarantee |int16| < 20 at exact seam
  const g = Math.min(48, Math.floor(frames / 8));
  for (let i = 0; i < g; i++) {
    const k = i / g;
    lBuf[i] *= k;
    rBuf[i] *= k;
    lBuf[frames - 1 - i] *= k;
    rBuf[frames - 1 - i] *= k;
  }
}

// Paul Kellet pink-noise generator (warm, natural energy slope, zero harsh white-noise hiss)
function makePinkNoise(rand) {
  let b0 = 0, b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0;
  return () => {
    const white = rand() * 2 - 1;
    b0 = 0.99886 * b0 + white * 0.0555179;
    b1 = 0.99332 * b1 + white * 0.0750759;
    b2 = 0.96900 * b2 + white * 0.1538520;
    b3 = 0.86650 * b3 + white * 0.3104856;
    b4 = 0.55000 * b4 + white * 0.5329522;
    b5 = -0.7616 * b5 - white * 0.0168980;
    const pink = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + white * 0.5362) * 0.14;
    b6 = white * 0.115926;
    return pink;
  };
}

// 1-pole low-pass and high-pass helpers
function makeLowpass(sr, cutoffHz) {
  const a = 1.0 - Math.exp((-2.0 * Math.PI * Math.min(cutoffHz, sr * 0.44)) / sr);
  let y = 0;
  return (x) => {
    y += (x - y) * a;
    return y;
  };
}

function makeHighpass(sr, cutoffHz) {
  const c = Math.exp((-2.0 * Math.PI * Math.min(cutoffHz, sr * 0.44)) / sr);
  let x1 = 0, y1 = 0;
  return (x) => {
    y1 = c * (y1 + x - x1);
    x1 = x;
    return y1;
  };
}

// Simple 2-pole state-variable bandpass helper
function makeBandpass(sr) {
  let ic1 = 0, ic2 = 0;
  return (x, freq, q) => {
    const g = Math.tan(Math.PI * Math.min(Math.max(20, freq), sr * 0.42) / sr);
    const k = 1.0 / Math.max(0.4, q);
    const a1 = 1.0 / (1.0 + g * (g + k));
    const a2 = g * a1;
    const a3 = g * a2;
    const v3 = x - ic2;
    const v1 = a1 * ic1 + a2 * v3;
    const v2 = ic2 + a2 * ic1 + a3 * v3;
    ic1 = 2 * v1 - ic1;
    ic2 = 2 * v2 - ic2;
    return v1;
  };
}

// Physically-damped Minnaert bubble (van den Doel 2005)
function addRealBubble(lBuf, rBuf, sr, startSec, f0, amp, pan, xi = 0.11, wrap = false) {
  const frames = lBuf.length;
  const start = Math.floor(startSec * sr);
  const d = Math.max(32, Math.min(4800, 0.13 * f0 + 0.0072 * Math.pow(f0, 1.5)));
  const durSec = Math.min(0.18, 6.2 / d);
  const len = Math.max(24, Math.floor(durSec * sr));
  const gl = Math.cos((Math.max(-1, Math.min(1, pan)) + 1) * Math.PI * 0.25);
  const gr = Math.sin((Math.max(-1, Math.min(1, pan)) + 1) * Math.PI * 0.25);
  let phase = 0;
  for (let k = 0; k < len; k++) {
    let idx = start + k;
    if (wrap) {
      idx = ((idx % frames) + frames) % frames;
    } else if (idx < 0 || idx >= frames) {
      break;
    }
    const lt = k / sr;
    const f = Math.min(sr * 0.42, f0 * (1.0 + xi * d * lt));
    phase += (2 * Math.PI * f) / sr;
    const env = Math.min(1.0, lt / 0.0008) * Math.exp(-d * lt);
    const sig = Math.sin(phase) * env * amp;
    lBuf[idx] += sig * gl;
    rBuf[idx] += sig * gr;
  }
}

// Authentic 2-stage water droplet impact: crisp surface meniscus click + short upward-gliding Minnaert cavity
function addDropletImpact(lBuf, rBuf, sr, rand, startSec, f0, amp, pan, wrap = false) {
  const frames = lBuf.length;
  const start = Math.floor(startSec * sr);
  const gl = Math.cos((Math.max(-1, Math.min(1, pan)) + 1) * Math.PI * 0.25);
  const gr = Math.sin((Math.max(-1, Math.min(1, pan)) + 1) * Math.PI * 0.25);

  // Stage A: 1.5 ms crisp surface meniscus impact impulse (2.8..7.5 kHz)
  const clickLen = Math.max(12, Math.floor(0.0018 * sr));
  const clickFc = 2800 + rand() * 4700;
  const bpClick = makeBandpass(sr);
  for (let k = 0; k < clickLen; k++) {
    let idx = start + k;
    if (wrap) {
      idx = ((idx % frames) + frames) % frames;
    } else if (idx < 0 || idx >= frames) {
      break;
    }
    const lt = k / sr;
    const env = Math.min(1.0, lt / 0.00025) * Math.exp(-lt * 2200);
    const sig = bpClick((rand() * 2 - 1), clickFc, 1.4) * env * amp * 0.28;
    lBuf[idx] += sig * gl;
    rBuf[idx] += sig * gr;
  }

  // Stage B: 1.8 ms later -> short damped Minnaert cavity resonance
  const xi = 0.22 + rand() * 0.10;
  addRealBubble(lBuf, rBuf, sr, startSec + 0.0018, f0, amp, pan, xi, wrap);
}

// Short turbulent water-sheet burst with irregular chaotic multi-rate fluid-chatter envelope
function addGranularWaterJet(lBuf, rBuf, sr, rand, startSec, durSec, fLow, fHigh, amp, pan, wrap = false) {
  const frames = lBuf.length;
  const start = Math.floor(startSec * sr);
  const len = Math.max(48, Math.floor(durSec * sr));
  const gl = Math.cos((Math.max(-1, Math.min(1, pan)) + 1) * Math.PI * 0.25);
  const gr = Math.sin((Math.max(-1, Math.min(1, pan)) + 1) * Math.PI * 0.25);
  const pink = makePinkNoise(rand);
  const bp1 = makeBandpass(sr);
  const bp2 = makeBandpass(sr);
  const f1 = fLow + rand() * (fHigh - fLow) * 0.45;
  const f2 = f1 + (fHigh - f1) * (0.45 + rand() * 0.45);
  const q1 = 0.75 + rand() * 0.65;
  const q2 = 0.85 + rand() * 0.75;
  const rA = 28 + rand() * 28;
  const rB = 52 + rand() * 44;
  const phA = rand() * Math.PI * 2;
  const phB = rand() * Math.PI * 2;
  const attack = Math.min(durSec * 0.25, 0.004 + rand() * 0.008);
  const decay = 3.8 / Math.max(0.010, durSec);

  for (let k = 0; k < len; k++) {
    let idx = start + k;
    if (wrap) {
      idx = ((idx % frames) + frames) % frames;
    } else if (idx < 0 || idx >= frames) {
      break;
    }
    const lt = k / sr;
    const frac = lt / durSec;
    const white = rand() * 2 - 1;
    const src = pink() * 0.62 + white * 0.38;
    const env = Math.min(1.0, lt / attack) * Math.exp(-lt * decay) * (1.0 - frac * 0.25);
    const chatter = Math.max(0.18, 0.58 + 0.26 * Math.sin(2 * Math.PI * rA * lt + phA) + 0.22 * Math.cos(2 * Math.PI * rB * lt + phB));
    const sweep1 = Math.max(60, f1 * (1.0 - 0.22 * frac));
    const sweep2 = Math.max(120, f2 * (1.0 - 0.16 * frac));
    const sig = (bp1(src, sweep1, q1) * 0.62 + bp2(src, sweep2, q2) * 0.48) * env * chatter * amp;
    lBuf[idx] += sig * gl;
    rBuf[idx] += sig * gr;
  }
}

// Power-law / log-uniform Minnaert bubble cloud
function addPowerLawBubbleCloud(lBuf, rBuf, sr, rand, startSec, spanSec, count, fMin, fMax, ampMin, ampMax, skew = 1.6, wrap = false) {
  for (let b = 0; b < count; b++) {
    const start = startSec + Math.pow(rand(), skew) * spanSec;
    const f = fMin * Math.pow(fMax / fMin, Math.pow(rand(), 0.72));
    const freqWeight = Math.min(1.35, 1.0 / Math.sqrt(Math.max(120, f) / 500.0));
    const amp = (ampMin + rand() * (ampMax - ampMin)) * freqWeight;
    const pan = (rand() * 1.4 - 0.7);
    const xi = 0.08 + rand() * 0.10;
    addRealBubble(lBuf, rBuf, sr, start, f, amp, pan, xi, wrap);
  }
}

function normalizeToPeak(lBuf, rBuf, targetPeak = 0.72) {
  let peak = 0;
  for (let i = 0; i < lBuf.length; i++) {
    const a = Math.abs(lBuf[i]);
    const b = Math.abs(rBuf[i]);
    if (a > peak) peak = a;
    if (b > peak) peak = b;
  }
  if (peak > 1e-6) {
    const g = targetPeak / peak;
    for (let i = 0; i < lBuf.length; i++) {
      lBuf[i] *= g;
      rBuf[i] *= g;
    }
  }
}

function removeFileIfExists(p) {
  try {
    if (fs.existsSync(p)) fs.unlinkSync(p);
  } catch {}
}

// ---------------- 5a. 4 Realistic Seamless Stereo 48kHz Room Ambiences ----------------
function generateAmbienceWav() {
  const sr = 48000;

  // 1) Main Enclosed Natatorium Ambience (24.0s seamless loop — NO 60 Hz sine, NO sonar echoes!)
  {
    const dur = 24.0;
    const frames = Math.floor(sr * dur);
    const rand = seeded(4049);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const dryL = new Float32Array(frames);
    const dryR = new Float32Array(frames);

    // Ultra-clean hushed tiled-hall air (NO sub-200 Hz brown-noise rumble!) + humid sheen
    const lpPumpL = makeBiquad(sr, 'bandpass', 82, 0.85), lpPumpR = makeBiquad(sr, 'bandpass', 86, 0.85);
    const bpAirL = makeBiquad(sr, 'bandpass', 380, 0.65), bpAirR = makeBiquad(sr, 'bandpass', 410, 0.65);
    const bpHumidL = makeBiquad(sr, 'bandpass', 1850, 0.50), bpHumidR = makeBiquad(sr, 'bandpass', 1980, 0.50);
    const hpBedL = makeBiquad(sr, 'highpass', 115, 0.707), hpBedR = makeBiquad(sr, 'highpass', 115, 0.707);
    const lpBedL = makeLowpass(sr, 4200), lpBedR = makeLowpass(sr, 4200);
    let brL = 0, brR = 0;

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const pL = pinkL(), pR = pinkR();
      brL = 0.992 * brL + pL * 0.085;
      brR = 0.992 * brR + pR * 0.085;
      // Non-periodic multi-harmonic slow drift (integer loop cycles so bed wraps cleanly!)
      const w = (2 * Math.PI * t) / dur;
      const driftL = 0.82 + 0.10 * Math.sin(w * 2 + 0.3) + 0.06 * Math.sin(w * 5 + 1.9) + 0.04 * Math.cos(w * 9 + 0.7);
      const driftR = 0.82 + 0.10 * Math.cos(w * 2 + 0.8) + 0.06 * Math.sin(w * 4 + 2.4) + 0.04 * Math.sin(w * 8 + 1.1);
      const bedL = lpPumpL(brL) * 0.05 + bpAirL(pL) * 0.13 * driftL + bpHumidL(pL) * 0.095 * driftL;
      const bedR = lpPumpR(brR) * 0.05 + bpAirR(pR) * 0.13 * driftR + bpHumidR(pR) * 0.095 * driftR;
      dryL[i] = hpBedL(lpBedL(bedL));
      dryR[i] = hpBedR(lpBedR(bedR));
    }

    // ~75 irregular stochastic gentle pool-edge water-wall laps + faint micro-bubbles
    for (let l = 0; l < 75; l++) {
      const st = rand() * dur;
      const d = 0.18 + rand() * 0.55;
      const pan = rand() * 1.4 - 0.7;
      addGranularWaterJet(dryL, dryR, sr, rand, st, d, 240 + rand() * 140, 820 + rand() * 680, 0.048 + rand() * 0.052, pan, true);
      if (rand() < 0.72) {
        addPowerLawBubbleCloud(dryL, dryR, sr, rand, st + 0.04, d * 0.85, 3 + Math.floor(rand() * 4), 320, 1950, 0.004, 0.012, 1.1, true);
      }
    }

    // 8 sparse irregular ceiling water drips (real 2-stage meniscus + short Minnaert bubble, NO sine echo!)
    const dripTimes = [1.7, 4.4, 7.1, 10.6, 13.8, 16.5, 19.3, 22.1];
    for (const dt of dripTimes) {
      const t = dt + (rand() - 0.5) * 0.65;
      const f0 = 1050 + rand() * 1400;
      const pan = rand() * 1.2 - 0.6;
      addDropletImpact(dryL, dryR, sr, rand, t, f0, 0.125 + rand() * 0.055, pan, true);
    }

    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.58,
      rt60: 2.35,
      erWet: 0.62,
      hfDampHz: 4800,
      preDelayMs: 6.0,
      wrapLoop: true
    });
    finalizeSeamlessLoop(outL, outR, sr, 0.28);
    writeStereoWav(path.join(audioDir, 'S_PoolAmbience.wav'), outL, outR, sr);
  }

  // 2) Room 6 Open-Air High-Altitude Sky Pool Ambience (24.0s seamless loop, zero indoor boxiness!)
  {
    const dur = 24.0;
    const frames = Math.floor(sr * dur);
    const rand = seeded(4099);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const outL = new Float32Array(frames);
    const outR = new Float32Array(frames);
    const bpBreezeL = makeBiquad(sr, 'bandpass', 420, 0.48), bpBreezeR = makeBiquad(sr, 'bandpass', 460, 0.48);
    const lpAirL = makeLowpass(sr, 2400), lpAirR = makeLowpass(sr, 2400);
    const hpAirL = makeHighpass(sr, 120), hpAirR = makeHighpass(sr, 120);
    const bpShimmerL = makeBiquad(sr, 'bandpass', 1750, 0.55), bpShimmerR = makeBiquad(sr, 'bandpass', 1880, 0.55);

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const w = (2 * Math.PI * t) / dur;
      const pL = pinkL(), pR = pinkR();
      // Wide stereo serene slow gusts (integer cycles for seamlessness)
      const gustL = 0.58 + 0.24 * Math.sin(w * 2 + 0.4) + 0.14 * Math.cos(w * 3 + 1.8) + 0.08 * Math.sin(w * 7 + 0.9);
      const gustR = 0.58 + 0.24 * Math.sin(w * 2 + 1.3) + 0.14 * Math.sin(w * 3 + 2.6) + 0.08 * Math.cos(w * 6 + 0.2);
      const brL = bpBreezeL(pL) * 0.48 * gustL + bpShimmerL(pL) * 0.13 * gustL * gustL;
      const brR = bpBreezeR(pR) * 0.48 * gustR + bpShimmerR(pR) * 0.13 * gustR * gustR;
      outL[i] = hpAirL(lpAirL(brL));
      outR[i] = hpAirR(lpAirR(brR));
    }

    // Crisp bright open-air sunlit infinity-pool coping ripples & gentle laps (NO hall reverb!)
    for (let l = 0; l < 64; l++) {
      const st = rand() * dur;
      const d = 0.14 + rand() * 0.42;
      const pan = rand() * 1.5 - 0.75;
      addGranularWaterJet(outL, outR, sr, rand, st, d, 260 + rand() * 120, 720 + rand() * 480, 0.036 + rand() * 0.044, pan, true);
      addGranularWaterJet(outL, outR, sr, rand, st + 0.02, d * 0.65, 1400 + rand() * 600, 3800 + rand() * 1200, 0.014 + rand() * 0.018, pan * -0.6, true);
      if (rand() < 0.70) {
        addPowerLawBubbleCloud(outL, outR, sr, rand, st + 0.02, d * 0.9, 3 + Math.floor(rand() * 4), 520, 2600, 0.004, 0.011, 1.0, true);
      }
    }

    finalizeSeamlessLoop(outL, outR, sr, 0.30);
    writeStereoWav(path.join(audioDir, 'S_SkyPoolAmbience.wav'), outL, outR, sr);
  }

  // 3) Room 2 Circular Ocean Window Ambience (20.0s seamless loop — calm distant sea swell & foam whisper)
  {
    const dur = 20.0;
    const frames = Math.floor(sr * dur);
    const rand = seeded(4157);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const outL = new Float32Array(frames);
    const outR = new Float32Array(frames);
    const bpSwellL = makeBiquad(sr, 'bandpass', 260, 0.58), bpSwellR = makeBiquad(sr, 'bandpass', 285, 0.58);
    const bpFoamL = makeBiquad(sr, 'bandpass', 1550, 0.50), bpFoamR = makeBiquad(sr, 'bandpass', 1680, 0.50);
    const hpL = makeBiquad(sr, 'highpass', 110, 0.707), hpR = makeBiquad(sr, 'highpass', 110, 0.707);
    const lpL = makeLowpass(sr, 2800), lpR = makeLowpass(sr, 2800);

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const w = (2 * Math.PI * t) / dur;
      const pL = pinkL(), pR = pinkR();
      // Slow calm 5-second & 6.67-second sea swell breath (3 and 4 cycles per 20s!)
      const envL = Math.pow(0.5 + 0.5 * Math.sin(w * 3 + 0.2), 1.35) * 0.65 + Math.pow(0.5 + 0.5 * Math.cos(w * 4 + 1.1), 1.45) * 0.35;
      const envR = Math.pow(0.5 + 0.5 * Math.sin(w * 3 + 0.65), 1.35) * 0.65 + Math.pow(0.5 + 0.5 * Math.cos(w * 4 + 1.55), 1.45) * 0.35;
      const foamL = Math.pow(envL, 2.2) * 0.18;
      const foamR = Math.pow(envR, 2.2) * 0.18;
      const base = 0.20;
      outL[i] = hpL(lpL(bpSwellL(pL) * (base + 0.62 * envL) + bpFoamL(pL) * foamL));
      outR[i] = hpR(lpR(bpSwellR(pR) * (base + 0.62 * envR) + bpFoamR(pR) * foamR));
    }

    finalizeSeamlessLoop(outL, outR, sr, 0.26);
    writeStereoWav(path.join(audioDir, 'S_OceanWindowAmbience.wav'), outL, outR, sr);
  }

  // 4) Room 3 Flooded Dark Barrel-Vault Tunnel Ambience (18.0s seamless loop — deep vault + drain trickle + 6 drips)
  {
    const dur = 18.0;
    const frames = Math.floor(sr * dur);
    const rand = seeded(4211);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const dryL = new Float32Array(frames);
    const dryR = new Float32Array(frames);
    const bpVaultL = makeBiquad(sr, 'bandpass', 195, 0.95), bpVaultR = makeBiquad(sr, 'bandpass', 210, 0.95);
    const bpSubL = makeBiquad(sr, 'bandpass', 340, 0.95), bpSubR = makeBiquad(sr, 'bandpass', 360, 0.95);
    const bpDrainL = makeBiquad(sr, 'bandpass', 1150, 0.80), bpDrainR = makeBiquad(sr, 'bandpass', 1240, 0.80);
    const hpTunL = makeBiquad(sr, 'highpass', 180, 0.707), hpTunR = makeBiquad(sr, 'highpass', 180, 0.707);
    let brL = 0, brR = 0;

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const w = (2 * Math.PI * t) / dur;
      const pL = pinkL(), pR = pinkR();
      brL = 0.994 * brL + pL * 0.08;
      brR = 0.994 * brR + pR * 0.08;
      const mod = 0.78 + 0.14 * Math.sin(w * 2 + 0.5) + 0.08 * Math.cos(w * 5 + 1.2);
      dryL[i] = hpTunL(bpVaultL(brL) * 0.045 + bpSubL(pL) * 0.04 * mod + bpDrainL(pL) * 0.075 * mod);
      dryR[i] = hpTunR(bpVaultR(brR) * 0.045 + bpSubR(pR) * 0.04 * mod + bpDrainR(pR) * 0.075 * mod);
    }

    // Subtle distant drain trickle bubbles
    for (let l = 0; l < 48; l++) {
      const st = rand() * dur;
      const pan = 0.25 + rand() * 0.5;
      addGranularWaterJet(dryL, dryR, sr, rand, st, 0.10 + rand() * 0.18, 380, 1650, 0.024 + rand() * 0.026, pan, true);
      addPowerLawBubbleCloud(dryL, dryR, sr, rand, st, 0.22, 2 + Math.floor(rand() * 3), 320, 2100, 0.005, 0.015, 1.0, true);
    }

    // 6 sparse resonant curved-tile ceiling drips
    const dripTimes = [1.5, 4.6, 7.9, 10.8, 13.7, 16.2];
    for (const dt of dripTimes) {
      const t = dt + (rand() - 0.5) * 0.55;
      const f0 = 920 + rand() * 1450;
      const pan = rand() * 1.1 - 0.55;
      addDropletImpact(dryL, dryR, sr, rand, t, f0, 0.155 + rand() * 0.065, pan, true);
    }

    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.72,
      rt60: 2.75,
      erWet: 0.78,
      hfDampHz: 5400,
      preDelayMs: 3.5,
      wrapLoop: true
    });
    finalizeSeamlessLoop(outL, outR, sr, 0.24);
    writeStereoWav(path.join(audioDir, 'S_TunnelDripAmbience.wav'), outL, outR, sr);
  }

  // 5) Open-Air Rain Ambience (16.0s seamless loop — crisp rain sheet + dense raindrop impacts, HPF 160Hz, zero roar)
  {
    const dur = 16.0;
    const frames = Math.floor(sr * dur);
    const rand = seeded(7103);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const outL = new Float32Array(frames);
    const outR = new Float32Array(frames);
    const hpL = makeBiquad(sr, 'highpass', 180, 0.707), hpR = makeBiquad(sr, 'highpass', 180, 0.707);
    const bpBodyL = makeBiquad(sr, 'bandpass', 1450, 0.65), bpBodyR = makeBiquad(sr, 'bandpass', 1520, 0.65);
    const bpHissL = makeBiquad(sr, 'bandpass', 4800, 0.55), bpHissR = makeBiquad(sr, 'bandpass', 5150, 0.55);
    const bpBreezeL = makeBiquad(sr, 'bandpass', 420, 0.75), bpBreezeR = makeBiquad(sr, 'bandpass', 460, 0.75);

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const w = (2 * Math.PI * t) / dur;
      const swell = 0.88 + 0.08 * Math.sin(w * 2 + 0.3) + 0.04 * Math.cos(w * 5 + 1.1);
      const gust = 0.72 + 0.28 * Math.sin(w * 1 + 0.7);
      const pL = pinkL(), pR = pinkR();
      outL[i] = hpL(bpBodyL(pL) * 0.42 * swell + bpHissL(pL) * 0.34 * swell + bpBreezeL(pL) * 0.09 * gust);
      outR[i] = hpR(bpBodyR(pR) * 0.42 * swell + bpHissR(pR) * 0.34 * swell + bpBreezeR(pR) * 0.09 * gust);
    }

    // Dense realistic raindrops hitting open water & stone deck (wrapped seamlessly across loop boundary)
    for (let d = 0; d < 280; d++) {
      const st = rand() * dur;
      const pan = rand() * 1.4 - 0.7;
      const f0 = 1050 + rand() * 2400;
      const amp = 0.022 + rand() * 0.048;
      if (d % 4 === 0) {
        addDropletImpact(outL, outR, sr, rand, st, f0, amp * 1.15, pan, true);
      } else {
        addGranularWaterJet(outL, outR, sr, rand, st, 0.018 + rand() * 0.032, 950, 4200, amp * 0.75, pan, true);
      }
    }

    finalizeSeamlessLoop(outL, outR, sr, 0.56);
    writeStereoWav(path.join(audioDir, 'S_RainOutdoor_Loop.wav'), outL, outR, sr);
  }

  // 6) Sheltered Indoor Pool-Hall Rain (16.0s seamless loop — muted skylight/window rain + subtle natatorium reverb)
  {
    const dur = 16.0;
    const frames = Math.floor(sr * dur);
    const rand = seeded(7219);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const dryL = new Float32Array(frames);
    const dryR = new Float32Array(frames);
    const hpL = makeBiquad(sr, 'highpass', 180, 0.707), hpR = makeBiquad(sr, 'highpass', 180, 0.707);
    const bpMidL = makeBiquad(sr, 'bandpass', 680, 0.65), bpMidR = makeBiquad(sr, 'bandpass', 720, 0.65);
    const bpTopL = makeBiquad(sr, 'bandpass', 1650, 0.75), bpTopR = makeBiquad(sr, 'bandpass', 1750, 0.75);
    const lpL = makeBiquad(sr, 'lowpass', 2400, 0.707), lpR = makeBiquad(sr, 'lowpass', 2400, 0.707);

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const w = (2 * Math.PI * t) / dur;
      const swell = 0.86 + 0.09 * Math.sin(w * 2 + 1.2) + 0.05 * Math.cos(w * 3 + 0.4);
      const pL = pinkL(), pR = pinkR();
      dryL[i] = lpL(hpL(bpMidL(pL) * 0.46 + bpTopL(pL) * 0.24)) * swell;
      dryR[i] = lpR(hpR(bpMidR(pR) * 0.46 + bpTopR(pR) * 0.24)) * swell;
    }

    // Gentle distant skylight/window raindrop taps
    for (let d = 0; d < 120; d++) {
      const st = rand() * dur;
      const pan = rand() * 1.2 - 0.6;
      addDropletImpact(dryL, dryR, sr, rand, st, 780 + rand() * 1400, 0.014 + rand() * 0.026, pan, true);
    }

    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.55,
      rt60: 2.0,
      erWet: 0.50,
      hfDampHz: 3200,
      preDelayMs: 6.0,
      wrapLoop: true
    });
    finalizeSeamlessLoop(outL, outR, sr, 0.46);
    writeStereoWav(path.join(audioDir, 'S_RainIndoor_Loop.wav'), outL, outR, sr);
  }

  // 7) 3 Seeded Distant Rolling Thunder One-Shots (5.0..6.2s, 48kHz stereo)
  const thunderSpecs = [
    { name: 'S_Thunder_01.wav', dur: 5.2, seed: 8101, peaks: [[0.18, 0.52, 0.72, -0.20], [1.45, 1.05, 0.54, 0.25], [2.95, 1.25, 0.34, -0.10]] },
    { name: 'S_Thunder_02.wav', dur: 5.8, seed: 8209, peaks: [[0.14, 0.45, 0.78, 0.18], [1.18, 0.88, 0.62, -0.28], [2.55, 1.15, 0.46, 0.15], [3.85, 1.05, 0.26, -0.12]] },
    { name: 'S_Thunder_03.wav', dur: 6.2, seed: 8317, peaks: [[0.24, 0.60, 0.68, -0.12], [1.75, 1.18, 0.60, 0.30], [3.40, 1.35, 0.38, -0.22]] }
  ];
  for (const sp of thunderSpecs) {
    const frames = Math.floor(sr * sp.dur);
    const rand = seeded(sp.seed);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const dryL = new Float32Array(frames);
    const dryR = new Float32Array(frames);
    const bpCrackL = makeBiquad(sr, 'bandpass', 780, 0.55), bpCrackR = makeBiquad(sr, 'bandpass', 840, 0.55);
    const lpRollL = makeBiquad(sr, 'lowpass', 250, 0.72), lpRollR = makeBiquad(sr, 'lowpass', 240, 0.72);
    const hpSubL = makeBiquad(sr, 'highpass', 48, 0.707), hpSubR = makeBiquad(sr, 'highpass', 48, 0.707);
    let brL = 0, brR = 0;

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const pL = pinkL(), pR = pinkR();
      brL = 0.992 * brL + pL * 0.12;
      brR = 0.992 * brR + pR * 0.12;

      // Crisp distant initial crackle
      const crackEnv = Math.exp(-t * 3.8) * (0.65 + 0.35 * Math.sin(t * 28.0 + sp.seed * 0.1));
      const crackL = bpCrackL(pL) * crackEnv * 0.42;
      const crackR = bpCrackR(pR) * crackEnv * 0.42;

      // Staggered rolling low-mid thunder swells
      let rollL = 0, rollR = 0;
      for (const [pkT, pkW, pkAmp, pkPan] of sp.peaks) {
        const dt = t - pkT;
        const asym = dt < 0 ? pkW * 0.28 : pkW;
        const env = Math.exp(-(dt * dt) / Math.max(0.02, asym * asym)) * pkAmp;
        const gL = 0.5 - pkPan * 0.35;
        const gR = 0.5 + pkPan * 0.35;
        rollL += env * gL;
        rollR += env * gR;
      }
      const mod = 0.72 + 0.28 * Math.sin(t * 9.5 + sp.seed) * Math.cos(t * 4.3);
      dryL[i] = crackL + hpSubL(lpRollL(brL * 2.2 + pL * 0.45)) * rollL * mod;
      dryR[i] = crackR + hpSubR(lpRollR(brR * 2.2 + pR * 0.45)) * rollR * mod;
    }

    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.38,
      rt60: 2.35,
      erWet: 0.32,
      hfDampHz: 2600,
      preDelayMs: 14.0,
      wrapLoop: false
    });

    // Clean fade-in (35ms), fade-out (800ms) to exact zero, DC removal, peak 0.85
    let mL = 0, mR = 0;
    for (let i = 0; i < frames; i++) { mL += outL[i]; mR += outR[i]; }
    mL /= frames; mR /= frames;
    const fi = Math.floor(0.035 * sr);
    const fo = Math.floor(0.80 * sr);
    let pk = 0;
    for (let i = 0; i < frames; i++) {
      let w = 1.0;
      if (i < fi) w = 0.5 * (1 - Math.cos(Math.PI * i / fi));
      else if (i >= frames - fo) w = 0.5 * (1 + Math.cos(Math.PI * (i - (frames - fo)) / fo));
      outL[i] = (outL[i] - mL) * w;
      outR[i] = (outR[i] - mR) * w;
      pk = Math.max(pk, Math.abs(outL[i]), Math.abs(outR[i]));
    }
    // Normalize to 1.0, apply soft tanh drive to lift thunder body RMS, remove residual DC, final peak 0.92
    const invPk = pk > 1e-6 ? 1.0 / pk : 1.0;
    const tanhNorm = 1.0 / Math.tanh(2.0);
    let dL = 0, dR = 0;
    for (let i = 0; i < frames; i++) {
      outL[i] = Math.tanh(outL[i] * invPk * 2.0) * tanhNorm;
      outR[i] = Math.tanh(outR[i] * invPk * 2.0) * tanhNorm;
      dL += outL[i]; dR += outR[i];
    }
    dL /= frames; dR /= frames;
    let pk2 = 0;
    for (let i = 0; i < frames; i++) {
      outL[i] -= dL; outR[i] -= dR;
      pk2 = Math.max(pk2, Math.abs(outL[i]), Math.abs(outR[i]));
    }
    const g = pk2 > 1e-6 ? 0.92 / pk2 : 1.0;
    for (let i = 0; i < frames; i++) {
      outL[i] *= g;
      outR[i] *= g;
    }
    outL[0] = 0; outR[0] = 0;
    outL[frames - 1] = 0; outR[frames - 1] = 0;
    writeStereoWav(path.join(audioDir, sp.name), outL, outR, sr);
  }

  console.log('Generated 4 seamless room ambience WAVs + 2 rain loops + 3 thunder WAVs');
}

// ---------------- 5b. Full-Spectrum Physically-Modeled Water Foley & Barefoot Porcelain Audio ----------------
function generateWaterAndTileAudio() {
  const sr = 48000;
  const preserveCC0Water = fs.existsSync(path.join(audioDir, 'Sources_CC0')) && !process.argv.includes('--force-synth-water');

  // Delete obsolete single-variant splash WAVs (replaced by multi-variation sets)
  removeFileIfExists(path.join(audioDir, 'S_WaterSplash_Enter.wav'));
  removeFileIfExists(path.join(audioDir, 'S_WaterSplash_Heavy.wav'));
  removeFileIfExists(path.join(audioDir, 'S_WaterSplash_Exit.wav'));

  // Helper: 4-layer barefoot step on damp glazed porcelain (tight near-field acoustics)
  function renderBarefootTileStep(rand, frames, isWet) {
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const dryL = new Float32Array(frames);
    const dryR = new Float32Array(frames);

    const bpSubL = makeBandpass(sr), bpSubR = makeBandpass(sr);
    const bpBodyL = makeBandpass(sr), bpBodyR = makeBandpass(sr);
    const bpSlapMidL = makeBandpass(sr), bpSlapMidR = makeBandpass(sr);
    const bpSlapHiL = makeBandpass(sr), bpSlapHiR = makeBandpass(sr);
    const bpToeL = makeBandpass(sr), bpToeR = makeBandpass(sr);
    const bpPeelL = makeBandpass(sr), bpPeelR = makeBandpass(sr);
    const lpOutL = makeLowpass(sr, isWet ? 10500 : 9500);
    const lpOutR = makeLowpass(sr, isWet ? 10500 : 9500);
    const hpOutL = makeHighpass(sr, 48), hpOutR = makeHighpass(sr, 48);

    const subF = 76 + rand() * 44;         // solid ceramic slab thud (72..130 Hz)
    const bodyF = 440 + rand() * 140;      // warm fleshy heel body (~500 Hz)
    const slapMidF = 1620 + rand() * 460;  // crisp wet-skin slap (~1.8 kHz)
    const slapHiF = 3600 + rand() * 3400;  // glazed porcelain skin sparkle (3.5..7.2 kHz)
    const toeF = 155 + rand() * 55;        // forefoot pad roll
    const toeDelay = 0.038 + rand() * 0.022;
    const peelF = isWet ? 2000 + rand() * 3800 : 2200 + rand() * 3100;
    const wetFilmBoost = isWet ? 1.38 : 1.0;

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const pL = pinkL(), pR = pinkR();
      const wL = rand() * 2 - 1, wR = rand() * 2 - 1;
      const skinSrcL = pL * 0.65 + wL * 0.35;
      const skinSrcR = pR * 0.65 + wR * 0.35;

      // (1) Solid sub-slab heel thud
      const envSub = Math.min(1, t / 0.0020) * Math.exp(-t * 58.0);
      // (2) Full-bandwidth crisp wet-skin-on-ceramic slap (short 1.2 ms snap!)
      const envBody = Math.min(1, t / 0.0014) * Math.exp(-t * 78.0);
      const envSlap = Math.min(1, t / 0.0009) * Math.exp(-t * 145.0);
      const envHi = Math.min(1, t / 0.0007) * Math.exp(-t * 195.0);
      // (3) Lighter forefoot pad roll (38..60 ms)
      const tt = Math.max(0, t - toeDelay);
      const envToe = t > toeDelay ? Math.min(1, tt / 0.0028) * Math.exp(-tt * 62.0) : 0;
      const envToeSlap = t > toeDelay ? Math.min(1, tt / 0.0014) * Math.exp(-tt * 155.0) : 0;
      // (4) Capillary damp-tile micro-peel (-22 dB subtle unless wet)
      const tp = Math.max(0, t - (toeDelay + 0.016));
      const envPeel = t > toeDelay + 0.016 ? Math.min(1, tp / 0.003) * Math.exp(-tp * 105.0) : 0;

      const peelGain = isWet ? 0.14 : 0.06;
      const sL = bpSubL(pL, subF, 1.15) * envSub * 1.40
        + bpBodyL(skinSrcL, bodyF, 1.0) * envBody * 0.68
        + bpSlapMidL(skinSrcL, slapMidF, 0.85) * envSlap * 0.56 * wetFilmBoost
        + bpSlapHiL(skinSrcL, slapHiF, 0.80) * envHi * 0.42 * wetFilmBoost
        + bpToeL(pL, toeF, 1.05) * envToe * 0.52
        + bpSlapMidL(skinSrcL, slapMidF * 1.12, 0.9) * envToeSlap * 0.24 * wetFilmBoost
        + bpPeelL(skinSrcL, peelF, 0.95) * envPeel * peelGain;
      const sR = bpSubR(pR, subF + 6, 1.15) * envSub * 1.40
        + bpBodyR(skinSrcR, bodyF + 24, 1.0) * envBody * 0.68
        + bpSlapMidR(skinSrcR, slapMidF + 110, 0.85) * envSlap * 0.56 * wetFilmBoost
        + bpSlapHiR(skinSrcR, slapHiF + 240, 0.80) * envHi * 0.42 * wetFilmBoost
        + bpToeR(pR, toeF + 8, 1.05) * envToe * 0.52
        + bpSlapMidR(skinSrcR, slapMidF * 1.18, 0.9) * envToeSlap * 0.24 * wetFilmBoost
        + bpPeelR(skinSrcR, peelF + 190, 0.95) * envPeel * peelGain;

      dryL[i] = hpOutL(lpOutL(sL));
      dryR[i] = hpOutR(lpOutR(sR));
    }

    if (isWet) {
      // Water-film squelch/splash micro-jets + 6..12 flicked water droplets
      addGranularWaterJet(dryL, dryR, sr, rand, 0.002, 0.045, 1600, 7400, 0.16, (rand() - 0.5) * 0.4, false);
      addGranularWaterJet(dryL, dryR, sr, rand, toeDelay, 0.038, 1900, 6800, 0.11, (rand() - 0.5) * 0.5, false);
      const numDrips = 6 + Math.floor(rand() * 7);
      for (let d = 0; d < numDrips; d++) {
        const dt = 0.045 + rand() * 0.215;
        const f0 = 1800 + rand() * 4400;
        addDropletImpact(dryL, dryR, sr, rand, dt, f0, 0.018 + rand() * 0.026, (rand() * 1.2 - 0.6), false);
      }
    }

    return [dryL, dryR];
  }

  // 1) Barefoot Damp Porcelain Tile Steps (01..08, 0.55s)
  for (let v = 1; v <= 8; v++) {
    const rand = seeded(7700 + v * 521);
    const frames = Math.floor(sr * 0.55);
    const [dryL, dryR] = renderBarefootTileStep(rand, frames, false);
    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.16, rt60: 0.30, erWet: 0.65, hfDampHz: 5600, preDelayMs: 2.5
    });
    normalizeToPeak(outL, outR, 0.66);
    writeStereoWav(path.join(audioDir, `S_TileStep_0${v}.wav`), outL, outR, sr);
  }

  // 2) Barefoot Wet-Feet Porcelain Tile Steps (01..06, 0.65s)
  for (let v = 1; v <= 6; v++) {
    const rand = seeded(8300 + v * 613);
    const frames = Math.floor(sr * 0.65);
    const [dryL, dryR] = renderBarefootTileStep(rand, frames, true);
    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.16, rt60: 0.32, erWet: 0.65, hfDampHz: 5800, preDelayMs: 2.5
    });
    normalizeToPeak(outL, outR, 0.68);
    writeStereoWav(path.join(audioDir, `S_TileStep_Wet_0${v}.wav`), outL, outR, sr);
  }

  // 3) Barefoot Two-Foot Staggered Tile Landings (01..03, 0.65s)
  for (let v = 1; v <= 3; v++) {
    const rand = seeded(8900 + v * 733);
    const frames = Math.floor(sr * 0.65);
    const [footAL, footAR] = renderBarefootTileStep(rand, frames, false);
    const [footBL, footBR] = renderBarefootTileStep(rand, frames, false);
    const dryL = new Float32Array(frames);
    const dryR = new Float32Array(frames);
    const stagger = Math.floor((0.020 + rand() * 0.014) * sr);
    const bpThumpL = makeBandpass(sr), bpThumpR = makeBandpass(sr);
    const pink = makePinkNoise(rand);
    const thumpF = 68 + rand() * 32;

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const thump = bpThumpL(pink(), thumpF, 1.05) * Math.min(1, t / 0.0025) * Math.exp(-t * 36.0) * 1.15;
      const thumpR = bpThumpR(pink(), thumpF + 5, 1.05) * Math.min(1, t / 0.0025) * Math.exp(-t * 36.0) * 1.15;
      dryL[i] = footAL[i] * 0.92 + thump;
      dryR[i] = footAR[i] * 0.92 + thumpR;
      if (i >= stagger) {
        dryL[i] += footBL[i - stagger] * 0.78;
        dryR[i] += footBR[i - stagger] * 0.78;
      }
    }
    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.18, rt60: 0.36, erWet: 0.68, hfDampHz: 5400, preDelayMs: 2.5
    });
    normalizeToPeak(outL, outR, 0.78);
    writeStereoWav(path.join(audioDir, `S_TileLand_0${v}.wav`), outL, outR, sr);
  }

  if (preserveCC0Water) {
    console.log('Preserving CC0 real-recorded water WAVs (run node tools/process_cc0_water_audio.mjs to re-slice)');
    return;
  }

  // 4) Shallow Water Steps (01..08, 0.95s) — full-spectrum surface slap + jets + 120..150 bubbles + falling droplets
  for (let v = 1; v <= 8; v++) {
    const rand = seeded(1100 + v * 317);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const frames = Math.floor(sr * 0.95);
    const dryL = new Float32Array(frames);
    const dryR = new Float32Array(frames);
    const bpCavL = makeBandpass(sr), bpCavR = makeBandpass(sr);
    const bpSlapL = makeBandpass(sr), bpSlapR = makeBandpass(sr);
    const bpTileL = makeBandpass(sr), bpTileR = makeBandpass(sr);
    const lpOutL = makeLowpass(sr, 10500), lpOutR = makeLowpass(sr, 10500);
    const hpOutL = makeHighpass(sr, 48), hpOutR = makeHighpass(sr, 48);

    const cavF = 185 + rand() * 115;
    const tileF = 125 + rand() * 45;
    const plantDelay = 0.055 + rand() * 0.025;

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const pL = pinkL(), pR = pinkR();
      const wL = rand() * 2 - 1, wR = rand() * 2 - 1;
      const envCav = Math.min(1, t / 0.004) * Math.exp(-t * 15.0);
      const envSlap = Math.min(1, t / 0.0012) * Math.exp(-t * 72.0);
      const tp = Math.max(0, t - plantDelay);
      const envPlant = t > plantDelay ? Math.min(1, tp / 0.004) * Math.exp(-tp * 38.0) : 0;

      const sL = bpCavL(pL, cavF + 85 * Math.exp(-t * 14), 1.0) * envCav * 0.92
        + bpSlapL(pL * 0.45 + wL * 0.55, 3600 + rand() * 400, 0.72) * envSlap * 0.44
        + bpTileL(pL, tileF, 1.25) * envPlant * 0.42;
      const sR = bpCavR(pR, cavF + 14 + 85 * Math.exp(-t * 14), 1.0) * envCav * 0.92
        + bpSlapR(pR * 0.45 + wR * 0.55, 3850 + rand() * 400, 0.72) * envSlap * 0.44
        + bpTileR(pR, tileF + 12, 1.25) * envPlant * 0.42;

      dryL[i] = hpOutL(lpOutL(sL));
      dryR[i] = hpOutR(lpOutR(sR));
    }

    // 12..16 granulated splash jets (350..8800 Hz, 0.015..0.24s)
    const numJets = 12 + Math.floor(rand() * 5);
    for (let j = 0; j < numJets; j++) {
      const st = 0.002 + Math.pow(rand(), 1.35) * 0.16;
      const dur = 0.022 + rand() * 0.075;
      addGranularWaterJet(dryL, dryR, sr, rand, st, dur, 350 + rand() * 900, 3200 + rand() * 5600, 0.14 + rand() * 0.16, rand() * 1.2 - 0.6);
    }

    // 120..150 power-law Minnaert bubbles (200..6500 Hz)
    const numBub = 120 + Math.floor(rand() * 31);
    addPowerLawBubbleCloud(dryL, dryR, sr, rand, 0.010, 0.34, numBub, 200, 6500, 0.018, 0.056, 1.55);

    // 24..36 stereo falling return droplets (140..620 ms, 1100..5200 Hz)
    const numDrops = 24 + Math.floor(rand() * 13);
    for (let d = 0; d < numDrops; d++) {
      const dt = 0.14 + Math.pow(rand(), 1.15) * 0.48;
      const f0 = 1100 + rand() * 4100;
      addDropletImpact(dryL, dryR, sr, rand, dt, f0, 0.022 + rand() * 0.038, rand() * 1.4 - 0.7);
    }

    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.15, rt60: 0.36, erWet: 0.60, hfDampHz: 5200, preDelayMs: 2.5
    });
    normalizeToPeak(outL, outR, 0.74);
    writeStereoWav(path.join(audioDir, `S_WaterStep_Shallow_0${v}.wav`), outL, outR, sr);
  }

  // 5) Deep Water Steps (01..08, 1.20s) — rolling surge + churn + wave-crest bursts + 150..185 bubbles + return droplets
  for (let v = 1; v <= 8; v++) {
    const rand = seeded(2200 + v * 463);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const frames = Math.floor(sr * 1.20);
    const dryL = new Float32Array(frames);
    const dryR = new Float32Array(frames);
    const bpSurgeL = makeBandpass(sr), bpSurgeR = makeBandpass(sr);
    const bpChurnL = makeBandpass(sr), bpChurnR = makeBandpass(sr);
    const lpOutL = makeLowpass(sr, 8800), lpOutR = makeLowpass(sr, 8800);
    const hpOutL = makeHighpass(sr, 42), hpOutR = makeHighpass(sr, 42);

    const surgeF = 95 + rand() * 65;
    const churnF = 420 + rand() * 260;

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const pL = pinkL(), pR = pinkR();
      const turb = 0.70 + 0.18 * Math.sin(t * 2 * Math.PI * 6.8 + v) + 0.12 * Math.cos(t * 2 * Math.PI * 15.1 + v * 1.9);
      const envSurge = Math.min(1, t / 0.024) * Math.exp(-t * 4.2) * turb;
      const envChurn = Math.min(1, t / 0.042) * Math.exp(-t * 5.0);
      const sL = bpSurgeL(pL, surgeF + 75 * Math.exp(-t * 4.8), 0.95) * envSurge * 1.15
        + bpChurnL(pL, churnF * (0.72 + 0.28 * Math.exp(-t * 3.0)) + Math.sin(t * 17 + v) * 85, 0.95) * envChurn * 0.56;
      const sR = bpSurgeR(pR, surgeF + 12 + 75 * Math.exp(-t * 4.8), 0.95) * envSurge * 1.15
        + bpChurnR(pR, churnF * (0.72 + 0.28 * Math.exp(-t * 3.0)) + Math.cos(t * 16 + v) * 85, 0.95) * envChurn * 0.56;
      dryL[i] = hpOutL(lpOutL(sL));
      dryR[i] = hpOutR(lpOutR(sR));
    }

    // 14..18 broader wave-crest liquid bursts (400..6200 Hz)
    const numJets = 14 + Math.floor(rand() * 5);
    for (let j = 0; j < numJets; j++) {
      const st = 0.015 + Math.pow(rand(), 1.2) * 0.28;
      const dur = 0.035 + rand() * 0.10;
      addGranularWaterJet(dryL, dryR, sr, rand, st, dur, 400 + rand() * 700, 2600 + rand() * 3600, 0.13 + rand() * 0.14, rand() * 1.3 - 0.65);
    }

    // 150..185 power-law bubbles biased deeper (prominent 140..550 Hz underwater glugs!)
    const numBub = 150 + Math.floor(rand() * 36);
    addPowerLawBubbleCloud(dryL, dryR, sr, rand, 0.018, 0.56, Math.floor(numBub * 0.55), 140, 580, 0.026, 0.072, 1.35);
    addPowerLawBubbleCloud(dryL, dryR, sr, rand, 0.025, 0.50, Math.floor(numBub * 0.45), 550, 5200, 0.014, 0.044, 1.5);

    // 18..26 softer trailing return droplets (220..780 ms, 900..4200 Hz)
    const numDrops = 18 + Math.floor(rand() * 9);
    for (let d = 0; d < numDrops; d++) {
      const dt = 0.22 + Math.pow(rand(), 1.1) * 0.56;
      const f0 = 900 + rand() * 3300;
      addDropletImpact(dryL, dryR, sr, rand, dt, f0, 0.018 + rand() * 0.032, rand() * 1.4 - 0.7);
    }

    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.16, rt60: 0.40, erWet: 0.60, hfDampHz: 4800, preDelayMs: 2.5
    });
    normalizeToPeak(outL, outR, 0.78);
    writeStereoWav(path.join(audioDir, `S_WaterStep_Deep_0${v}.wav`), outL, outR, sr);
  }

  // 6) Water Splash Enter (01..04, 1.25s)
  for (let v = 1; v <= 4; v++) {
    const rand = seeded(3300 + v * 419);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const frames = Math.floor(sr * 1.25);
    const dryL = new Float32Array(frames);
    const dryR = new Float32Array(frames);
    const bpHitL = makeBandpass(sr), bpHitR = makeBandpass(sr);
    const bpSlapL = makeBandpass(sr), bpSlapR = makeBandpass(sr);
    const lpOutL = makeLowpass(sr, 10800), lpOutR = makeLowpass(sr, 10800);
    const hpOutL = makeHighpass(sr, 45), hpOutR = makeHighpass(sr, 45);

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const pL = pinkL(), pR = pinkR();
      const wL = rand() * 2 - 1, wR = rand() * 2 - 1;
      const envHit = Math.min(1, t / 0.005) * Math.exp(-t * 9.2);
      const envSlap = Math.min(1, t / 0.0012) * Math.exp(-t * 58.0);
      dryL[i] = hpOutL(lpOutL(bpHitL(pL, 175 + 130 * Math.exp(-t * 9), 0.95) * envHit * 1.12 + bpSlapL(pL * 0.4 + wL * 0.6, 3800, 0.7) * envSlap * 0.52));
      dryR[i] = hpOutR(lpOutR(bpHitR(pR, 190 + 130 * Math.exp(-t * 9), 0.95) * envHit * 1.12 + bpSlapR(pR * 0.4 + wR * 0.6, 4050, 0.7) * envSlap * 0.52));
    }

    // 18 granulated crown eruption jets (250..9500 Hz)
    for (let j = 0; j < 18; j++) {
      const st = 0.003 + Math.pow(rand(), 1.3) * 0.24;
      const dur = 0.028 + rand() * 0.095;
      addGranularWaterJet(dryL, dryR, sr, rand, st, dur, 250 + rand() * 900, 3500 + rand() * 6000, 0.16 + rand() * 0.18, rand() * 1.4 - 0.7);
    }

    // 200 power-law bubbles (180..6800 Hz)
    addPowerLawBubbleCloud(dryL, dryR, sr, rand, 0.012, 0.48, 200, 180, 6800, 0.016, 0.056, 1.5);

    // 38..48 return-droplet shower (160..780 ms)
    const numDrops = 38 + Math.floor(rand() * 11);
    for (let d = 0; d < numDrops; d++) {
      const dt = 0.16 + Math.pow(rand(), 1.12) * 0.62;
      const f0 = 950 + rand() * 4400;
      addDropletImpact(dryL, dryR, sr, rand, dt, f0, 0.022 + rand() * 0.042, rand() * 1.5 - 0.75);
    }

    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.16, rt60: 0.40, erWet: 0.62, hfDampHz: 5200, preDelayMs: 2.5
    });
    normalizeToPeak(outL, outR, 0.80);
    writeStereoWav(path.join(audioDir, `S_WaterSplash_Enter_0${v}.wav`), outL, outR, sr);
  }

  // 7) Water Splash Heavy / Plunge (01..03, 1.85s) — slap + cavity collapse + crown + Worthington geyser + rain
  for (let v = 1; v <= 3; v++) {
    const rand = seeded(4400 + v * 587);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const frames = Math.floor(sr * 1.85);
    const dryL = new Float32Array(frames);
    const dryR = new Float32Array(frames);
    const bpCavL = makeBandpass(sr), bpCavR = makeBandpass(sr);
    const bpSlapL = makeBandpass(sr), bpSlapR = makeBandpass(sr);
    const lpOutL = makeLowpass(sr, 11200), lpOutR = makeLowpass(sr, 11200);
    const hpOutL = makeHighpass(sr, 38), hpOutR = makeHighpass(sr, 38);

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const pL = pinkL(), pR = pinkR();
      const wL = rand() * 2 - 1, wR = rand() * 2 - 1;
      // Sharp surface slap + deep underwater cavity collapse (75..230 Hz)
      const envSlap = Math.min(1, t / 0.0012) * Math.exp(-t * 46.0);
      const envCav = Math.min(1, t / 0.008) * Math.exp(-t * 4.8);
      const tg = Math.max(0, t - 0.21);
      const envGey = t > 0.21 ? Math.min(1, tg / 0.032) * Math.exp(-tg * 5.2) : 0;

      const sL = bpCavL(pL, 85 + 145 * Math.exp(-t * 5.5), 0.90) * (envCav * 1.38 + envGey * 0.65)
        + bpSlapL(pL * 0.4 + wL * 0.6, 3600, 0.68) * envSlap * 0.72;
      const sR = bpCavR(pR, 94 + 145 * Math.exp(-t * 5.5), 0.90) * (envCav * 1.38 + envGey * 0.65)
        + bpSlapR(pR * 0.4 + wR * 0.6, 3850, 0.68) * envSlap * 0.72;
      dryL[i] = hpOutL(lpOutL(sL));
      dryR[i] = hpOutR(lpOutR(sR));
    }

    // 28 granulated jets split across primary crown eruption (0.03..0.40s) + secondary Worthington geyser (0.20..0.58s)
    for (let j = 0; j < 18; j++) {
      const st = 0.005 + Math.pow(rand(), 1.2) * 0.34;
      const dur = 0.040 + rand() * 0.12;
      addGranularWaterJet(dryL, dryR, sr, rand, st, dur, 160 + rand() * 900, 3800 + rand() * 6700, 0.18 + rand() * 0.20, rand() * 1.6 - 0.8);
    }
    for (let j = 0; j < 10; j++) {
      const st = 0.20 + rand() * 0.36;
      const dur = 0.045 + rand() * 0.11;
      addGranularWaterJet(dryL, dryR, sr, rand, st, dur, 220 + rand() * 1000, 3400 + rand() * 6000, 0.14 + rand() * 0.16, rand() * 1.5 - 0.75);
    }

    // 320 power-law bubbles (110..7200 Hz, gently balanced under foam & return-droplet shower)
    addPowerLawBubbleCloud(dryL, dryR, sr, rand, 0.015, 0.78, 180, 110, 620, 0.016, 0.050, 1.25);
    addPowerLawBubbleCloud(dryL, dryR, sr, rand, 0.020, 0.82, 140, 620, 7200, 0.009, 0.030, 1.45);

    // 70..85 heavy & light falling rain droplets (240..1350 ms, 800..5500 Hz)
    const numDrops = 70 + Math.floor(rand() * 16);
    for (let d = 0; d < numDrops; d++) {
      const dt = 0.24 + Math.pow(rand(), 1.08) * 1.11;
      const f0 = 800 + rand() * 4700;
      addDropletImpact(dryL, dryR, sr, rand, dt, f0, 0.022 + rand() * 0.050, rand() * 1.7 - 0.85);
    }

    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.18, rt60: 0.44, erWet: 0.64, hfDampHz: 5200, preDelayMs: 2.5
    });
    normalizeToPeak(outL, outR, 0.86);
    writeStereoWav(path.join(audioDir, `S_WaterSplash_Heavy_0${v}.wav`), outL, outR, sr);
  }

  // 8) Water Splash Exit (01..03, 1.05s) — upward surface-tension release + streaming leg-runoff drips
  for (let v = 1; v <= 3; v++) {
    const rand = seeded(5500 + v * 499);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const frames = Math.floor(sr * 1.05);
    const dryL = new Float32Array(frames);
    const dryR = new Float32Array(frames);
    const bpL = makeBandpass(sr), bpR = makeBandpass(sr);
    const lpOutL = makeLowpass(sr, 9800), lpOutR = makeLowpass(sr, 9800);
    const hpOutL = makeHighpass(sr, 58), hpOutR = makeHighpass(sr, 58);

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const pL = pinkL(), pR = pinkR();
      const env = Math.min(1, t / 0.018) * Math.exp(-t * 9.5);
      const sweepF = 180 + Math.min(1, t * 4.2) * 340;
      dryL[i] = hpOutL(lpOutL(bpL(pL, sweepF, 1.25) * env * 0.88));
      dryR[i] = hpOutR(lpOutR(bpR(pR, sweepF + 18, 1.25) * env * 0.88));
    }

    // 45 mid bubbles (280..1500 Hz)
    addPowerLawBubbleCloud(dryL, dryR, sr, rand, 0.012, 0.24, 45, 280, 1500, 0.014, 0.042, 1.2);
    // Light surface release spray
    for (let j = 0; j < 7; j++) {
      addGranularWaterJet(dryL, dryR, sr, rand, 0.02 + rand() * 0.14, 0.03 + rand() * 0.06, 900, 4800, 0.08 + rand() * 0.08, rand() * 1.1 - 0.55);
    }
    // 48..62 streaming leg-runoff water drips (75..780 ms, dense early stream tapering to individual plinks!)
    const numDrops = 48 + Math.floor(rand() * 15);
    for (let d = 0; d < numDrops; d++) {
      const dt = 0.075 + Math.pow(rand(), 1.45) * 0.705;
      const f0 = 1000 + rand() * 4400;
      addDropletImpact(dryL, dryR, sr, rand, dt, f0, 0.024 + rand() * 0.040, rand() * 1.3 - 0.65);
    }

    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.14, rt60: 0.34, erWet: 0.58, hfDampHz: 5200, preDelayMs: 2.5
    });
    normalizeToPeak(outL, outR, 0.68);
    writeStereoWav(path.join(audioDir, `S_WaterSplash_Exit_0${v}.wav`), outL, outR, sr);
  }

  // 9) Continuous Wading Loop (8.0s seamless loop — gentle wake + ~480 clustered wake bubbles + surface sparkle)
  {
    const rand = seeded(6607);
    const pinkL = makePinkNoise(rand), pinkR = makePinkNoise(rand);
    const dur = 8.0;
    const frames = Math.floor(sr * dur);
    const dryL = new Float32Array(frames);
    const dryR = new Float32Array(frames);
    const bpLowL = makeBandpass(sr), bpLowR = makeBandpass(sr);
    const bpSparkL = makeBandpass(sr), bpSparkR = makeBandpass(sr);
    const lpL = makeLowpass(sr, 7600), lpR = makeLowpass(sr, 7600);
    const hpL = makeHighpass(sr, 52), hpR = makeHighpass(sr, 52);

    for (let i = 0; i < frames; i++) {
      const t = i / sr;
      const w = (2 * Math.PI * t) / dur;
      const pL = pinkL(), pR = pinkR();
      // Multi-eddy integer-cycle modulation (seamless!)
      const eddyL = 0.68 + 0.16 * Math.sin(w * 3 + 0.4) + 0.10 * Math.cos(w * 7 + 1.2) + 0.07 * Math.sin(w * 11 + 2.1);
      const eddyR = 0.68 + 0.16 * Math.cos(w * 3 + 0.9) + 0.10 * Math.sin(w * 6 + 2.3) + 0.07 * Math.cos(w * 10 + 0.5);
      const fLow = 185 + Math.sin(w * 5) * 65 + Math.cos(w * 9) * 35;
      const fSpark = 3400 + Math.sin(w * 7 + 0.3) * 1200;
      const lowL = bpLowL(pL, fLow, 0.92) * eddyL * 0.62;
      const lowR = bpLowR(pR, fLow + 14, 0.92) * eddyR * 0.62;
      const spkL = bpSparkL(pL, fSpark, 0.78) * eddyL * 0.10;
      const spkR = bpSparkR(pR, fSpark + 260, 0.78) * eddyR * 0.10;
      dryL[i] = hpL(lpL(lowL + spkL));
      dryR[i] = hpR(lpR(lowR + spkR));
    }

    // Soft granulated surface sparkle (1800..6800 Hz, quiet liquid trickle)
    for (let j = 0; j < 64; j++) {
      const st = rand() * dur;
      addGranularWaterJet(dryL, dryR, sr, rand, st, 0.06 + rand() * 0.14, 1800, 6800, 0.025 + rand() * 0.032, rand() * 1.4 - 0.7, true);
    }

    // ~480 clustered wrap-safe wake bubbles (340..5400 Hz)
    addPowerLawBubbleCloud(dryL, dryR, sr, rand, 0, dur, 480, 340, 5400, 0.008, 0.026, 1.0, true);

    const [outL, outR] = applyNatatoriumReverb(dryL, dryR, sr, {
      wet: 0.14, rt60: 0.35, erWet: 0.55, hfDampHz: 5000, preDelayMs: 2.0, wrapLoop: true
    });
    finalizeSeamlessLoop(outL, outR, sr, 0.56);
    writeStereoWav(path.join(audioDir, 'S_WaterWade_Loop.wav'), outL, outR, sr);
  }

  console.log('Generated 44 realistic water, splash & barefoot porcelain audio WAV files (48 total with ambiences)');
}

const audioOnly = process.argv.includes('--audio-only');
const meshesOnly = process.argv.includes('--meshes-only');
if (meshesOnly) {
  buildAllMeshes();
  console.log('Meshes-only UE5 raw assets ready in:', outRoot);
} else {
  if (!audioOnly) {
    generatePorcelain();
    generatePlaster();
    generateCloudSea();
    generatePoolMosaic();
    generateWaterMaps();
    writeDrainGrateNormal();
    buildAllMeshes();
  }
  generateAmbienceWav();
  generateWaterAndTileAudio();
  console.log(audioOnly ? 'Audio-only UE5 raw assets ready in:' : 'All UE5 raw assets ready in:', outRoot);
}
