"use client";

import type { Invoice } from "@moc-community/api-client";
import { ArrowLeft, FileText, Printer, Share2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { DocumentLangPicker } from "@/components/domain/events/document-lang-picker";
import { invoiceShareText } from "@/components/domain/events/invoice-share";
import { InvoiceCard } from "@/components/domain/events/invoice-card";
import { SignInButton } from "@/components/domain/events/sign-in-button";
import { useSite } from "@/components/domain/site-provider";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchMyInvoice, fetchPublicInvoice, invoicePath } from "@/lib/events/invoice-api";
import type { DocumentLang } from "@/lib/events/invoice-labels";

/** Save or print, and share as a message with the link. */
function InvoiceActions({ invoice }: { invoice: Invoice }) {
  const t = useTranslations("invoice");
  const locale = useLocale();
  const { site } = useSite();
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);

  const share = async () => {
    if (!invoice.event) return;
    const text = invoiceShareText({ t, locale, site, invoice, event: invoice.event });
    setCopyFailed(false);
    if (typeof navigator !== "undefined" && navigator.share) {
      try {
        await navigator.share({ text });
        return;
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
      }
    }
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      setCopyFailed(true);
    }
  };

  return (
    <div className="space-y-2 print:hidden">
      <div className="grid gap-3 sm:grid-cols-2">
        <button
          type="button"
          onClick={() => window.print()}
          className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground"
        >
          <Printer className="h-5 w-5" aria-hidden="true" />
          {t("print")}
        </button>
        <button
          type="button"
          onClick={() => void share()}
          className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold"
        >
          <Share2 className="h-5 w-5" aria-hidden="true" />
          {copied ? t("copied") : t("share")}
        </button>
      </div>
      {copyFailed && (
        <p role="alert" className="text-base text-rose-700 dark:text-rose-300">
          {t("copyFailed")}
        </p>
      )}
    </div>
  );
}

type Problem = "signIn" | "none" | "notOnList" | "busy" | "offline";

/**
 * ADR 0007: by person number or team it opens for everyone, like the public list. Without them it
 * is my own invoice or my child's, which also has what still waits for approval.
 */
export function InvoicePage({
  slug,
  personNumber,
  memberId,
  teamEntryId,
}: {
  slug: string;
  personNumber?: string;
  memberId?: string;
  teamEntryId?: string;
}) {
  const t = useTranslations("invoice");
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const signedIn = session.authenticated;
  const isPublic = Boolean(personNumber || teamEntryId);
  const [invoice, setInvoice] = useState<Invoice | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [lang, setLang] = useState<DocumentLang>(locale === "hi" ? "hi" : "en");

  const load = useCallback(async () => {
    setProblem(null);
    setInvoice(null);
    const res = await orOffline(
      isPublic
        ? fetchPublicInvoice(slug, { personNumber, teamEntryId })
        : fetchMyInvoice(slug, { memberId }),
    );
    if (res.ok && res.data) setInvoice(res.data);
    else if (res.status === 404 || (isPublic && res.status === 400)) {
      setProblem(isPublic ? "notOnList" : "none");
    } else if (res.status === 429) setProblem("busy");
    else setProblem(res.status === 401 || res.status === 403 ? "signIn" : "offline");
  }, [slug, isPublic, personNumber, memberId, teamEntryId]);

  useEffect(() => {
    if (isLoading) return;
    if (signedIn || isPublic) void load();
    else setProblem("signIn");
  }, [isLoading, signedIn, isPublic, load]);

  const listHref = `/events/${slug}/participants`;

  return (
    <div className="mx-auto max-w-2xl space-y-5 pb-10 print:max-w-none print:space-y-0 print:pb-0">
      <Link
        href={isPublic ? listHref : signedIn ? "/me" : `/events/${slug}`}
        className="inline-flex min-h-12 items-center gap-2 text-base font-medium text-muted-foreground hover:text-foreground print:hidden"
      >
        <ArrowLeft className="h-5 w-5" aria-hidden="true" />
        {t(isPublic ? "backToList" : signedIn ? "backToProfile" : "backToEvent")}
      </Link>

      {problem && (
        <div role="alert" className="space-y-3 rounded-xl border border-border bg-card p-5 text-base">
          <p>{t(`problem.${problem}`)}</p>
          {problem === "signIn" && (
            <SignInButton next={invoicePath(slug, { memberId })}>{t("signIn")}</SignInButton>
          )}
          {problem === "signIn" && (
            <Link href={listHref} className="inline-flex min-h-12 items-center font-semibold text-primary underline">
              {t("findInList")}
            </Link>
          )}
          {(problem === "none" || problem === "notOnList") && (
            <Link
              href={problem === "none" ? "/me" : listHref}
              className="inline-flex min-h-12 items-center rounded-lg bg-primary px-5 font-semibold text-primary-foreground"
            >
              {t(problem === "none" ? "openProfile" : "findInList")}
            </Link>
          )}
          {(problem === "offline" || problem === "busy") && (
            <button
              type="button"
              onClick={() => void load()}
              className="min-h-12 rounded-lg border border-border px-4 font-semibold"
            >
              {t("tryAgain")}
            </button>
          )}
        </div>
      )}

      {!problem && !invoice && (
        <div className="h-64 animate-pulse rounded-2xl border border-border bg-card" />
      )}

      {invoice?.event && (
        <>
          <div className="space-y-3 print:hidden">
            <p className="text-base">{t(isPublic ? "keepNotePublic" : "keepNote")}</p>
            <InvoiceActions invoice={invoice} />
            <DocumentLangPicker value={lang} onChange={setLang} />
          </div>
          <InvoiceCard
            invoice={invoice}
            event={invoice.event}
            lang={lang}
            renderTeamLink={(id) => (
              <Link
                href={invoicePath(slug, { teamEntryId: id })}
                className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-stone-400 px-4 font-semibold print:hidden"
              >
                <FileText className="h-5 w-5" aria-hidden="true" />
                {t("openTeam")}
              </Link>
            )}
          />
        </>
      )}
    </div>
  );
}
