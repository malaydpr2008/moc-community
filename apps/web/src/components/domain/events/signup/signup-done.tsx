"use client";

import { CheckCircle2, ClipboardCheck, FileText, Search } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { SignInButton } from "@/components/domain/events/sign-in-button";
import { Link } from "@/i18n/routing";
import type { IntakeReceipt } from "@/lib/events/intake-api";
import { invoicePath } from "@/lib/events/invoice-api";
import { rupees } from "@/lib/events/invoice-labels";

/** What people see after sending: whether they are in, their number, the fee, and the invoice. */
export function SignupDone({
  slug,
  receipt,
  mine,
  signedIn,
  onAnother,
}: {
  slug: string;
  receipt: IntakeReceipt;
  /** A signed-in member signed up themselves, so their invoice is ready. */
  mine: boolean;
  signedIn: boolean;
  onAnother: () => void;
}) {
  const t = useTranslations("signup");
  const tIntake = useTranslations("intake");
  const isIn = receipt.status === "AUTO_ADDED";
  const link =
    "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-primary px-5 text-base font-semibold text-primary-foreground";

  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, []);

  return (
    <div className="mx-auto max-w-2xl space-y-5 pb-10">
      <div role="status" className="space-y-3 rounded-2xl border border-border bg-card p-5">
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
        {receipt.invoice && (
          <p className="text-base">
            {t("yourTotal")}:{" "}
            <strong className="text-2xl tabular-nums" data-testid="signup-total">
              {receipt.invoice.total > 0 ? rupees(receipt.invoice.total) : t("free")}
            </strong>
          </p>
        )}
        {receipt.invoice && receipt.invoice.total > 0 && (
          <p className="text-base">{t(isIn ? "payNote" : "payAfterApproval")}</p>
        )}
        <p className="text-base font-semibold">{t("keepNumber")}</p>
      </div>

      {receipt.invoice && (
        <section className="space-y-3 rounded-2xl border border-border bg-card p-5">
          <h2 className="font-heading text-lg font-bold">{t("invoiceHeading")}</h2>
          {mine && signedIn ? (
            <Link href={invoicePath(slug)} className={link}>
              <FileText className="h-5 w-5" aria-hidden="true" />
              {t("openInvoice")}
            </Link>
          ) : (
            <>
              <p className="text-base">{t(signedIn ? "invoiceInProfile" : "invoiceSignIn")}</p>
              {signedIn ? (
                <Link href="/me#my-invoices" className={link}>
                  <FileText className="h-5 w-5" aria-hidden="true" />
                  {t("openProfile")}
                </Link>
              ) : (
                <SignInButton next="/me">{t("signIn")}</SignInButton>
              )}
            </>
          )}
        </section>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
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
