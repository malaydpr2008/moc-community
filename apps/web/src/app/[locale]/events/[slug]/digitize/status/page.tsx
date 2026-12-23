"use client";

import { CheckCircle2, ClipboardCheck, Search, XCircle } from "lucide-react";
import { useParams, useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { Suspense, useCallback, useEffect, useState } from "react";

import { Link } from "@/i18n/routing";
import { fetchIntakeStatus, type IntakeReceipt } from "@/lib/events/intake-api";
import { LoadingBox } from "@/components/ui/loading-box";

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
    <div className="max-w-xl space-y-6 pb-10">
      <div className="space-y-2">
        <h1 className="font-heading text-[26px] font-extrabold leading-tight tracking-tight lg:text-[34px]">{t("statusPageTitle")}</h1>
        <p className="text-muted-foreground">{t("statusPageSubtitle")}</p>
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
          placeholder="DIG-XXXXXX"
          className="min-h-13 flex-1 rounded-[10px] border border-input bg-background px-4 font-mono text-base uppercase"
        />
        <button
          type="submit"
          disabled={busy || !code.trim()}
          className="inline-flex min-h-13 items-center justify-center gap-2 rounded-[10px] bg-primary px-6 text-[17px] font-bold text-primary-foreground disabled:opacity-60"
        >
          <Search className="h-5 w-5" />
          {t("checkButton")}
        </button>
      </form>

      {errorKind === "notFound" && (
        <p role="alert" className="border-l-[3px] border-destructive pl-3 text-base font-medium">
          {t("statusNotFound")}
        </p>
      )}
      {errorKind === "rateLimited" && (
        <p role="alert" className="border-l-[3px] border-destructive pl-3 text-base font-medium">
          {t("error.rateLimited")}
        </p>
      )}
      {errorKind === "network" && (
        <p role="alert" className="border-l-[3px] border-destructive pl-3 text-base font-medium">
          {t("statusFetchError")}
        </p>
      )}

      {receipt && (
        <div className="space-y-4 border-t border-border pt-5">
          <div className="flex items-center gap-3">
            {receipt.status === "REJECTED" || receipt.status === "UNDONE" ? (
              <XCircle className="h-7 w-7 shrink-0 text-rose-600" />
            ) : receipt.status === "AUTO_ADDED" ||
              receipt.status === "APPROVED" ||
              receipt.status === "MERGED" ? (
              <CheckCircle2 className="h-7 w-7 shrink-0 text-success dark:text-emerald-400" />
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
            {receipt.village_unit ? `, ${receipt.village_unit}` : ""}
          </p>
          <p className="text-base">
            {t(`statusNext.${receipt.is_late && receipt.status === "WAITING" ? "LATE" : receipt.status}`)}
          </p>
          {receipt.review_note && receipt.status === "REJECTED" && (
            <p className="rounded-lg bg-muted p-3 text-base">{receipt.review_note}</p>
          )}
          {!["REJECTED", "UNDONE"].includes(receipt.status) && (
            <p className="text-base">
              {t("statusOnList")}{" "}
              <Link
                href={`/events/${slug}/participants`}
                className="inline-flex min-h-12 items-center font-semibold text-primary underline underline-offset-4"
              >
                {t("openList")}
              </Link>
            </p>
          )}
          {receipt.items.length > 0 && (
            <ul className="divide-y divide-border border-y border-border">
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
                    className="py-3 text-base"
                  >
                    <span className="font-semibold">{modLabel}</span>, {catLabel}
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
    <Suspense fallback={<LoadingBox className="h-56 rounded-xl border border-border bg-card" />}>
      <EventIntakeStatusContent />
    </Suspense>
  );
}
