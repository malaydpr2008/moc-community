"use client";

import * as React from "react";

import { PAGE } from "@/lib/events/papers";
import { cn } from "@/lib/utils";

/** The width of a sheet on the screen, before it is made smaller. */
const SHEET = (PAGE.width / 25.4) * 96;
const GAP = 24;
const TWO_FROM = 620;

/**
 * A browser cuts columns as its printer cuts pages: the same lines stay together, and each part of a table gets its head
 * again. So a long sheet is put into columns as high as a page for a moment, and they are counted.
 */
const CUT = `[data-cut] {
  width: ${PAGE.width - 2 * PAGE.edge}mm !important;
  height: calc(${PAGE.height - 2 * PAGE.edge}mm + 2px) !important;
  min-height: 0 !important;
  padding: 1px !important;
  columns: 1;
  column-gap: 0;
  column-fill: auto;
}
[data-cut] thead { break-inside: avoid; }`;

function countPages(box: HTMLElement): number {
  const zoom = box.style.getPropertyValue("--paper-zoom");
  // The line of a table is never thinner than a dot of the screen, so a small picture is too high. Here it is one pixel again.
  box.style.setProperty("--paper-zoom", String(Math.ceil(devicePixelRatio) / devicePixelRatio));
  const all = [...box.querySelectorAll<HTMLElement>("[data-paper]")];
  const long = all.filter((sheet) => {
    const { width, height } = sheet.getBoundingClientRect();
    return (height / width) * PAGE.width > PAGE.height + 0.2;
  });
  for (const sheet of long) sheet.dataset.cut = "";
  const more = long.map((sheet) => Math.max(1, Math.round(sheet.scrollWidth / (sheet.clientWidth - 2))));
  for (const sheet of long) delete sheet.dataset.cut;
  box.style.setProperty("--paper-zoom", zoom);
  return more.reduce((sum, pages) => sum + pages, all.length - long.length);
}

/**
 * The sheets as they come out of the printer, made small enough for the screen, and how many pages they are. On paper
 * each stands by itself. The sheets have to be the direct children, for the breaks between them.
 */
export const PaperPreview = React.memo(function PaperPreview({
  label,
  children,
  onPages,
}: {
  label: string;
  children: React.ReactNode;
  onPages: (pages: number) => void;
}) {
  const frame = React.useRef<HTMLDivElement>(null);
  const sheets = React.useRef<HTMLDivElement>(null);
  const [look, setLook] = React.useState({ zoom: 0.4, two: false });

  React.useLayoutEffect(() => {
    const around = frame.current;
    if (!around) return;
    const fit = () => {
      const width = around.clientWidth;
      // Hidden while it prints, or not laid out yet.
      if (!width) return;
      const two = width >= TWO_FROM;
      const zoom = Math.min(1, Math.floor(((two ? (width - GAP) / 2 : width) / SHEET) * 1000) / 1000);
      setLook((old) => (old.zoom === zoom && old.two === two ? old : { zoom, two }));
    };
    fit();
    const watch = new ResizeObserver(fit);
    watch.observe(around);
    return () => watch.disconnect();
  }, []);

  // After every change of what is shown, and when a name, a picture or a font arrives later.
  React.useLayoutEffect(() => {
    const around = frame.current;
    const box = sheets.current;
    if (!around || !box) return;
    const count = () => {
      if (!around.clientWidth) return;
      // The page must not jump while its sheets have another size.
      around.style.height = `${around.offsetHeight}px`;
      const pages = countPages(box);
      around.style.height = "";
      onPages(pages);
    };
    const all = box.querySelectorAll("[data-paper]");
    if (all.length === 0) count();
    // Each by itself: beside a longer one a change of a short one moves nothing else.
    const watch = new ResizeObserver(count);
    for (const sheet of all) watch.observe(sheet);
    return () => watch.disconnect();
  }, [children, onPages]);

  return (
    <div ref={frame} className="min-w-0 overflow-hidden print:overflow-visible">
      <style>{`@media print { @page { size: A4 portrait; margin: ${PAGE.edge}mm; } }\n${CUT}`}</style>
      <div
        ref={sheets}
        role="group"
        aria-label={label}
        style={{ "--paper-zoom": look.zoom } as React.CSSProperties}
        className={cn(
          "grid items-start justify-center gap-6 [zoom:var(--paper-zoom)] print:block print:[zoom:1] print:[&>*:not(:last-child)]:break-after-page",
          look.two ? "grid-cols-[repeat(2,210mm)]" : "grid-cols-[210mm]",
        )}
      >
        {children}
      </div>
    </div>
  );
});
