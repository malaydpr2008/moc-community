"use client";

import type { Invoice } from "@moc-community/api-client";
import { CheckCircle2, ClipboardCheck, Search } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { InvoiceCard } from "@/components/domain/events/invoice-card";
import { InvoiceActions } from "@/components/domain/events/invoice-page";
import { InvoicePhoto } from "@/components/domain/events/invoice-photo";
import { Link } from "@/i18n/routing";
import type { IntakeReceipt } from "@/lib/events/intake-api";
import { fetchInvoice, invoicePath } from "@/lib/events/invoice-api";

/** What people see after sending: whether they are in, their number, and the invoice to keep. */
export function SignupDone({
  slug,
  receipt,
  onAnother,
}: {
  slug: string;
  receipt: IntakeReceipt;
  onAnother: () => void;
}) {
  const t = useTranslations("signup");
  const tIntake = useTranslations("intake");
  const locale = useLocale();
  const token = receipt.invoice?.token ?? "";
  const [invoice, setInvoice] = useState<Invoice | null>(null);
  const [failed, setFailed] = useState(false);
  const isIn = receipt.status === "AUTO_ADDED";

  const load = useCallback(async () => {
    if (!token) return;
    setFailed(false);
    const res = await fetchInvoice(token).catch(() => null);
    if (res?.ok && res.data) setInvoice(res.data);
    else setFailed(true);
  }, [token]);

  useEffect(() => {
    window.scrollTo({ top: 0 });
    void load();
  }, [load]);

  return (
    <div className="mx-auto max-w-2xl space-y-5 pb-10 print:max-w-none print:space-y-0 print:pb-0">
      <div
        role="status"
        className="space-y-3 rounded-2xl border border-border bg-card p-5 print:hidden"
      >
        <div className="flex items-center gap-3">
          {isIn ? (
            <CheckCircle2 className="h-10 w-10 shrink-0 text-emerald-600" aria-hidden="true" />
          ) : (
            <ClipboardCheck className="h-10 w-10 shrink-0 text-amber-600" aria-hidden="true" />
          )}
          <div>
            <h1 className="font-heading text-2xl font-bold">{t(isIn ? "doneIn" : "doneWaiting")}</h1>
            <p className="text-base text-muted-foreground">
              {t(isIn ? "doneInHint" : receipt.is_late ? "doneLateHint" : "doneWaitingHint")}
            </p>
          </div>
        </div>
        <p className="text-base">
          {tIntake("referenceLabel")}:{" "}
          <strong className="font-mono text-2xl tracking-wider" data-testid="signup-number">
            {receipt.reference_code}
          </strong>
        </p>
        {token && <p className="text-base font-semibold">{t("keepIt")}</p>}
        {token && invoice && <InvoiceActions slug={slug} token={token} invoice={invoice} />}
        {failed && (
          <p role="alert" className="text-base">
            {t("invoiceLater")}{" "}
            <Link href={invoicePath(slug, token)} className="font-semibold text-primary underline">
              {t("openInvoice")}
            </Link>
          </p>
        )}
      </div>

      {invoice?.event && (
        <InvoiceCard invoice={invoice} event={invoice.event} lang={locale === "hi" ? "hi" : "en"} />
      )}
      {token && invoice && (
        <InvoicePhoto token={token} invoice={invoice} onSent={() => void load()} />
      )}

      <div className="grid gap-3 sm:grid-cols-2 print:hidden">
        <button
          type="button"
          onClick={onAnother}
          className="min-h-12 rounded-lg border border-border bg-card px-4 text-base font-semibold hover:border-primary"
        >
          {tIntake("registerAnother")}
        </button>
        <Link
          href={`/events/${slug}/register/status?code=${encodeURIComponent(receipt.reference_code)}`}
          className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold hover:border-primary"
        >
          <Search className="h-5 w-5" aria-hidden="true" />
          {tIntake("checkStatus")}
        </Link>
      </div>
    </div>
  );
}
