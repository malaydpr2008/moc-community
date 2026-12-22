"use client";

import { ArrowLeft, Lock, Printer, RefreshCw } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import {
  FeeVerificationRegisterView,
  type FeeRegisterGroupBy,
  type FeeRegisterLabels,
} from "@/components/domain/events/fee-verification-register-view";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { Button } from "@/components/ui/button";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import type { PrintLangMode } from "@/lib/events/print-share";
import {
  fetchFeeVerificationRegister,
  type FeeVerificationRegisterResponse,
} from "@/lib/events/sheet-api";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";

interface ActivityOption {
  id: string;
  name: string;
  nameHi: string;
}

function collectActivities(
  data: FeeVerificationRegisterResponse,
): ActivityOption[] {
  const seen = new Map<string, ActivityOption>();
  for (const row of data.rows) {
    for (const game of row.games) {
      if (!game.module_id || seen.has(game.module_id)) continue;
      seen.set(game.module_id, {
        id: game.module_id,
        name: game.module_name,
        nameHi: game.module_name_hi,
      });
    }
  }
  return Array.from(seen.values()).sort((a, b) =>
    a.name.localeCompare(b.name, "en", { sensitivity: "base" }),
  );
}

export default function PrintFeeVerificationRegisterPage() {
  const params = useParams<{ slug: string }>();
  const slug = String(params?.slug ?? "");
  const t = useTranslations("feeVerificationRegister");
  const replyError = useReplyError();
  const locale = useLocale();

  const [groupBy, setGroupBy] = React.useState<FeeRegisterGroupBy>("player");
  const [moduleFilter, setModuleFilter] = React.useState("");
  const [langMode, setLangMode] = React.useState<PrintLangMode>(
    locale === "hi" ? "hi" : "both",
  );
  const [activityOptions, setActivityOptions] = React.useState<
    ActivityOption[]
  >([]);
  const [data, setData] =
    React.useState<FeeVerificationRegisterResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [denied, setDenied] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const loadRegister = React.useCallback(async () => {
    if (!slug) return;
    setLoading(true);
    setDenied(false);
    setError(null);

    try {
      const res = await orOffline(
        fetchFeeVerificationRegister(slug, {
          group_by: groupBy,
          module: moduleFilter || undefined,
        }),
      );
      if (res.status === 401 || res.status === 403) {
        setData(null);
        setDenied(true);
        return;
      }
      if (!res.ok || !res.data) {
        setData(null);
        setError(replyError(res, t("loadError")));
        return;
      }
      setData(res.data);
      if (!moduleFilter) {
        setActivityOptions(collectActivities(res.data));
      }
    } catch {
      setData(null);
      setError(t("loadError"));
    } finally {
      setLoading(false);
    }
  }, [slug, groupBy, moduleFilter, t, replyError]);

  React.useEffect(() => {
    void loadRegister();
  }, [loadRegister]);

  const labels: FeeRegisterLabels = React.useMemo(
    () => ({
      title: t("title"),
      generatedAt: t("generatedAt"),
      staffNotice: t("staffNotice"),
      summaryTotalParticipants: t("summaryTotalParticipants"),
      summaryFullyPaid: t("summaryFullyPaid"),
      summaryPartialOrUnpaid: t("summaryPartialOrUnpaid"),
      summaryFreeOnly: t("summaryFreeOnly"),
      unspecifiedVillage: t("unspecifiedVillage"),
      participantsLabel: t("participantsLabel"),
      colSerial: t("colSerial"),
      colParticipant: t("colParticipant"),
      colFatherSpouse: t("colFatherSpouse"),
      colVillage: t("colVillage"),
      colPhone: t("colPhone"),
      colGamesAndStatus: t("colGamesAndStatus"),
      colCategories: t("colCategories"),
      colBalance: t("colBalance"),
      colEntryVerified: t("colEntryVerified"),
      statusFree: t("statusFree"),
      statusVerified: t("statusVerified"),
      statusPending: t("statusPending"),
      statusRejected: t("statusRejected"),
      statusUnverified: t("statusUnverified"),
      dueLabel: t("dueLabel"),
      verifiedLabel: t("verifiedLabel"),
      allPaidLabel: t("allPaidLabel"),
      emptyState: t("emptyState"),
    }),
    [t],
  );

  const groupOptions: Array<{ key: FeeRegisterGroupBy; label: string }> = [
    { key: "player", label: t("groupByPlayer") },
    { key: "village", label: t("groupByVillage") },
    { key: "activity", label: t("groupByActivity") },
  ];

  const langOptions: Array<{ key: PrintLangMode; label: string }> = [
    { key: "en", label: t("langEn") },
    { key: "hi", label: t("langHi") },
    { key: "both", label: t("langBoth") },
  ];

  const backHref = slug ? `/work/events/${slug}` : "/work";

  if (denied) {
    return (
      <div className="mx-auto max-w-xl px-4 py-10">
        <section
          role="alert"
          className="space-y-4 rounded-2xl border border-destructive/40 bg-card p-6 text-center"
        >
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-destructive/10 text-destructive">
            <Lock className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="font-heading text-xl font-bold text-foreground">
            {t("staffOnlyTitle")}
          </h1>
          <p className="text-base leading-relaxed text-muted-foreground">
            {t("staffOnlyBody")}
          </p>
          <Link
            href={slug ? `/events/${slug}` : "/"}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border px-5 text-base font-semibold text-foreground hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <ArrowLeft className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t("backToEvent")}</span>
          </Link>
        </section>
      </div>
    );
  }

  return (
    <div className="mx-auto w-full max-w-6xl space-y-6 px-4 py-6 print:max-w-none print:space-y-0 print:px-0 print:py-0">
      <div className="space-y-4 print:hidden">
        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
          <Link
            href={backHref}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl px-2 text-base font-semibold text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <ArrowLeft className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t("backToEventManager")}</span>
          </Link>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={loading}
              onClick={() => void loadRegister()}
              className="min-h-12 text-base"
            >
              <RefreshCw
                className={cn("h-5 w-5 shrink-0", loading && "animate-spin")}
                aria-hidden="true"
              />
              <span>{t("retryButton")}</span>
            </Button>

            <Button
              type="button"
              disabled={loading || !data || data.rows.length === 0}
              onClick={() => window.print()}
              className="min-h-12 px-5 text-base font-bold"
            >
              <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
              <span>{t("printButton")}</span>
            </Button>
          </div>
        </div>

        <header className="space-y-1">
          <h1 className="font-heading text-2xl font-extrabold text-foreground">
            {t("title")}
          </h1>
          <p className="text-base text-muted-foreground">{t("subtitle")}</p>
        </header>

        <div className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-4 lg:flex-row lg:flex-wrap lg:items-end lg:justify-between">
          <div className="space-y-1.5">
            <p className="text-base font-semibold text-foreground">
              {t("groupByLabel")}
            </p>
            <div
              role="group"
              aria-label={t("groupByLabel")}
              className="flex flex-wrap gap-2"
            >
              {groupOptions.map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  aria-pressed={groupBy === opt.key}
                  onClick={() => setGroupBy(opt.key)}
                  className={cn(
                    "min-h-12 rounded-xl border px-4 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    groupBy === opt.key
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-border bg-background text-foreground hover:bg-secondary",
                  )}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-end">
            <label className="block min-w-0 space-y-1.5 sm:min-w-52">
              <span className="text-base font-semibold text-foreground">
                {t("activityFilterLabel")}
              </span>
              <select
                value={moduleFilter}
                onChange={(e) => setModuleFilter(e.target.value)}
                className="flex min-h-12 w-full rounded-xl border border-input bg-background px-3 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="">{t("allActivities")}</option>
                {activityOptions.map((opt) => (
                  <option key={opt.id} value={opt.id}>
                    {pick(locale, opt.name, opt.nameHi)}
                  </option>
                ))}
              </select>
            </label>

            <div className="space-y-1.5">
              <p className="text-base font-semibold text-foreground">
                {t("languageLabel")}
              </p>
              <div
                role="group"
                aria-label={t("languageLabel")}
                className="inline-flex rounded-xl border border-border bg-background p-1"
              >
                {langOptions.map((opt) => (
                  <button
                    key={opt.key}
                    type="button"
                    aria-pressed={langMode === opt.key}
                    onClick={() => setLangMode(opt.key)}
                    className={cn(
                      "min-h-12 rounded-lg px-3 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      langMode === opt.key
                        ? "bg-primary text-primary-foreground"
                        : "text-foreground hover:bg-secondary",
                    )}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>

      {error ? (
        <div
          role="alert"
          className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-base text-destructive print:hidden"
        >
          {error}
        </div>
      ) : null}

      {loading ? (
        <div
          role="status"
          aria-live="polite"
          className="space-y-3 rounded-2xl border border-border bg-card p-8 text-center text-base text-muted-foreground print:hidden"
        >
          <div className="mx-auto h-8 w-8 animate-spin rounded-full border-4 border-primary/30 border-t-primary" />
          <p>{t("loading")}</p>
        </div>
      ) : data ? (
        <FeeVerificationRegisterView
          data={data}
          groupBy={groupBy}
          langMode={langMode}
          labels={labels}
        />
      ) : null}
    </div>
  );
}
