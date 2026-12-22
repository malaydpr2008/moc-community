"use client";

import { ArrowLeft, CheckCircle2, ClipboardCheck, Search, XCircle } from "lucide-react";
import { useParams, useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { Suspense, useCallback, useEffect, useState } from "react";

import { Link } from "@/i18n/routing";
import { fetchIntakeStatus, type IntakeReceipt } from "@/lib/events/intake-api";
import { invoicePath } from "@/lib/events/invoice-api";
import { keptInvoicesKey, parseKeptInvoices, type KeptInvoice } from "@/lib/events/signup";

type StatusErrorKind = "notFound" | "rateLimited" | "network" | null;

function EventIntakeStatusContent() {
  const params = useParams<{ slug: string }>();
  const search = useSearchParams();
  const slug = String(params?.slug ?? "");
  const t = useTranslations("intake");
  const locale = useLocale();

  const [code, setCode] = useState(() => (search.get("code") ?? "").toUpperCase());
  const [receipt, setReceipt] = useState<IntakeReceipt | null>(null);
  const [errorKind, setErrorKind] = useState<StatusErrorKind>(null);
  const [busy, setBusy] = useState(false);
  const [kept, setKept] = useState<KeptInvoice[]>([]);

  // Invoices made on this phone. The reference code alone never opens one.
  useEffect(() => {
    try {
      setKept(parseKeptInvoices(window.localStorage.getItem(keptInvoicesKey(slug))));
    } catch {
      setKept([]);
    }
  }, [slug]);

  const lookup = useCallback(
    async (value: string) => {
      const cleaned = value.trim().toUpperCase();
      if (!cleaned) return;
      setBusy(true);
      setErrorKind(null);
      setReceipt(null);
      try {
        const res = await fetchIntakeStatus(slug, cleaned);
        if (res.ok && res.data) {
          setReceipt(res.data);
        } else if (res.status === 404) {
          setErrorKind("notFound");
        } else if (res.status === 429) {
          setErrorKind("rateLimited");
        } else {
          setErrorKind("network");
        }
      } catch {
        setErrorKind("network");
      } finally {
        setBusy(false);
      }
    },
    [slug],
  );

  useEffect(() => {
    const initial = search.get("code");
    if (initial) void lookup(initial);
  }, [search, lookup]);

  return (
    <div className="mx-auto max-w-xl space-y-6 pb-10">
      <Link
        href={`/events/${slug}/register`}
        className="inline-flex min-h-12 items-center gap-2 text-base font-medium text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-5 w-5" />
        {t("backToRegister")}
      </Link>

      <div className="space-y-2">
        <h1 className="font-heading text-2xl font-bold">{t("statusPageTitle")}</h1>
        <p className="text-base text-muted-foreground">{t("statusPageSubtitle")}</p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void lookup(code);
        }}
        className="flex flex-col gap-3 sm:flex-row"
      >
        <input
          id="intake-status-code"
          name="code"
          type="text"
          aria-label={t("referenceLabel")}
          value={code}
          onChange={(e) => setCode(e.target.value.toUpperCase())}
          placeholder="REG-XXXXXX"
          className="min-h-12 flex-1 rounded-lg border border-border bg-background px-4 font-mono text-base uppercase"
        />
        <button
          type="submit"
          disabled={busy || !code.trim()}
          className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-primary px-5 text-base font-semibold text-primary-foreground disabled:opacity-60"
        >
          <Search className="h-5 w-5" />
          {t("checkButton")}
        </button>
      </form>

      {errorKind === "notFound" && (
        <p className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-base text-amber-900 dark:bg-amber-950/40 dark:text-amber-100">
          {t("statusNotFound")}
        </p>
      )}
      {errorKind === "rateLimited" && (
        <p className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-base text-rose-900 dark:bg-rose-950/40 dark:text-rose-100">
          {t("error.rateLimited")}
        </p>
      )}
      {errorKind === "network" && (
        <p className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-base text-rose-900 dark:bg-rose-950/40 dark:text-rose-100">
          {t("statusFetchError")}
        </p>
      )}

      {receipt && (
        <div className="space-y-4 rounded-2xl border border-border bg-card p-5">
          <div className="flex items-center gap-3">
            {receipt.status === "REJECTED" || receipt.status === "UNDONE" ? (
              <XCircle className="h-7 w-7 shrink-0 text-rose-600" />
            ) : receipt.status === "AUTO_ADDED" ||
              receipt.status === "APPROVED" ||
              receipt.status === "MERGED" ? (
              <CheckCircle2 className="h-7 w-7 shrink-0 text-emerald-600" />
            ) : (
              <ClipboardCheck className="h-7 w-7 shrink-0 text-amber-600" />
            )}
            <div>
              <p className="font-mono text-lg font-bold">{receipt.reference_code}</p>
              <p className="text-base font-semibold">{t(`statusLabel.${receipt.status}`)}</p>
            </div>
          </div>
          <p className="text-base">
            <strong>{receipt.full_name}</strong>
            {receipt.village_unit ? ` · ${receipt.village_unit}` : ""}
          </p>
          <p className="text-base">
            {t(`statusNext.${receipt.is_late && receipt.status === "WAITING" ? "LATE" : receipt.status}`)}
          </p>
          {receipt.review_note && receipt.status === "REJECTED" && (
            <p className="rounded-lg bg-muted p-3 text-base">{receipt.review_note}</p>
          )}
          {kept.length > 0 && !["REJECTED", "UNDONE"].includes(receipt.status) && (
            <ul className="space-y-2">
              {kept.map((k) => (
                <li key={k.token}>
                  <Link
                    href={invoicePath(slug, k.token)}
                    className="inline-flex min-h-12 items-center rounded-lg border border-primary px-4 text-base font-semibold text-primary"
                  >
                    {t("statusInvoice", { name: k.name || k.number })}
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {receipt.items.length > 0 && (
            <ul className="space-y-2">
              {receipt.items.map((item, idx) => {
                const modLabel =
                  locale === "hi" ? item.module_label_hi || item.module_label : item.module_label;
                const catLabel =
                  locale === "hi"
                    ? item.category_label_hi || item.category_label
                    : item.category_label;
                return (
                  <li
                    key={`${item.module_label}-${item.category_label}-${idx}`}
                    className="rounded-lg border border-border px-3 py-2 text-base"
                  >
                    {modLabel} — {catLabel}
                    {item.partner_mode === "LOOKING" ? ` (${t("lookingForPartner")})` : ""}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

export default function EventIntakeStatusPage() {
  return (
    <Suspense fallback={<div className="h-56 animate-pulse rounded-xl border border-border bg-card" />}>
      <EventIntakeStatusContent />
    </Suspense>
  );
}
