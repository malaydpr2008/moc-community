"use client";

import { useLocale } from "next-intl";
import * as React from "react";

import { codePath, qrPath } from "@/lib/match-code";
import { cn } from "@/lib/utils";

/** The QR picture of a match. */
export function MatchCode({ itemId, label, className }: { itemId: string; label: string; className?: string }) {
  return <QrCode path={codePath(useLocale(), itemId)} label={label} className={className} />;
}

/** The QR picture of a page of this site, or of a whole address. Always black on white, also in the dark look: some phones read nothing else. */
export function QrCode({ path, label, className }: { path: string; label: string; className?: string }) {
  const [code, setCode] = React.useState<{ size: number; path: string } | null>(null);
  React.useEffect(() => setCode(qrPath(new URL(path, window.location.origin).href)), [path]);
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
