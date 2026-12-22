"use client";

import { Check, Clock, FileText } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect } from "react";

import { Fact, LINE_BUTTON, MAIN_BUTTON, Steps, StepTitle } from "@/components/domain/events/signup/parts";
import { Reasons } from "@/components/domain/events/signup/start-step";
import { SignInButton } from "@/components/domain/events/sign-in-button";
import { ShareButton } from "@/components/domain/ShareButton";
import { EventInvite } from "@/components/domain/site/invite";
import { TextLink } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";
import type { IntakeReceipt } from "@/lib/events/intake-api";
import { invoicePath } from "@/lib/events/invoice-api";
import { rupees } from "@/lib/events/invoice-labels";
import type { SignupWho } from "@/lib/events/signup";
import { pickField } from "@/lib/pick";

/**
 * After sending: whether they are on the list, the number, the fee, and the one thing to do next. For
 * oneself that is the invoice, for somebody else the link to connect, for a guest an account.
 */
export function SignupDone({
  slug,
  receipt,
  who,
  child,
  onAnother,
}: {
  slug: string;
  receipt: IntakeReceipt;
  who: SignupWho;
  /** A child linked to the account: the parent keeps the entry. */
  child: { memberId: string } | null;
  onAnother: () => void;
}) {
  const t = useTranslations("signup");
  const ti = useTranslations("intake");
  const locale = useLocale();
  const isIn = receipt.status === "AUTO_ADDED";
  const isChange = receipt.request_type === "CORRECTION";
  const name = receipt.full_name;
  const statusPath = `/events/${slug}/digitize/status?code=${encodeURIComponent(receipt.reference_code)}`;
  const findPath = `/events/${slug}/participants?q=${encodeURIComponent(name)}`;
  const own = who === "SELF" || child !== null;
  const games = [...new Set(receipt.items.map((i) => pickField(locale, i, "module_label")))].filter(Boolean);
  const invoice = receipt.invoice;

  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, []);

  return (
    <div className="max-w-xl space-y-6 pb-6">
      <Steps at="done" />
      <div role="status" className="space-y-2.5">
        <span
          aria-hidden="true"
          className={`flex h-14 w-14 items-center justify-center rounded-full text-white ${isIn ? "bg-success dark:bg-emerald-700" : "bg-amber-700"}`}
        >
          {isIn ? <Check className="h-8 w-8" strokeWidth={3} /> : <Clock className="h-8 w-8" />}
        </span>
        <StepTitle>
          {isIn
            ? who === "SELF" || who === "GUEST"
              ? t("doneIn")
              : t("doneInName", { name })
            : t(isChange ? "doneChange" : "doneWaiting")}
        </StepTitle>
        <p className="text-[17px]">
          {isIn
            ? who === "SELF"
              ? t("doneSelf")
              : child
                ? t("doneChild")
                : who === "OTHER"
                  ? t("doneOther", { name })
                  : t("doneGuest")
            : t(receipt.is_late ? "doneLateHint" : isChange ? "doneChangeHint" : "doneWaitingHint")}
        </p>
      </div>

      <dl>
        <Fact label={t("number")}>
          <span className="tracking-wide" data-testid="signup-number">
            {receipt.reference_code}
          </span>
        </Fact>
        {games.length > 0 && <Fact label={t("step.events")}>{games.join(", ")}</Fact>}
        {invoice && (
          <Fact label={t("total")}>
            <span className="tabular-nums" data-testid="signup-total">
              {invoice.amount_open ? t("amountOpen") : invoice.total > 0 ? rupees(invoice.total) : t("free")}
            </span>
          </Fact>
        )}
      </dl>
      {invoice && invoice.total > 0 && (
        <p className="text-muted-foreground">{t(isIn ? "payOrganizer" : "payAfterApproval")}</p>
      )}

      <p className="text-muted-foreground">{t("purpose")}</p>

      {who === "OTHER" && !child && !isChange && (
        <section className="space-y-3 rounded-[14px] bg-accent p-4.5">
          <h2 className="font-heading text-[19px] font-bold">{t("letConnect", { name })}</h2>
          <p>{t(isIn ? "letConnectHint" : "letConnectLater", { name })}</p>
          <ShareButton title={t("connectTitle", { name })} text={t("connectText")} path={findPath} />
        </section>
      )}
      {who === "GUEST" && !isChange && (
        <section className="space-y-3.5 rounded-[14px] bg-accent p-4.5">
          <h2 className="font-heading text-[19px] font-bold">{t("keepInAccount")}</h2>
          <Reasons keys={["reason.see", "reason.nothing"]} />
          <SignInButton next={isIn ? findPath : statusPath} wide>
            {t("signUpConnect")}
          </SignInButton>
          <p className="text-muted-foreground">{t(isIn ? "signUpConnectHint" : "signUpConnectLater")}</p>
        </section>
      )}

      <div className="space-y-2.5">
        {own && invoice && (
          <Link
            href={invoicePath(slug, child ? { memberId: child.memberId } : undefined)}
            prefetch={false}
            className={MAIN_BUTTON}
          >
            <FileText className="h-5 w-5" aria-hidden="true" />
            {t("openInvoice")}
          </Link>
        )}
        {!isChange && (
          <button type="button" onClick={onAnother} className={LINE_BUTTON}>
            {ti("registerAnother")}
          </button>
        )}
      </div>

      {!isChange && <EventInvite />}

      <div>
        <div className="flex flex-col items-center">
          {!isIn && <TextLink href={statusPath}>{t("checkMine")}</TextLink>}
          <TextLink href={`/events/${slug}`}>{t("backToEvent")}</TextLink>
        </div>
      </div>
    </div>
  );
}
