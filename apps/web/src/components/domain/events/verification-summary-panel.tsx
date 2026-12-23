"use client";

import { DocumentFooter } from "@/components/domain/events/document-footer";
import { DocumentHeader } from "@/components/domain/events/document-header";
import { Printer, RefreshCw, Share2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useSite } from "@/components/domain/site-provider";
import { Link } from "@/i18n/routing";
import { buildVerificationShareText } from "@/lib/events/intake";
import { fetchVerificationSummary, type VerificationSummary } from "@/lib/events/intake-api";
import { pickField } from "@/lib/pick";
import { sitePlatformLine } from "@/lib/site/shared";
import { LoadingBox } from "@/components/ui/loading-box";

export function VerificationSummaryPanel({
  slug,
  eventTitle,
  onJumpTab,
}: {
  slug: string;
  eventTitle: string;
  onJumpTab?: (tab: "requests" | "lists") => void;
}) {
  const t = useTranslations("verification");
  const locale = useLocale();
  const { site } = useSite();
  const [data, setData] = useState<VerificationSummary | null>(null);
  const [failed, setFailed] = useState(false);
  const [groupBy, setGroupBy] = useState<"activity" | "village">("activity");
  const [copied, setCopied] = useState(false);
  const [shareError, setShareError] = useState(false);

  const load = useCallback(() => {
    setFailed(false);
    setData(null);
    fetchVerificationSummary(slug)
      .then((res) => {
        if (res.ok && res.data) {
          setData(res.data);
        } else {
          setFailed(true);
        }
      })
      .catch(() => {
        setFailed(true);
      });
  }, [slug]);

  useEffect(() => {
    load();
  }, [load]);

  if (failed) {
    return (
      <div className="space-y-3 rounded-xl border border-rose-300 bg-rose-50 p-5 text-rose-900 dark:bg-rose-950/40 dark:text-rose-100">
        <p className="text-base font-semibold">{t("fetchError")}</p>
        <button
          type="button"
          onClick={load}
          className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-rose-400 bg-background px-4 text-base font-semibold text-foreground hover:bg-muted"
        >
          <RefreshCw className="h-4 w-4" />
          {t("retry")}
        </button>
      </div>
    );
  }

  if (!data) {
    return <LoadingBox className="h-40 rounded-xl border border-border bg-card" />;
  }

  const origin = typeof window !== "undefined" ? window.location.origin : "";
  const prefix = locale === "hi" ? "/hi" : "";
  const listUrl = `${origin}${prefix}${data.share_links.list_url}`;
  const registerUrl = `${origin}${prefix}${data.share_links.register_url}`;
  const shareText = buildVerificationShareText({
    eventTitle,
    approvedEntries: data.counts.approved_entries,
    listUrl,
    registerUrl,
    platformLine: sitePlatformLine(site, locale),
    locale,
    activities: data.by_activity.map((a) => ({
      name: `${pickField(locale, a, "module_name")} — ${pickField(locale, a, "category_name")}`,
      count: a.entry_count,
    })),
  });

  const copyShare = async () => {
    setShareError(false);
    if (typeof navigator !== "undefined" && typeof navigator.share === "function") {
      try {
        await navigator.share({ text: shareText });
        return;
      } catch (err) {
        // User cancelling share shouldn't show an error, otherwise fall back to clipboard.
        if (err instanceof DOMException && err.name === "AbortError") return;
      }
    }
    try {
      await navigator.clipboard.writeText(shareText);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      setShareError(true);
    }
  };

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7 print:hidden">
        <div className="rounded-xl border border-border bg-card p-4">
          <p className="text-sm text-muted-foreground">{t("approvedEntries")}</p>
          <p className="text-2xl font-bold tabular-nums">{data.counts.approved_entries}</p>
        </div>
        <button
          type="button"
          onClick={() => onJumpTab?.("requests")}
          className="rounded-xl border border-border bg-card p-4 text-left hover:bg-muted"
        >
          <p className="text-sm text-muted-foreground">{t("waitingRequests")}</p>
          <p className="text-2xl font-bold tabular-nums">{data.counts.waiting_requests}</p>
        </button>
        <button
          type="button"
          onClick={() => onJumpTab?.("requests")}
          className="rounded-xl border border-border bg-card p-4 text-left hover:bg-muted"
        >
          <p className="text-sm text-muted-foreground">{t("autoAdded")}</p>
          <p className="text-2xl font-bold tabular-nums">{data.counts.auto_added_requests}</p>
        </button>
        <button
          type="button"
          onClick={() => onJumpTab?.("lists")}
          className="rounded-xl border border-border bg-card p-4 text-left hover:bg-muted"
        >
          <p className="text-sm text-muted-foreground">{t("unpairedDoubles")}</p>
          <p className="text-2xl font-bold tabular-nums">{data.counts.unpaired_doubles}</p>
        </button>
        <Link
          href="/work/members"
          className="block rounded-xl border border-border bg-card p-4 text-left hover:bg-muted"
        >
          <p className="text-sm text-muted-foreground">{t("missingDob")}</p>
          <p className="text-2xl font-bold tabular-nums">{data.counts.missing_dob}</p>
        </Link>
        <Link
          href="/work/members"
          className="block rounded-xl border border-border bg-card p-4 text-left hover:bg-muted"
        >
          <p className="text-sm text-muted-foreground">{t("missingPhone")}</p>
          <p className="text-2xl font-bold tabular-nums">{data.counts.missing_phone}</p>
        </Link>
        <Link
          href="/work/members"
          className="block rounded-xl border border-border bg-card p-4 text-left hover:bg-muted"
        >
          <p className="text-sm text-muted-foreground">{t("missingVillage")}</p>
          <p className="text-2xl font-bold tabular-nums">{data.counts.missing_village}</p>
        </Link>
      </div>

      {shareError && (
        <p role="alert" className="rounded-lg border border-rose-300 bg-rose-50 px-3 py-2 text-base text-rose-900 print:hidden dark:bg-rose-950/40 dark:text-rose-100">
          {t("shareFailed")}
        </p>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 print:hidden">
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setGroupBy("activity")}
            className={`min-h-12 rounded-lg border px-4 text-base font-semibold ${
              groupBy === "activity"
                ? "border-foreground bg-foreground text-background"
                : "border-border bg-card"
            }`}
          >
            {t("byActivity")}
          </button>
          <button
            type="button"
            onClick={() => setGroupBy("village")}
            className={`min-h-12 rounded-lg border px-4 text-base font-semibold ${
              groupBy === "village"
                ? "border-foreground bg-foreground text-background"
                : "border-border bg-card"
            }`}
          >
            {t("byVillage")}
          </button>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void copyShare()}
            className="inline-flex min-h-12 items-center gap-2 rounded-[10px] bg-foreground px-4 text-base font-bold text-background"
          >
            <Share2 className="h-4 w-4" />
            {copied ? t("copied") : t("copyShare")}
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold"
          >
            <Printer className="h-4 w-4" />
            {t("print")}
          </button>
        </div>
      </div>

      <div className="hidden text-center print:block">
        <DocumentHeader slug={slug} lang={locale === "hi" ? "hi" : "en"} />
        <p className="font-bold">{eventTitle}</p>
      </div>

      {groupBy === "activity" ? (
        <div className="space-y-4">
          {data.by_activity.map((group) => (
            <div key={group.category_id} className="rounded-xl border border-border bg-card p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2">
                <h3 className="font-heading text-base font-bold">
                  {pickField(locale, group, "module_name")} —{" "}
                  {pickField(locale, group, "category_name")}
                </h3>
                <span className="text-sm text-muted-foreground">
                  {group.entry_count}
                  {group.unpaired_count > 0
                    ? ` · ${t("unpairedCount", { count: group.unpaired_count })}`
                    : ""}
                </span>
              </div>
              {group.entries.length === 0 ? (
                <p className="pt-2 text-base text-muted-foreground">—</p>
              ) : (
                <ol className="mt-2 list-decimal space-y-1 pl-6 text-base">
                  {group.entries.map((entry, idx) => (
                    <li key={idx}>
                      <span>
                        {entry.display_name}
                        {entry.village_unit ? ` (${entry.village_unit})` : ""}
                        {entry.needs_partner ? ` — ${t("lookingForPartner")}` : ""}
                      </span>
                      {entry.team_members && entry.team_members.length > 0 && (
                        <div className="text-sm text-muted-foreground">
                          {entry.team_members
                            .map((tm) =>
                              tm.village_unit
                                ? `${tm.display_name} (${tm.village_unit})`
                                : tm.display_name,
                            )
                            .join(" · ")}
                        </div>
                      )}
                    </li>
                  ))}
                </ol>
              )}
            </div>
          ))}
        </div>
      ) : (
        <div className="space-y-4">
          {data.by_village.map((vg) => (
            <div key={vg.village_unit} className="rounded-xl border border-border bg-card p-4">
              <div className="flex items-center justify-between border-b border-border pb-2">
                <h3 className="font-heading text-base font-bold">
                  {vg.village_unit === "Unspecified" ? t("unspecifiedVillage") : vg.village_unit}
                </h3>
                <span className="text-sm text-muted-foreground">{vg.people_count}</span>
              </div>
              <ul className="mt-2 space-y-1 text-base">
                {vg.entries.map((e, idx) => {
                  const acts =
                    locale === "hi" && e.activities_hi?.length
                      ? e.activities_hi
                      : e.activities;
                  return (
                    <li key={idx}>
                      <strong>{e.display_name}</strong>: {acts.join(", ")}
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </div>
      )}
      <DocumentFooter lang={locale === "hi" ? "hi" : "en"} className="mt-4 hidden print:block" />
    </div>
  );
}
