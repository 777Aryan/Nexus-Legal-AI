import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { gzipSync } from "node:zlib";

const assets = new URL("../public/pdfjs/", import.meta.url);
const chunks = new URL("chunks/", assets);
const chunkBytes = 48 * 1024;
await mkdir(chunks, { recursive: true });

const manifest = {};
for (const [name, file] of [["main", "pdf.min.mjs"], ["worker", "pdf.worker.min.mjs"]]) {
  const compressed = gzipSync(await readFile(new URL(file, assets)), { level: 9 });
  const version = createHash("sha256").update(compressed).digest("hex").slice(0, 16);
  const parts = [];
  for (let offset = 0; offset < compressed.length; offset += chunkBytes) {
    const part = compressed.subarray(offset, offset + chunkBytes);
    const filename = `${name}-${version}-${parts.length}.bin`;
    await writeFile(new URL(filename, chunks), part);
    parts.push({ filename, bytes: part.length });
  }
  manifest[name] = parts;
}

await writeFile(new URL("manifest.json", chunks), JSON.stringify(manifest));
