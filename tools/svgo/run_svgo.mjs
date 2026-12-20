#!/usr/bin/env node
/**
 * Persistent / batched JSON-lines worker for SVGO v4.1.0 and experimental @oxvg/napi v0.0.10.
 *
 * Protocol (stdin -> stdout, one JSON object per line):
 * Request:  { "id": ..., "tool": "svgo" | "oxvg", "mode": "svgo_p3" | "svgo_aggressive" | "svgo_strip_data" | "svgo_p0".."svgo_p4" | "iso_merge_paths" | "oxvg_default", "svg": "..." }
 * Response: { "id": ..., "ok": true, "svg": "..." } or { "id": ..., "ok": false, "error": "..." }
 */
import readline from 'readline';
import { optimize } from 'svgo';
import * as oxvg from '@oxvg/napi';

function buildSvgoConfig(mode) {
  switch (mode) {
    case 'svgo_p3':
      return { multipass: false, floatPrecision: 3, plugins: ['preset-default'] };
    case 'svgo_p0':
      return { multipass: false, floatPrecision: 0, plugins: ['preset-default'] };
    case 'svgo_p1':
      return { multipass: false, floatPrecision: 1, plugins: ['preset-default'] };
    case 'svgo_p2':
      return { multipass: false, floatPrecision: 2, plugins: ['preset-default'] };
    case 'svgo_p4':
      return { multipass: false, floatPrecision: 4, plugins: ['preset-default'] };
    case 'svgo_aggressive':
      return {
        multipass: true,
        floatPrecision: 2,
        plugins: [
          {
            name: 'preset-default',
            params: {
              overrides: {
                mergePaths: { force: true, floatPrecision: 2 },
                convertShapeToPath: { convertArcs: true },
                convertPathData: { floatPrecision: 2 },
                cleanupNumericValues: { floatPrecision: 2 },
              },
            },
          },
        ],
      };
    case 'svgo_strip_data':
      return {
        multipass: false,
        floatPrecision: 3,
        plugins: [
          'preset-default',
          { name: 'removeAttrs', params: { attrs: 'data-.*' } },
        ],
      };
    case 'iso_merge_paths':
      return {
        multipass: false,
        plugins: [{ name: 'mergePaths', params: { force: true } }],
      };
    default:
      throw new Error(`Unknown SVGO mode: ${mode}`);
  }
}

function handleRequest(req) {
  const { id, tool, mode, svg } = req;
  try {
    let out;
    if (tool === 'oxvg' || mode === 'oxvg_default') {
      const fn = typeof oxvg.optimise === 'function' ? oxvg.optimise : oxvg.default?.optimise;
      if (!fn) throw new Error('oxvg.optimise unavailable');
      out = fn(svg);
    } else {
      const cfg = buildSvgoConfig(mode);
      out = optimize(svg, cfg).data;
    }
    return { id, ok: true, svg: out };
  } catch (err) {
    return { id, ok: false, error: String(err && err.message ? err.message : err) };
  }
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on('line', (line) => {
  if (!line.trim()) return;
  let req;
  try {
    req = JSON.parse(line);
  } catch (e) {
    process.stdout.write(JSON.stringify({ id: null, ok: false, error: 'Invalid JSON' }) + '\n');
    return;
  }
  const resp = handleRequest(req);
  process.stdout.write(JSON.stringify(resp) + '\n');
});
