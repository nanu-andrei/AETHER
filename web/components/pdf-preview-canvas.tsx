"use client";

import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, FileCheck2 } from "lucide-react";
import { fetchSourcePdfBytes, type SourceSummary } from "@/lib/api";

export function PdfPreviewCanvas({
  projectId,
  source,
}: {
  projectId: string;
  source: SourceSummary;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [pageNum, setPageNum] = useState<number>(1);
  const [totalPages, setTotalPages] = useState<number>(1);
  const [loading, setLoading] = useState<boolean>(true);
  const [renderError, setRenderError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let activeDoc: { destroy: () => Promise<void> } | null = null;
    let activeRenderTask: { cancel: () => void } | null = null;

    async function renderPage() {
      setLoading(true);
      setRenderError(null);
      try {
        const buffer = await fetchSourcePdfBytes(projectId, source.source_id);
        if (cancelled) return;
        const pdfjsLib = await import("pdfjs-dist");
        pdfjsLib.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";

        const loadingTask = pdfjsLib.getDocument({
          data: new Uint8Array(buffer),
          isEvalSupported: false,
        });
        const pdfDoc = await loadingTask.promise;
        activeDoc = pdfDoc;
        if (cancelled) {
          await pdfDoc.destroy();
          return;
        }
        setTotalPages(pdfDoc.numPages);
        const boundedPage = Math.min(Math.max(1, pageNum), pdfDoc.numPages);
        const page = await pdfDoc.getPage(boundedPage);
        if (cancelled) return;

        const canvas = canvasRef.current;
        if (!canvas) return;
        const viewport = page.getViewport({ scale: 1.15 });
        const context = canvas.getContext("2d");
        if (!context) {
          setRenderError("Canvas 2D context unavailable.");
          return;
        }
        canvas.height = viewport.height;
        canvas.width = viewport.width;
        const renderTask = page.render({ canvasContext: context, viewport });
        activeRenderTask = renderTask;
        await renderTask.promise;
      } catch (err: unknown) {
        if (cancelled) return;
        const name = err instanceof Error ? err.name : "";
        if (name === "RenderingCancelledException") return;
        setRenderError(err instanceof Error ? err.message : "Failed to render PDF preview.");
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    renderPage().catch(() => {});

    return () => {
      cancelled = true;
      try {
        activeRenderTask?.cancel();
      } catch {
        // ignore cancel during unmount
      }
      if (activeDoc) {
        activeDoc.destroy().catch(() => {});
      }
    };
  }, [projectId, source.source_id, pageNum]);

  return (
    <div
      data-testid="pdf-preview-panel"
      className="rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 space-y-2"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-1.5 text-[var(--success)] font-medium">
          <FileCheck2 className="h-3.5 w-3.5" />
          <span>Verified immutable PDF</span>
        </div>
        <span className="font-mono text-[10px] text-[var(--muted)]">
          SHA-256: {source.sha256.slice(0, 14)}... ({Math.max(1, Math.round(source.bytes / 1024))} KB)
        </span>
      </div>

      <div className="flex items-center justify-between text-xs text-[var(--muted)]">
        <span>
          Origin: <span className="font-mono text-[var(--text)]">{source.access_status}</span>
          {source.license ? ` · ${source.license}` : ""}
        </span>
        <div className="flex items-center gap-1">
          <button
            type="button"
            disabled={pageNum <= 1 || loading}
            onClick={() => setPageNum((p) => Math.max(1, p - 1))}
            aria-label="Previous PDF page"
            className="rounded border border-[var(--border)] p-1 text-[var(--text)] disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
          </button>
          <span className="px-1.5 font-mono text-[11px]">
            {pageNum} / {totalPages}
          </span>
          <button
            type="button"
            disabled={pageNum >= totalPages || loading}
            onClick={() => setPageNum((p) => Math.min(totalPages, p + 1))}
            aria-label="Next PDF page"
            className="rounded border border-[var(--border)] p-1 text-[var(--text)] disabled:opacity-40"
          >
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {renderError ? (
        <div className="rounded border border-[var(--danger)]/40 bg-[var(--danger)]/10 p-3 text-xs text-[var(--danger)]">
          {renderError}
        </div>
      ) : (
        <div tabIndex={0} role="region" aria-label="Verified PDF preview" className="max-h-[420px] overflow-auto rounded border border-[var(--border)] bg-[#0f1722] p-2">
          {loading ? (
            <p className="py-6 text-center font-mono text-xs text-[var(--muted)]">
              Rendering verified PDF via PDF.js...
            </p>
          ) : null}
          <canvas
            ref={canvasRef}
            data-testid="pdf-preview-canvas"
            className={loading ? "hidden" : "mx-auto max-w-full rounded"}
          />
        </div>
      )}
    </div>
  );
}
