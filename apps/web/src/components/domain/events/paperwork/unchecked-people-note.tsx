"use client";

import { AlertTriangle } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Link } from "@/i18n/routing";
import { fetchReadiness } from "@/lib/events/invoice-api";

const CODES = ["people_same", "people_over_limit"] as const;

/** Spec 033 (FR-027): say so before the final lists are printed. It never stops the printing. */
export function UncheckedPeopleNote({ slug }: { slug: string }) {
  const t = useTranslations("ready");
  const [found, setFound] = useState<Array<{ code: (typeof CODES)[number]; value: string }>>([]);

  useEffect(() => {
    let active = true;
    void fetchReadiness(slug)
      .then((res) => {
        if (!active || !res.ok || !res.data) return;
        const items = res.data.items;
        setFound(
          CODES.flatMap((code) => {
            const item = items.find((i) => i.code === code);
            return item ? [{ code, value: item.value }] : [];
          }),
        );
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [slug]);

  if (found.length === 0) return null;
  return (
    <div className="space-y-2 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-base font-medium text-amber-950 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-100 print:hidden">
      {found.map((f) => (
        <p key={f.code} className="flex items-start gap-2">
          <AlertTriangle className="mt-1 h-5 w-5 shrink-0" aria-hidden="true" />
          <span className="min-w-0">{t(`code.${f.code}`, { value: f.value, game: "" })}</span>
        </p>
      ))}
      <Link
        href={`/work/events/${slug}/people`}
        className="inline-flex min-h-12 items-center font-bold underline"
      >
        {t("openPeople")}
      </Link>
    </div>
  );
}
