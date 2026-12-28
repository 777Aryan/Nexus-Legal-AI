import { loadPdfAssets } from "./pdf-assets";

interface BrowserPdf {
  GlobalWorkerOptions: { workerSrc: string };
  getDocument(options: { data: Uint8Array; isEvalSupported: boolean; stopAtErrors: boolean }): {
    destroy(): Promise<void>;
    promise: Promise<{
      numPages: number;
      getPage(pageNumber: number): Promise<{
        getTextContent(): Promise<{ items: ({ str: string; hasEOL: boolean } | object)[] }>;
      }>;
    }>;
  };
}

const maxChars = 12_000;
const maxPdfPages = 10;

export async function attachmentExcerpt(file: File) {
  if (/\.txt$/i.test(file.name)) {
    const text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
    if (text.includes("\u0000")) throw new Error("This file does not appear to be plain text.");
    return { text: Array.from(text).slice(0, maxChars).join("") };
  }

  // The original modules remain available for browsers without native gzip decoding.
  const assets = typeof DecompressionStream === "function" ? await loadPdfAssets() : null;
  const moduleUrl = assets ? URL.createObjectURL(assets.main) : "/pdfjs/pdf.min.mjs";
  const workerUrl = assets ? URL.createObjectURL(assets.worker) : "/pdfjs/pdf.worker.min.mjs";
  let task: ReturnType<BrowserPdf["getDocument"]> | undefined;
  try {
    const pdfjs: BrowserPdf = await import(/* webpackIgnore: true */ /* turbopackIgnore: true */ moduleUrl);
    pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;
    task = pdfjs.getDocument({
      data: new Uint8Array(await file.arrayBuffer()),
      isEvalSupported: false,
      stopAtErrors: true,
    });
    const document = await task.promise;
    let text = "";
    let pagesRead = 0;
    for (let i = 1; i <= Math.min(maxPdfPages, document.numPages) && text.length < maxChars; i++) {
      const page = await document.getPage(i);
      const content = await page.getTextContent();
      text += content.items.map((item) => "str" in item && "hasEOL" in item ? item.str + (item.hasEOL ? "\n" : " ") : "").join("");
      text += "\n\n";
      pagesRead = i;
    }
    return { text: text.slice(0, maxChars), pages_read: pagesRead, total_pages: document.numPages };
  } finally {
    try {
      await task?.destroy();
    } finally {
      if (assets) {
        URL.revokeObjectURL(moduleUrl);
        URL.revokeObjectURL(workerUrl);
      }
    }
  }
}
