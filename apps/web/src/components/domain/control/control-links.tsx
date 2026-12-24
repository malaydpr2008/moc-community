"use client";

import { SlidersHorizontal } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { Link } from "@/i18n/routing";
import { cn } from "@/lib/utils";

/** In the workspace: the way to Control. */
export function ControlLinks({ slug, large = false }: { slug: string; large?: boolean }) {
  const t = useTranslations("control");
  const icon = "h-5 w-5 shrink-0";
  return (
    <>
      <Link
        href={`/work/events/${slug}/control`}
        className={cn(
          "inline-flex min-h-12 items-center gap-2 rounded-lg bg-foreground px-4 text-base font-bold text-background hover:opacity-90",
          large && "min-h-16 rounded-xl text-lg",
        )}
      >
        <SlidersHorizontal className={icon} aria-hidden="true" />
        {t("openControl")}
      </Link>
    </>
  );
}
