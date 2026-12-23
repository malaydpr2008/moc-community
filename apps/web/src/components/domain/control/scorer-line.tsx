"use client";

import type { ControlItem } from "@moc-community/api-client";
import { ChevronRight, Pencil } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** On a card: who scores it, or that somebody is needed. One tap opens the page to change it. */
export function ScorerLine({ item, about, onOpen }: { item: ControlItem; about: string; onOpen: () => void }) {
  const t = useTranslations("control.scorer");
  const locale = useLocale();
  const text = item.scorer
    ? t("is", { name: pickField(locale, item.scorer, "name") })
    : item.asked
      ? t("asked", { count: item.asked })
      : t("choose");
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label={`${text}: ${about}`}
      className={cn(
        "flex min-h-12 w-full items-center gap-2 rounded-lg px-3 text-left font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        item.scorer ? "bg-secondary" : "bg-amber-100 text-amber-950 dark:bg-amber-950/60 dark:text-amber-100",
      )}
    >
      <Pencil className="h-5 w-5 shrink-0" aria-hidden="true" />
      <span className="min-w-0 flex-1 break-words">{text}</span>
      <ChevronRight className="h-5 w-5 shrink-0" aria-hidden="true" />
    </button>
  );
}
