"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { PDFViewer } from "pdfjs-dist/legacy/web/pdf_viewer.mjs";
import "pdfjs-dist/web/pdf_viewer.css";
import { loadSourceDocument, type Schema } from "../research-authoring/client";
import { WorkbenchButton } from "../workbench/workbench";
import styles from "./source-check.module.css";

/** Read a complete authorised edition. The bookmark stays fixed while the reader scrolls. */
export function BookReader({ id, citation, start, back }: {
  id: string; citation: Schema["SourceCitation"]; start: number; back(): void;
}) {
  const load = useCallback((signal: AbortSignal) => loadSourceDocument(id, citation, signal), [id, citation]);
  return <PdfEditionReader title={citation.title} start={start} startLabel="Cited page" load={load} back={back} />;
}

/** Read verified PDF bytes at a physical starting page with local page navigation. */
export function PdfEditionReader({ title, start, startLabel, load, back }: {
  title: string; start: number; startLabel: string; load(signal: AbortSignal): Promise<Uint8Array>; back(): void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const reader = useRef<PDFViewer | null>(null);
  const [count, setCount] = useState(0);
  const [number, setNumber] = useState(start);
  const [zoom, setZoom] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const element = container.current!;
    const controller = new AbortController();
    const { signal } = controller;
    async function open() {
      // The viewer uses the library initialised by the first import.
      const pdf = await import("pdfjs-dist/legacy/build/pdf.mjs");
      const { EventBus, PDFViewer } = await import("pdfjs-dist/legacy/web/pdf_viewer.mjs");
      if (signal.aborted) return;
      pdf.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/legacy/build/pdf.worker.min.mjs", import.meta.url).href;
      const data = await load(signal);
      if (signal.aborted) return;
      const task = pdf.getDocument({ data, disableWorkerRendering: true, enableXfa: false, useWasm: false });
      signal.addEventListener("abort", () => { void task.destroy(); }, { once: true });
      const doc = await task.promise;
      if (signal.aborted) return;
      if (start < 1 || start > doc.numPages) throw new Error("The requested page is outside this document.");
      const eventBus = new EventBus();
      const options = { container: element, eventBus, abortSignal: signal,
        annotationMode: pdf.AnnotationMode.DISABLE, annotationEditorMode: pdf.AnnotationEditorType.DISABLE };
      const viewer = new PDFViewer(options);
      reader.current = viewer;
      eventBus.on("pagechanging", ({ pageNumber }: { pageNumber: number }) => {
        if (!signal.aborted) setNumber(pageNumber);
      });
      eventBus.on("pagesinit", () => {
        if (signal.aborted) return;
        viewer.currentScaleValue = "page-width";
        viewer.currentPageNumber = start;
        setCount(doc.numPages);
      });
      viewer.setDocument(doc);
    }
    element.focus({ preventScroll: true });
    open().catch(reason => {
      if (!signal.aborted) setError(reason instanceof Error ? reason.message : "Unable to open this PDF.");
    });
    return () => {
      reader.current?.setDocument(null);
      reader.current = null;
      controller.abort();
    };
  }, [load, start]);

  function go(n: number) {
    if (reader.current && Number.isInteger(n) && n >= 1 && n <= count)
      reader.current.currentPageNumber = n;
  }

  return <section>
    <div className={styles.bookTitle}>
      <WorkbenchButton onClick={back}>Back to sources</WorkbenchButton>
      <strong>{title}</strong>
    </div>
    {error ? <p role="alert">{error}</p> : !count ? <p role="status">Loading the full document…</p> :
      <div className={styles.readerControls}>
        <WorkbenchButton disabled={number === 1} onClick={() => go(number - 1)}>Previous</WorkbenchButton>
        <form onSubmit={event => {
          event.preventDefault();
          go(Number(new FormData(event.currentTarget).get("page")));
        }}>
          <label>Page <input key={number} name="page" type="number" required min={1} max={count}
            defaultValue={number} /></label> of {count}
          <WorkbenchButton type="submit">Go</WorkbenchButton>
        </form>
        <WorkbenchButton disabled={number === count} onClick={() => go(number + 1)}>Next</WorkbenchButton>
        <WorkbenchButton onClick={() => go(start)}>{startLabel} {start}</WorkbenchButton>
        <WorkbenchButton aria-pressed={zoom} onClick={() => {
          const viewer = reader.current!;
          if (zoom) viewer.currentScaleValue = "page-width";
          else viewer.currentScale *= 1.45;
          setZoom(!zoom);
        }}>{zoom ? "Fit to width" : "Enlarge"}</WorkbenchButton>
      </div>}
    <div className={styles.bookFrame} hidden={Boolean(error)}>
      <div className={styles.bookScroll} ref={container} role="region" aria-label="PDF document" tabIndex={0}>
        <div className="pdfViewer" />
      </div>
    </div>
  </section>;
}
