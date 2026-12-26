"use client";

import { RotateCcw } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { Link } from "@/i18n/routing";
import { cn } from "@/lib/utils";

const RING = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring";

/**
 * A photo in a place that is kept free for it, so that nothing jumps when it comes. When it does not come, a tap
 * or the returning internet asks again.
 */
export function Shot({
  src,
  alt,
  ratio,
  href,
  onOpen,
  eager = false,
  small = false,
  label,
  pressed,
  disabled,
  className,
  children,
}: {
  src: string;
  alt: string;
  /** Width over height of the place. */
  ratio: number;
  /** A page to open, or `onOpen` for something that opens over this page. */
  href?: string;
  onOpen?: () => void;
  eager?: boolean;
  /** A small tile has no room for words. */
  small?: boolean;
  /** What a screen reader says in place of `alt`. */
  label?: string;
  /** For photos to choose from: whether this one is chosen. */
  pressed?: boolean;
  disabled?: boolean;
  className?: string;
  children?: React.ReactNode;
}) {
  const t = useTranslations("coverage");
  const [failed, setFailed] = React.useState(false);
  const image = React.useRef<HTMLImageElement>(null);

  React.useEffect(() => {
    // It may have failed before the page could listen.
    const img = image.current;
    if (!img?.complete || img.naturalWidth) return;
    if (eager) setFailed(true);
    // Or a photo further down was not asked for yet. So it is asked for once more, and now the page hears the answer.
    else img.src = src;
  }, [eager, src]);
  React.useEffect(() => {
    if (!failed) return;
    const again = () => setFailed(false);
    window.addEventListener("online", again);
    return () => window.removeEventListener("online", again);
  }, [failed]);

  const place = cn("relative block w-full overflow-hidden bg-secondary", RING, className);
  const style = { aspectRatio: ratio };
  if (failed) {
    return (
      <button
        type="button"
        onClick={() => setFailed(false)}
        aria-label={small ? t("photoFailed") : undefined}
        className={cn(place, "flex flex-col items-center justify-center gap-2 p-4 text-center text-muted-foreground")}
        style={style}
      >
        <RotateCcw className="h-6 w-6 shrink-0" aria-hidden="true" />
        {!small && t("photoFailed")}
      </button>
    );
  }
  const picture = (
    <>
      {/* The answer depends on who asks, so no image service may keep a copy. */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        ref={image}
        src={src}
        alt={label ? "" : alt}
        loading={eager ? "eager" : "lazy"}
        decoding="async"
        onError={() => setFailed(true)}
        className="absolute inset-0 h-full w-full object-cover object-[50%_35%]"
      />
      {children}
    </>
  );
  return href ? (
    // The words under it lead to the same page: nobody has to hear or tab through it twice.
    <Link href={href} aria-hidden="true" tabIndex={-1} className={place} style={style}>
      {picture}
    </Link>
  ) : (
    <button type="button" onClick={onOpen} aria-label={label} aria-pressed={pressed} disabled={disabled} className={place} style={style}>
      {picture}
    </button>
  );
}
