import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const audioDir = path.resolve(__dirname, '..', 'UE5_PoolCore', 'RawAssets', 'Audio');
const srcDir = path.join(audioDir, 'Sources_CC0');

// ---------------- WAV Reader / Writer (48 kHz 16-bit Stereo PCM) ----------------
function readWavStereo48k(filePath) {
  const b = fs.readFileSync(filePath);
  let off = 12;
  let sr = 48000, ch = 2, bits = 16, dataOff = 44, dataSize = b.length - 44;
  while (off + 8 <= b.length) {
    const id = b.toString('ascii', off, off + 4);
    const sz = b.readUInt32LE(off + 4);
    if (id === 'fmt ') {
      ch = b.readUInt16LE(off + 10);
      sr = b.readUInt32LE(off + 12);
      bits = b.readUInt16LE(off + 22);
    } else if (id === 'data') {
      dataOff = off + 8;
      dataSize = Math.min(sz, b.length - dataOff);
      break;
    }
    off += 8 + sz + (sz % 2);
  }
  if (sr !== 48000 || bits !== 16 || (ch !== 1 && ch !== 2)) {
    throw new Error(`Unsupported WAV format in ${path.basename(filePath)}: ${sr}Hz ${ch}ch ${bits}bit`);
  }
  const bytesPerFrame = ch * 2;
  const frames = Math.floor(dataSize / bytesPerFrame);
  const L = new Float32Array(frames);
  const R = new Float32Array(frames);
  for (let i = 0; i < frames; i++) {
    const idx = dataOff + i * bytesPerFrame;
    const l = b.readInt16LE(idx) / 32768.0;
    const r = ch === 2 ? b.readInt16LE(idx + 2) / 32768.0 : l;
    L[i] = l;
    R[i] = r;
  }
  return { L, R, sr, frames };
}

function writeStereoWav(filePath, lBuf, rBuf, sr = 48000) {
  const frames = lBuf.length;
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
    const l = Math.max(-1, Math.min(1, lBuf[i]));
    const r = Math.max(-1, Math.min(1, rBuf[i]));
    wav.writeInt16LE(Math.round(l * 32767), 44 + i * 4);
    wav.writeInt16LE(Math.round(r * 32767), 46 + i * 4);
  }
  fs.writeFileSync(filePath, wav);
}

// ---------------- RBJ Biquad Filters (Calm Indoor POOLS Mastering) ----------------
function makeBiquad(sr, type, freq, q = 0.707, gainDb = 0) {
  const f = Math.max(10, Math.min(freq, sr * 0.46));
  const w0 = (2 * Math.PI * f) / sr;
  const cosw = Math.cos(w0);
  const sinw = Math.sin(w0);
  const alpha = sinw / (2 * Math.max(0.1, q));
  const A = Math.pow(10, gainDb / 40);
  let b0 = 1, b1 = 0, b2 = 0, a0 = 1, a1 = 0, a2 = 0;

  if (type === 'highpass') {
    b0 = (1 + cosw) * 0.5; b1 = -(1 + cosw); b2 = (1 + cosw) * 0.5;
    a0 = 1 + alpha; a1 = -2 * cosw; a2 = 1 - alpha;
  } else if (type === 'peaking') {
    b0 = 1 + alpha * A; b1 = -2 * cosw; b2 = 1 - alpha * A;
    a0 = 1 + alpha / A; a1 = -2 * cosw; a2 = 1 - alpha / A;
  } else if (type === 'highshelf') {
    const sqA = Math.sqrt(A);
    const twoSqAa = 2 * sqA * alpha;
    b0 = A * ((A + 1) + (A - 1) * cosw + twoSqAa);
    b1 = -2 * A * ((A - 1) + (A + 1) * cosw);
    b2 = A * ((A + 1) + (A - 1) * cosw - twoSqAa);
    a0 = (A + 1) - (A - 1) * cosw + twoSqAa;
    a1 = 2 * ((A - 1) - (A + 1) * cosw);
    a2 = (A + 1) - (A - 1) * cosw - twoSqAa;
  } else if (type === 'lowpass') {
    b0 = (1 - cosw) * 0.5; b1 = 1 - cosw; b2 = (1 - cosw) * 0.5;
    a0 = 1 + alpha; a1 = -2 * cosw; a2 = 1 - alpha;
  }

  const nb0 = b0 / a0, nb1 = b1 / a0, nb2 = b2 / a0;
  const na1 = a1 / a0, na2 = a2 / a0;
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
  return (x) => {
    const y = nb0 * x + nb1 * x1 + nb2 * x2 - na1 * y1 - na2 * y2;
    x2 = x1; x1 = x; y2 = y1; y1 = y;
    return y;
  };
}

// 8-tap glazed-ceramic indoor swimming-pool early reflection (~14%, 9–44 ms, stereo L/R ceramic shimmer, no muddy tail)
function addSubtleNearFieldEarlyRef(L, R, sr) {
  const frames = L.length;
  const outL = new Float32Array(frames);
  const outR = new Float32Array(frames);
  const taps = [
    { ms: 9.2,  gL: 0.068, gR: 0.032 },
    { ms: 13.4, gL: 0.028, gR: 0.064 },
    { ms: 17.8, gL: 0.050, gR: 0.028 },
    { ms: 22.1, gL: 0.026, gR: 0.048 },
    { ms: 27.6, gL: 0.038, gR: 0.022 },
    { ms: 32.9, gL: 0.020, gR: 0.036 },
    { ms: 38.5, gL: 0.028, gR: 0.018 },
    { ms: 43.8, gL: 0.016, gR: 0.026 }
  ];
  for (let i = 0; i < frames; i++) {
    let eL = 0, eR = 0;
    for (const tap of taps) {
      const d = Math.floor(tap.ms * 0.001 * sr);
      if (i >= d) {
        eL += L[i - d] * tap.gL + R[i - d] * tap.gR * 0.42;
        eR += R[i - d] * tap.gR + L[i - d] * tap.gL * 0.42;
      }
    }
    outL[i] = L[i] + eL;
    outR[i] = R[i] + eR;
  }
  return [outL, outR];
}

function sliceAndMaster(src, startSec, endSec, opts = {}) {
  const {
    hpfHz = 60,
    warmFreq = 300,
    warmDb = 1.5,
    hsFreq = 6800,
    hsDb = -2.2,
    lpHz = 14000,
    fadeInMs = 10,
    fadeOutMs = 140,
    earlyRef = true,
    stereoTrim = 1.0
  } = opts;

  const sr = src.sr;
  const s0 = Math.max(0, Math.floor(startSec * sr));
  const s1 = Math.min(src.frames, Math.floor(endSec * sr));
  const len = Math.max(128, s1 - s0);
  let L = new Float32Array(len);
  let R = new Float32Array(len);

  const hpL = makeBiquad(sr, 'highpass', hpfHz, 0.707);
  const hpR = makeBiquad(sr, 'highpass', hpfHz, 0.707);
  const pkL = makeBiquad(sr, 'peaking', warmFreq, 0.70, warmDb);
  const pkR = makeBiquad(sr, 'peaking', warmFreq, 0.70, warmDb);
  const hsL = makeBiquad(sr, 'highshelf', hsFreq, 0.707, hsDb);
  const hsR = makeBiquad(sr, 'highshelf', hsFreq, 0.707, hsDb);
  const lpL = makeBiquad(sr, 'lowpass', lpHz, 0.707);
  const lpR = makeBiquad(sr, 'lowpass', lpHz, 0.707);

  for (let i = 0; i < len; i++) {
    let l = lpL(hsL(pkL(hpL(src.L[s0 + i]))));
    let r = lpR(hsR(pkR(hpR(src.R[s0 + i]))));
    if (stereoTrim !== 1.0) {
      const mid = 0.5 * (l + r);
      const side = 0.5 * (l - r) * stereoTrim;
      l = mid + side;
      r = mid - side;
    }
    L[i] = l;
    R[i] = r;
  }

  // Remove residual DC
  let mL = 0, mR = 0;
  for (let i = 0; i < len; i++) { mL += L[i]; mR += R[i]; }
  mL /= len; mR /= len;
  for (let i = 0; i < len; i++) { L[i] -= mL; R[i] -= mR; }

  // Smooth raised-cosine fade-in & fade-out
  const fi = Math.min(Math.floor(len * 0.25), Math.floor(fadeInMs * 0.001 * sr));
  const fo = Math.min(Math.floor(len * 0.45), Math.floor(fadeOutMs * 0.001 * sr));
  for (let i = 0; i < fi; i++) {
    const w = 0.5 * (1 - Math.cos((Math.PI * i) / fi));
    L[i] *= w;
    R[i] *= w;
  }
  for (let i = 0; i < fo; i++) {
    const w = 0.5 * (1 + Math.cos((Math.PI * i) / fo));
    L[len - fo + i] *= w;
    R[len - fo + i] *= w;
  }

  if (earlyRef) {
    [L, R] = addSubtleNearFieldEarlyRef(L, R, sr);
    // Keep exact zero tail at end after early reflections
    const tail = Math.min(64, Math.floor(len * 0.1));
    for (let i = 0; i < tail; i++) {
      const w = i / tail;
      L[len - 1 - i] *= w;
      R[len - 1 - i] *= w;
    }
  }

  return { L, R, sr };
}

function calcStats(L, R) {
  let pk = 0, sq = 0;
  for (let i = 0; i < L.length; i++) {
    const a = Math.abs(L[i]), b = Math.abs(R[i]);
    if (a > pk) pk = a;
    if (b > pk) pk = b;
    sq += (L[i] * L[i] + R[i] * R[i]) * 0.5;
  }
  return { pk, rms: Math.sqrt(sq / L.length) };
}

// Transparent soft-knee peak limiter (preserves natural transient crispness while lifting liquid water body RMS)
function softLimit(x, thresh, ceiling) {
  const ax = Math.abs(x);
  if (ax <= thresh) return x;
  const sign = x < 0 ? -1 : 1;
  const knee = Math.max(1e-4, ceiling - thresh);
  return sign * (thresh + knee * Math.tanh((ax - thresh) / knee));
}

// RMS-aware normalization across a variation group with transparent soft-knee limiter (no harsh clipping, even loudness)
function normalizeGroup(items, targetRms, maxPeak) {
  const thresh = maxPeak * 0.62;
  for (const it of items) {
    // Iterative gain convergence so post-limiter RMS hits targetRms cleanly
    let { rms } = calcStats(it.L, it.R);
    let gain = rms > 1e-6 ? targetRms / rms : 1.0;
    let outL = new Float32Array(it.L.length);
    let outR = new Float32Array(it.R.length);
    for (let iter = 0; iter < 5; iter++) {
      gain = Math.min(gain, 14.0);
      for (let i = 0; i < it.L.length; i++) {
        outL[i] = softLimit(it.L[i] * gain, thresh, maxPeak);
        outR[i] = softLimit(it.R[i] * gain, thresh, maxPeak);
      }
      const st = calcStats(outL, outR);
      if (st.rms < 1e-6) break;
      const ratio = targetRms / st.rms;
      if (Math.abs(ratio - 1.0) < 0.03 || (gain >= 14.0 && ratio > 1.0)) break;
      gain *= Math.min(2.2, Math.max(0.5, ratio));
    }
    it.L = outL;
    it.R = outR;
    const st = calcStats(it.L, it.R);
    writeStereoWav(path.join(audioDir, it.outName), it.L, it.R, it.sr);
    console.log(
      it.outName.padEnd(28),
      (it.L.length / it.sr).toFixed(2) + 's',
      'pk=' + st.pk.toFixed(2),
      'rms=' + st.rms.toFixed(3),
      `[${it.srcLabel}]`
    );
  }
}

// Seamless loop builder with equal-power crossfade, DC removal, and zero-crossing rotation
function buildSeamlessLoop(src, startSec, loopDurSec, xfadeSec, targetPeak, opts = {}) {
  const sr = src.sr;
  const loopFrames = Math.floor(loopDurSec * sr);
  const xfFrames = Math.floor(xfadeSec * sr);
  const totalSec = loopDurSec + xfadeSec;
  const raw = sliceAndMaster(src, startSec, startSec + totalSec, {
    ...opts,
    fadeInMs: 0,
    fadeOutMs: 0,
    earlyRef: false
  });
  if (raw.L.length < loopFrames + xfFrames) {
    throw new Error(`Source too short for loop: need ${loopFrames + xfFrames}, got ${raw.L.length}`);
  }
  const L = new Float32Array(loopFrames);
  const R = new Float32Array(loopFrames);
  for (let i = 0; i < loopFrames; i++) {
    L[i] = raw.L[i];
    R[i] = raw.R[i];
  }
  // Equal-power crossfade tail into head
  for (let i = 0; i < xfFrames; i++) {
    const k = i / xfFrames;
    const wA = Math.sin(k * Math.PI * 0.5);
    const wB = Math.cos(k * Math.PI * 0.5);
    L[i] = raw.L[i] * wA + raw.L[loopFrames + i] * wB;
    R[i] = raw.R[i] * wA + raw.R[loopFrames + i] * wB;
  }

  // DC removal
  let mL = 0, mR = 0;
  for (let i = 0; i < loopFrames; i++) { mL += L[i]; mR += R[i]; }
  mL /= loopFrames; mR /= loopFrames;
  for (let i = 0; i < loopFrames; i++) { L[i] -= mL; R[i] -= mR; }

  // RMS-targeted soft-limited leveling (prevents a single wave crest from suppressing the whole wading bed)
  const targetRms = opts.targetRms ?? (targetPeak * 0.14);
  const thresh = targetPeak * 0.58;
  let { rms } = calcStats(L, R);
  let g = rms > 1e-6 ? targetRms / rms : 1.0;
  for (let iter = 0; iter < 4; iter++) {
    g = Math.min(g, 10.0);
    let sumSq = 0;
    for (let i = 0; i < loopFrames; i++) {
      const sl = softLimit(L[i] * g, thresh, targetPeak);
      const sr2 = softLimit(R[i] * g, thresh, targetPeak);
      sumSq += 0.5 * (sl * sl + sr2 * sr2);
    }
    const curRms = Math.sqrt(sumSq / loopFrames);
    if (curRms < 1e-6 || Math.abs(targetRms / curRms - 1.0) < 0.03) break;
    g *= Math.min(2.0, Math.max(0.5, targetRms / curRms));
  }
  for (let i = 0; i < loopFrames; i++) {
    L[i] = softLimit(L[i] * g, thresh, targetPeak);
    R[i] = softLimit(R[i] * g, thresh, targetPeak);
  }

  // Find zero-crossing seam inside first 1 second and circularly rotate
  const searchLen = Math.min(loopFrames, sr);
  let bestIdx = 0, bestScore = Infinity;
  for (let i = 0; i < searchLen; i++) {
    const prev = (i + loopFrames - 1) % loopFrames;
    const sc = Math.abs(L[i]) + Math.abs(R[i]) + Math.abs(L[prev]) + Math.abs(R[prev]);
    if (sc < bestScore) { bestScore = sc; bestIdx = i; }
  }
  const outL = new Float32Array(loopFrames);
  const outR = new Float32Array(loopFrames);
  for (let i = 0; i < loopFrames; i++) {
    const srcIdx = (i + bestIdx) % loopFrames;
    outL[i] = L[srcIdx];
    outR[i] = R[srcIdx];
  }
  // Tiny 48-sample guard taper so |s0| & |sE| are exact zero
  const guard = 48;
  for (let i = 0; i < guard; i++) {
    const w = i / guard;
    outL[i] *= w; outR[i] *= w;
    outL[loopFrames - 1 - i] *= w; outR[loopFrames - 1 - i] *= w;
  }
  return { L: outL, R: outR, sr };
}

// ---------------- Load Verified CC0 Field Recordings ----------------
console.log('Loading verified CC0 WAV sources from:', srcDir);
const bruno = readWavStereo48k(path.join(srcDir, 'fs_553863_bruno_auzet_deep_water_footsteps_wav_by_bruno_auzet.wav'));
const bia = readWavStereo48k(path.join(srcDir, 'fs_583756_Bia12_wet_footsteps_mp3_by_Bia12.wav'));
const pool = readWavStereo48k(path.join(srcDir, 'fs_530158_tbsounddesigns_POOL_SWIMMING_R-L_by_tbsounddesigns.wav'));
const speedy = readWavStereo48k(path.join(srcDir, 'fs_235725_speedygonzo_Water_splash_wav_by_speedygonzo.wav'));
const river = readWavStereo48k(path.join(srcDir, 'fs_321594_macdaddyno1_Wading_in_a_shallow_river_by_macdaddyno1.wav'));

const c869 = readWavStereo48k(path.join(srcDir, 'fs_861369_ChristopherJngs_Splashing_Footsteps_Shallow_Water_by_Christopher.wav'));
const c870 = readWavStereo48k(path.join(srcDir, 'fs_861370_ChristopherJngs_Splashing_Stomps_Impacts_Shallow_Water_by_Christ.wav'));

// Crisp indoor POOLS-style EQ presets (foreground clarity + glazed-ceramic early reflection)
const shallowEq = { hpfHz: 75, warmFreq: 320, warmDb: 1.5, hsFreq: 8500, hsDb: -1.2, lpHz: 15500, fadeInMs: 8, fadeOutMs: 150, earlyRef: true, stereoTrim: 0.90 };
const deepEq = { hpfHz: 55, warmFreq: 220, warmDb: 2.0, hsFreq: 7500, hsDb: -1.8, lpHz: 14000, fadeInMs: 10, fadeOutMs: 170, earlyRef: true, stereoTrim: 0.92 };
const splashEq = { hpfHz: 55, warmFreq: 260, warmDb: 1.8, hsFreq: 8000, hsDb: -1.5, lpHz: 15500, fadeInMs: 8, fadeOutMs: 200, earlyRef: true, stereoTrim: 0.95 };
const exitEq = { hpfHz: 72, warmFreq: 320, warmDb: 1.2, hsFreq: 8200, hsDb: -1.4, lpHz: 15500, fadeInMs: 8, fadeOutMs: 160, earlyRef: true, stereoTrim: 0.88 };

// 1) Shallow Water Steps (01..08) — 8 strictly non-overlapping, crystal-clear real liquid water footsteps (c869 + c870, ZERO mud/overlap!)
const shallowSpecs = [
  { outName: 'S_WaterStep_Shallow_01.wav', src: c869, s: 0.65, e: 1.32, label: 'c869 0.65-1.32' },
  { outName: 'S_WaterStep_Shallow_02.wav', src: c869, s: 2.28, e: 3.25, label: 'c869 2.28-3.25' },
  { outName: 'S_WaterStep_Shallow_03.wav', src: c869, s: 3.90, e: 4.95, label: 'c869 3.90-4.95' },
  { outName: 'S_WaterStep_Shallow_04.wav', src: c869, s: 5.08, e: 6.08, label: 'c869 5.08-6.08' },
  { outName: 'S_WaterStep_Shallow_05.wav', src: c870, s: 2.85, e: 3.80, label: 'c870 2.85-3.80' },
  { outName: 'S_WaterStep_Shallow_06.wav', src: c870, s: 5.55, e: 6.55, label: 'c870 5.55-6.55' },
  { outName: 'S_WaterStep_Shallow_07.wav', src: c870, s: 8.20, e: 9.20, label: 'c870 8.20-9.20' },
  { outName: 'S_WaterStep_Shallow_08.wav', src: c870, s: 15.10, e: 16.05, label: 'c870 15.10-16.05' }
];
normalizeGroup(
  shallowSpecs.map(sp => ({ ...sliceAndMaster(sp.src, sp.s, sp.e, shallowEq), outName: sp.outName, srcLabel: sp.label })),
  0.105,
  0.86
);

// 2) Deep Water Steps (01..08) — richest clean deep wading strides from bruno.auzet (65..95s)
const deepSpecs = [
  { outName: 'S_WaterStep_Deep_01.wav', src: bruno, s: 65.10, e: 66.20, label: 'bruno 65.10-66.20' },
  { outName: 'S_WaterStep_Deep_02.wav', src: bruno, s: 67.55, e: 68.70, label: 'bruno 67.55-68.70' },
  { outName: 'S_WaterStep_Deep_03.wav', src: bruno, s: 70.00, e: 71.15, label: 'bruno 70.00-71.15' },
  { outName: 'S_WaterStep_Deep_04.wav', src: bruno, s: 72.30, e: 73.45, label: 'bruno 72.30-73.45' },
  { outName: 'S_WaterStep_Deep_05.wav', src: bruno, s: 75.00, e: 76.15, label: 'bruno 75.00-76.15' },
  { outName: 'S_WaterStep_Deep_06.wav', src: bruno, s: 77.30, e: 78.45, label: 'bruno 77.30-78.45' },
  { outName: 'S_WaterStep_Deep_07.wav', src: bruno, s: 80.25, e: 81.40, label: 'bruno 80.25-81.40' },
  { outName: 'S_WaterStep_Deep_08.wav', src: bruno, s: 81.45, e: 82.65, label: 'bruno 81.45-82.65' }
];
normalizeGroup(
  deepSpecs.map(sp => ({ ...sliceAndMaster(sp.src, sp.s, sp.e, deepEq), outName: sp.outName, srcLabel: sp.label })),
  0.125,
  0.88
);

// 3) Water Splash Enter (01..04) — stepping into the pool
const enterSpecs = [
  { outName: 'S_WaterSplash_Enter_01.wav', src: bruno, s: 47.48, e: 48.68, label: 'bruno 47.48-48.68' },
  { outName: 'S_WaterSplash_Enter_02.wav', src: bruno, s: 112.65, e: 113.85, label: 'bruno 112.65-113.85' },
  { outName: 'S_WaterSplash_Enter_03.wav', src: pool, s: 4.25, e: 5.45, label: 'pool 4.25-5.45' },
  { outName: 'S_WaterSplash_Enter_04.wav', src: pool, s: 8.42, e: 9.62, label: 'pool 8.42-9.62' }
];
normalizeGroup(
  enterSpecs.map(sp => ({ ...sliceAndMaster(sp.src, sp.s, sp.e, splashEq), outName: sp.outName, srcLabel: sp.label })),
  0.115,
  0.88
);

// 4) Water Splash Heavy (01..03) — jumping / plunging into pool water (clean low-mud real pool + stomp impacts)
const heavySpecs = [
  { outName: 'S_WaterSplash_Heavy_01.wav', src: pool, s: 5.35, e: 7.20, label: 'pool 5.35-7.20' },
  { outName: 'S_WaterSplash_Heavy_02.wav', src: pool, s: 8.38, e: 10.28, label: 'pool 8.38-10.28' },
  { outName: 'S_WaterSplash_Heavy_03.wav', src: c870, s: 12.65, e: 14.55, label: 'c870 12.65-14.55' }
];
normalizeGroup(
  heavySpecs.map(sp => ({ ...sliceAndMaster(sp.src, sp.s, sp.e, splashEq), outName: sp.outName, srcLabel: sp.label })),
  0.145,
  0.90
);

// 5) Water Splash Exit (01..03) — stepping out & crisp water drip-off
const exitSpecs = [
  { outName: 'S_WaterSplash_Exit_01.wav', src: speedy, s: 5.65, e: 6.75, label: 'speedy 5.65-6.75' },
  { outName: 'S_WaterSplash_Exit_02.wav', src: speedy, s: 9.00, e: 10.15, label: 'speedy 9.00-10.15' },
  { outName: 'S_WaterSplash_Exit_03.wav', src: speedy, s: 11.72, e: 12.78, label: 'speedy 11.72-12.78' }
];
normalizeGroup(
  exitSpecs.map(sp => ({ ...sliceAndMaster(sp.src, sp.s, sp.e, exitEq), outName: sp.outName, srcLabel: sp.label })),
  0.095,
  0.84
);

// 6) Smooth Continuous Wading Loop (6.0s equal-power crossfaded real calm pool water movement, no double-step clash!)
const wadeLoop = buildSeamlessLoop(pool, 9.70, 6.0, 0.60, 0.56, {
  hpfHz: 85,
  warmFreq: 250,
  warmDb: 1.0,
  hsFreq: 6500,
  hsDb: -2.0,
  lpHz: 11000,
  stereoTrim: 0.80,
  targetRms: 0.072
});
const wst = calcStats(wadeLoop.L, wadeLoop.R);
writeStereoWav(path.join(audioDir, 'S_WaterWade_Loop.wav'), wadeLoop.L, wadeLoop.R, wadeLoop.sr);
console.log(
  'S_WaterWade_Loop.wav'.padEnd(28),
  (wadeLoop.L.length / wadeLoop.sr).toFixed(2) + 's',
  'pk=' + wst.pk.toFixed(2),
  'rms=' + wst.rms.toFixed(3),
  '[pool 9.70-16.30 loop]'
);

console.log('Successfully generated all 27 real CC0 water WAVs in:', audioDir);
