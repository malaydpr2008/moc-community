"use client";

import { useTranslations } from "next-intl";

import type { DocumentLang } from "@/lib/events/document-lang";
import { cn } from "@/lib/utils";

/** Hindi, English or both on the paper, whatever language the screen is in. */
export function DocumentLangPicker({
  value,
  onChange,
}: {
  value: DocumentLang;
  onChange: (lang: DocumentLang) => void;
}) {
  const t = useTranslations("documentLang");
  return (
    <div role="group" aria-label={t("label")} className="flex flex-wrap gap-2">
      {(["hi", "en", "both"] as const).map((lang) => (
        <button
          key={lang}
          type="button"
          aria-pressed={value === lang}
          onClick={() => onChange(lang)}
          className={cn(
            "min-h-12 rounded-lg border px-4 text-base font-semibold",
            value === lang
              ? "border-primary bg-primary text-primary-foreground"
              : "border-border bg-card hover:border-primary",
          )}
        >
          {t(lang)}
        </button>
      ))}
    </div>
  );
}
