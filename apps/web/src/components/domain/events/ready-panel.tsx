"use client";

import type { Readiness, ReadinessItem } from "@moc-community/api-client";
import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Link } from "@/i18n/routing";
import { formatDate, todayIso } from "@/lib/events/dates";
import { fetchReadiness } from "@/lib/events/invoice-api";
import { pickField } from "@/lib/pick";

/** Spec 032 (FR-028): what is missing before registration opens, each with the screen that fixes it. */
export function ReadyPanel({ slug, refreshKey }: { slug: string; refreshKey?: unknown }) {
  const t = useTranslations("ready");
  const locale = useLocale();
  const [data, setData] = useState<Readiness | null>(null);

  useEffect(() => {
    let active = true;
    void fetchReadiness(slug)
      .then((res) => active && res.ok && setData(res.data))
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [slug, refreshKey]);

  if (!data) return null;

  const linkOf = (item: ReadinessItem) =>
    item.target === "games"
      ? `/work/events/${slug}/games${item.module_slug ? `#${item.module_slug}` : ""}`
      : item.target === "contacts"
        ? `/events/${slug}/info`
        : item.target === "people"
          ? `/work/events/${slug}/people`
        : `/work/events/${slug}?tab=details`;
  const values = (item: ReadinessItem) => ({
    game: pickField(locale, item, "module_name"),
    value: /^\d{4}-\d\d-\d\dT/.test(item.value)
      ? formatDate(locale, todayIso(new Date(item.value)))
      : item.value,
  });

  if (data.items.length === 0) {
    return (
      <p className="flex items-center gap-2 rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-base font-semibold text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-100 print:hidden">
        <CheckCircle2 className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t("allGood")}
      </p>
    );
  }

  return (
    <details
      open={!data.can_open}
      className="rounded-2xl border border-amber-300 bg-card print:hidden dark:border-amber-800"
    >
      <summary className="flex min-h-14 cursor-pointer items-center gap-2 px-4 py-3 text-base font-bold">
        {data.can_open ? (
          <AlertTriangle className="h-5 w-5 shrink-0 text-amber-600" aria-hidden="true" />
        ) : (
          <XCircle className="h-5 w-5 shrink-0 text-rose-600" aria-hidden="true" />
        )}
        {t(data.can_open ? "toCheck" : "cannotOpen", { count: data.items.length })}
      </summary>
      <ul className="space-y-2 border-t border-border p-4">
        {data.items.map((item, i) => (
          <li
            key={`${item.code}-${item.module_id ?? ""}-${i}`}
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border p-3 text-base"
          >
            <span className="min-w-0 flex-1 break-words">
              {item.level === "BLOCK" && (
                <strong className="text-rose-700 dark:text-rose-300">{t("mustFix")} </strong>
              )}
              {t.has(`code.${item.code}`) ? t(`code.${item.code}`, values(item)) : item.code}
            </span>
            <Link
              href={linkOf(item)}
              className="inline-flex min-h-12 items-center rounded-lg border border-primary px-4 font-semibold text-primary"
            >
              {t("fix")}
            </Link>
          </li>
        ))}
      </ul>
    </details>
  );
}
