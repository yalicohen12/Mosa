// Write .br (quality 11) and .gz (level 9) beside each hashed asset after `vite build` (#75).
// Assets are immutable, so they are compressed once at build time at the highest level instead of on every request;
// the server (app/main.py SPAFiles) serves the best encoding the client accepts. Node's zlib only: no extra dependency.
import { readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { brotliCompressSync, constants, gzipSync } from 'node:zlib'

const dir = new URL('../dist/assets/', import.meta.url).pathname
const COMPRESSIBLE = /\.(js|mjs|css|svg|json|map|txt|wasm)$/
const MIN_BYTES = 1024

let raw = 0
let br = 0
for (const name of readdirSync(dir)) {
  const path = join(dir, name)
  if (!COMPRESSIBLE.test(name) || statSync(path).size < MIN_BYTES) continue
  const buf = readFileSync(path)
  const b = brotliCompressSync(buf, { params: { [constants.BROTLI_PARAM_QUALITY]: 11, [constants.BROTLI_PARAM_SIZE_HINT]: buf.length } })
  writeFileSync(`${path}.br`, b)
  writeFileSync(`${path}.gz`, gzipSync(buf, { level: 9 }))
  raw += buf.length
  br += b.length
}
console.log(`precompress: ${(raw / 1024).toFixed(0)} kB of assets -> ${(br / 1024).toFixed(0)} kB brotli`)
