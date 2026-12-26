"use client";

import * as React from "react";

type Box = React.RefObject<HTMLElement | null>;

/** The height of the bar on top, which grows with its messages: what sticks under it must know it. */
export function useHeadHeight(box: Box) {
  React.useEffect(() => {
    const head = document.querySelector("header");
    if (!head) return;
    const watch = new ResizeObserver(() => box.current?.style.setProperty("--head", `${head.offsetHeight}px`));
    watch.observe(head);
    return () => watch.disconnect();
  }, [box]);
}

/** A part of the page whose place is remembered: `<div {...STEADY}>`. */
export const STEADY = { "data-steady": "" };
/** So long after the last movement the page stands still. */
const STILL_MS = 150;

/**
 * When something above grows or shrinks, whoever reads further down must not lose the place. Browsers do this by
 * themselves, except Safari: there the first part on the screen is remembered, and brought back to where it was.
 */
export function useSteady(box: Box) {
  React.useEffect(() => {
    const page = box.current;
    if (!page || CSS.supports("overflow-anchor", "auto")) return;
    let part: Element | undefined;
    let top = 0;
    let y = 0;
    let timer: ReturnType<typeof setTimeout>;
    const note = () => {
      y = window.scrollY;
      const parts = y > 0 ? [...page.querySelectorAll("[data-steady]")] : [];
      part = parts.find((p) => p.getBoundingClientRect().bottom > 0 && getComputedStyle(p).position !== "sticky");
      top = part?.getBoundingClientRect().top ?? 0;
    };
    const moves = () => {
      clearTimeout(timer);
      timer = setTimeout(note, STILL_MS);
    };
    const watch = new ResizeObserver(() => {
      // Another height of the page in the same moment as a movement is the wish of the reader.
      if (part?.isConnected && window.scrollY === y) window.scrollBy(0, part.getBoundingClientRect().top - top);
      note();
    });
    watch.observe(page);
    window.addEventListener("scroll", moves, { passive: true });
    return () => {
      clearTimeout(timer);
      watch.disconnect();
      window.removeEventListener("scroll", moves);
    };
  }, [box]);
}

/** Everything below the top of the screen, so that a jump over the mark is noticed too. */
const FROM_TOP = "0px 0px 1000000px 0px";

/** Whether somebody has scrolled past this mark, which has no height. */
export function usePassed(mark: Box) {
  const [passed, setPassed] = React.useState(false);
  React.useEffect(() => {
    if (!mark.current) return;
    const watch = new IntersectionObserver((found) => setPassed(!found[found.length - 1].isIntersecting), { rootMargin: FROM_TOP });
    watch.observe(mark.current);
    return () => watch.disconnect();
  }, [mark]);
  return passed;
}

/** The key of what stands in the box, once somebody has had it on the screen. */
export function useSeen(box: Box, key: string) {
  const [seen, setSeen] = React.useState("");
  React.useEffect(() => {
    if (!box.current || !key) return;
    const watch = new IntersectionObserver((found) => found.some((f) => f.isIntersecting) && setSeen(key));
    watch.observe(box.current);
    return () => watch.disconnect();
  }, [box, key]);
  return seen;
}
