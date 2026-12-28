const base = "/pdfjs/chunks/";

type Part = { filename: string; bytes: number };
type Manifest = { main: Part[]; worker: Part[] };

async function fetchAsset<T>(filename: string, read: (response: Response) => Promise<T>): Promise<T> {
  for (let attempt = 0; attempt < 3; attempt++) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 18_000);
    try {
      const response = await fetch(base + filename, {
        mode: "same-origin",
        redirect: "error",
        signal: controller.signal,
        cache: attempt === 0 ? "default" : "reload",
      });
      if (!response.ok) throw new Error(`PDF asset returned ${response.status}`);
      return await read(response);
    } catch {
      if (attempt === 2) throw new Error("The PDF reader could not finish downloading. Try summarizing the file again.");
    } finally {
      clearTimeout(timeout);
    }
  }
  throw new Error("The PDF reader is unavailable.");
}

async function unpack(parts: Part[]) {
  const buffers = await Promise.all(parts.map(({ filename, bytes }) =>
    fetchAsset(filename, async (response) => {
      const data = await response.arrayBuffer();
      if (data.byteLength !== bytes) throw new Error("Incomplete PDF reader download");
      return data;
    }),
  ));
  const stream = new Blob(buffers).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Blob([await new Response(stream).arrayBuffer()], { type: "text/javascript" });
}

let pendingAssets: Promise<{ main: Blob; worker: Blob }> | undefined;

export function loadPdfAssets() {
  pendingAssets ??= (async () => {
    const manifest = await fetchAsset("manifest.json", (response) => response.json() as Promise<Manifest>);
    const [main, worker] = await Promise.all([unpack(manifest.main), unpack(manifest.worker)]);
    return { main, worker };
  })().catch((error: unknown) => {
    pendingAssets = undefined;
    throw error;
  });
  return pendingAssets;
}
