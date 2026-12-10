#!/usr/bin/env node
// Compute world-space bounds for every (object, component, count) bucket by
// unioning the four size variants. GLBs are stored Z-up; bounds are returned in
// the viewer's Y-up frame (rotation X = -90 deg) so the browser can frame the
// shared camera directly.
//
// usage: node scripts/editing_bounds.mjs <jobs.json> <out.json>
// jobs.json: { "<object>|<c>-<n>": ["/abs/a.glb", ...], ... }

import { readFile, writeFile } from 'node:fs/promises';
import { NodeIO, getBounds } from '@gltf-transform/core';

const [, , jobsPath, outPath] = process.argv;
if (!jobsPath || !outPath) {
  console.error('usage: editing_bounds.mjs <jobs.json> <out.json>');
  process.exit(2);
}

const jobs = JSON.parse(await readFile(jobsPath, 'utf8'));
const io = new NodeIO();
const frames = {};

for (const [key, paths] of Object.entries(jobs)) {
  const min = [Infinity, Infinity, Infinity];
  const max = [-Infinity, -Infinity, -Infinity];
  for (const path of paths) {
    const doc = await io.read(path);
    for (const scene of doc.getRoot().listScenes()) {
      for (const node of scene.listChildren()) {
        const b = getBounds(node);
        for (let i = 0; i < 3; i += 1) {
          if (b.min[i] < min[i]) min[i] = b.min[i];
          if (b.max[i] > max[i]) max[i] = b.max[i];
        }
      }
    }
  }
  // Z-up -> Y-up: (x, y, z) -> (x, z, -y)
  const yMin = [min[0], min[2], -max[1]];
  const yMax = [max[0], max[2], -min[1]];
  const size = yMax.map((v, i) => v - yMin[i]);
  const center = yMax.map((v, i) => (v + yMin[i]) / 2);
  frames[key] = {
    min: yMin.map((v) => Number(v.toFixed(4))),
    max: yMax.map((v) => Number(v.toFixed(4))),
    center: center.map((v) => Number(v.toFixed(4))),
    size: size.map((v) => Number(v.toFixed(4))),
    radius: Number((Math.max(...size) / 2).toFixed(4)),
  };
}

await writeFile(outPath, `${JSON.stringify({ frames }, null, 1)}\n`);
console.log(`frames: ${Object.keys(frames).length}`);
