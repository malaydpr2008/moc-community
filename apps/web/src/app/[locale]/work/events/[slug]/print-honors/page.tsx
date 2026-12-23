"use client";

import { DocumentFooter } from "@/components/domain/events/document-footer";
import { DocumentHeader } from "@/components/domain/events/document-header";
import {
  apiFetch,
  type TalentNominationListResponse,
  type TalentNominationStaffItem,
} from "@moc-community/api-client";
import { ArrowLeft, Printer } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Link } from "@/i18n/routing";
import { ceremonyPlace, sortForCeremony } from "@/lib/events/ceremony";
import { pick } from "@/lib/pick";
import { plainError } from "@/lib/connection";
import { LoadingBox } from "@/components/ui/loading-box";

/**
 * Spec 028 (US4 / T026): Staff-only printable Ceremony Calling Sheet.
 * Grouped by category, ordered by ceremony_order then reference_code.
 * Strictly omits private phone numbers and proof photos from the printout.
 */
export default function PrintHonorsCallingSheetPage() {
  const params = useParams<{ slug: string }>();
  const slug = String(params?.slug ?? "");
  const t = useTranslations("nominationsInbox");
  const locale = useLocale();

  const [items, setItems] = React.useState<TalentNominationStaffItem[] | null>(null);
  const [denied, setDenied] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    let active = true;
    setDenied(false);
    setError(null);

    apiFetch<TalentNominationListResponse>(
      `/api/v1/festivals/${encodeURIComponent(slug)}/talent-nominations/?status=ALL`,
    )
      .then((res) => {
        if (!active) return;
        if (res.status === 401 || res.status === 403) {
          setItems([]);
          setDenied(true);
          return;
        }
        if (!res.ok || !res.data) {
          setItems([]);
          setError(plainError(res) || t("loadError"));
          return;
        }
        setItems(
          sortForCeremony(
            res.data.results.filter((r) => r.status === "APPROVED" || r.status === "SHORTLISTED"),
          ),
        );
      })
      .catch(() => {
        if (!active) return;
        setItems([]);
        setError(t("loadError"));
      });

    return () => {
      active = false;
    };
  }, [slug, t]);

  const grouped = React.useMemo(() => {
    const map = new Map<string, TalentNominationStaffItem[]>();
    for (const item of items ?? []) {
      const cat = pick(locale, item.category_label, item.category_label_hi) || "—";
      const list = map.get(cat) ?? [];
      list.push(item);
      map.set(cat, list);
    }
    return Array.from(map.entries());
  }, [items, locale]);

  if (denied) {
    return (
      <div className="mx-auto max-w-xl space-y-4 rounded-2xl border border-destructive/40 bg-card p-6 text-center">
        <h1 className="font-heading text-xl font-bold text-foreground">
          {t("callingSheetStaffOnlyTitle")}
        </h1>
        <p className="text-base text-muted-foreground">
          {t("callingSheetStaffOnlyBody")}
        </p>
        <Link
          href={`/events/${slug}`}
          className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border px-4 text-base font-semibold"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          {t("callingSheetBack")}
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6 pb-10">
      <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
        <Link
          href={`/work/events/${slug}?tab=entries`}
          className="inline-flex min-h-12 items-center gap-2 text-base font-semibold text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          {t("callingSheetBack")}
        </Link>
        <button
          type="button"
          onClick={() => window.print()}
          className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-primary px-5 text-base font-bold text-primary-foreground"
        >
          <Printer className="h-5 w-5" aria-hidden="true" />
          {t("callingSheetPrint")}
        </button>
      </div>

      <header className="space-y-1 border-b border-border pb-4">
        <DocumentHeader slug={slug} lang={locale === "hi" ? "hi" : "en"} />
        <h1 className="font-heading text-2xl font-extrabold text-foreground">
          {t("callingSheetTitle")}
        </h1>
        <p className="text-base text-muted-foreground">
          {t("callingSheetSubtitle")}
        </p>
      </header>

      {error ? (
        <p role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-base text-destructive">
          {error}
        </p>
      ) : null}

      {items === null ? (
        <LoadingBox className="h-48 rounded-2xl bg-muted" />
      ) : grouped.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border p-8 text-center text-base text-muted-foreground">
          {t("callingSheetEmpty")}
        </p>
      ) : (
        <div className="space-y-6">
          {grouped.map(([categoryName, rows], groupIdx) => (
            <section
              key={categoryName}
              className={groupIdx > 0 ? "space-y-3 print:break-before-page" : "space-y-3"}
            >
              <h2 className="font-heading text-xl font-bold text-foreground">
                {categoryName} ({rows.length})
              </h2>
              <div className="overflow-x-auto rounded-xl border border-border">
                <table className="w-full border-collapse text-left text-base">
                  <thead>
                    <tr className="border-b border-border bg-muted/60">
                      <th className="px-3 py-2.5 font-bold">{t("callingSheetOrder")}</th>
                      <th className="px-3 py-2.5 font-bold">{t("callingSheetNominee")}</th>
                      <th className="px-3 py-2.5 font-bold">{t("callingSheetVillage")}</th>
                      <th className="px-3 py-2.5 font-bold">{t("callingSheetAchievement")}</th>
                      <th className="px-3 py-2.5 font-bold">{t("callingSheetStatus")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row) => (
                      <tr
                        key={row.id}
                        className="border-b border-border last:border-b-0 print:break-inside-avoid"
                      >
                        <td className="px-3 py-2.5 tabular-nums">
                          {ceremonyPlace(row.ceremony_order) ?? "—"}
                        </td>
                        <td className="px-3 py-2.5 font-semibold">
                          {pick(locale, row.nominee_name, row.nominee_name_hi)}
                        </td>
                        <td className="px-3 py-2.5">
                          {pick(locale, row.village_unit, row.village_unit_hi) || "—"}
                        </td>
                        <td className="px-3 py-2.5">{row.achievement_title}</td>
                        <td className="px-3 py-2.5">
                          {row.status === "APPROVED"
                            ? row.is_published_to_honors
                              ? t("publishedBadge")
                              : t("tabApproved")
                            : t("tabShortlisted")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ))}
        </div>
      )}
      <DocumentFooter lang={locale === "hi" ? "hi" : "en"} className="mt-4 hidden print:block" />
    </div>
  );
}
