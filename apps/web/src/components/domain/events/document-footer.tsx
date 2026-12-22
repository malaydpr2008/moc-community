"use client";

import { useSite } from "@/components/domain/site-provider";
import { inLang, type DocumentLang } from "@/lib/events/invoice-labels";
import { cn } from "@/lib/utils";

/** Spec 036 (FR-011): on every printed paper, in small letters, what this website is. */
export function DocumentFooter({ lang, className }: { lang: DocumentLang; className?: string }) {
  const { site } = useSite();
  const line = inLang(lang, site.platformLineEn, site.platformLineHi);
  if (!line) return null;
  return (
    <p data-document-footer className={cn("break-words text-center text-xs text-stone-600", className)}>
      {line}
    </p>
  );
}
