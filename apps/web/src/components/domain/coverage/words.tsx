"use client";

import { useTranslations } from "next-intl";
import * as React from "react";

import { cn } from "@/lib/utils";

const LONG = 160;

/** Long words end after some lines, and a tap opens them in place. */
export function Words({ text, className }: { text: string; className?: string }) {
  const t = useTranslations("coverage");
  const [open, setOpen] = React.useState(false);
  const long = text.length > LONG || text.split("\n").length > 4;
  return (
    <>
      <p className={cn("whitespace-pre-line break-words", long && !open && "line-clamp-4", className)}>{text}</p>
      {long && !open && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="-ml-1 min-h-12 rounded-lg px-1 font-bold underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-current"
        >
          {t("readMore")}
        </button>
      )}
    </>
  );
}
