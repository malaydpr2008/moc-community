"use client";

import { useLocale } from "next-intl";
import * as React from "react";

import { codeUrl, qrPath } from "@/lib/match-code";
import { cn } from "@/lib/utils";

/** The QR picture of a match. Always black on white, also in the dark look: some phones read nothing else. */
export function MatchCode({ itemId, label, className }: { itemId: string; label: string; className?: string }) {
  const locale = useLocale();
  const [code, setCode] = React.useState<{ size: number; path: string } | null>(null);
  React.useEffect(() => setCode(qrPath(codeUrl(window.location.origin, locale, itemId))), [locale, itemId]);
  return (
    <div className={cn("aspect-square bg-white", className)}>
      {code && (
        <svg viewBox={`0 0 ${code.size} ${code.size}`} role="img" aria-label={label} shapeRendering="crispEdges" className="h-full w-full">
          <path d={code.path} fill="#000" />
        </svg>
      )}
    </div>
  );
}
