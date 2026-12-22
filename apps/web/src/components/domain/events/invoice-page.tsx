"use client";

import type { Invoice } from "@moc-community/api-client";
import { ArrowLeft, FileText, Printer, Share2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { DocumentLangPicker } from "@/components/domain/events/document-lang-picker";
import { InvoiceCard } from "@/components/domain/events/invoice-card";
import { SignInButton } from "@/components/domain/events/sign-in-button";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchMyInvoice, invoicePath } from "@/lib/events/invoice-api";
import { inLang, rupees, type DocumentLang } from "@/lib/events/invoice-labels";

/** Save or print, and share as a message. The page itself opens only for its owner. */
function InvoiceActions({ invoice }: { invoice: Invoice }) {
  const t = useTranslations("invoice");
  const locale = useLocale();
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);

  const share = async () => {
    const lang = locale === "hi" ? "hi" : "en";
    const text = t("shareText", {
      event: inLang(lang, invoice.event?.title, invoice.event?.title_hi),
      name: inLang(lang, invoice.name, invoice.name_hi),
      number: invoice.number,
      amount: rupees(invoice.total),
      games: invoice.lines.map((l) => inLang(lang, l.module_name, l.module_name_hi)).join(", "),
    });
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

/** ADR 0003: opens for the person, a parent linked to them, and the captain of the team. */
export function InvoicePage({
  slug,
  memberId,
  teamEntryId,
}: {
  slug: string;
  memberId?: string;
  teamEntryId?: string;
}) {
  const t = useTranslations("invoice");
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const signedIn = session.authenticated;
  const [invoice, setInvoice] = useState<Invoice | null>(null);
  const [problem, setProblem] = useState<"signIn" | "none" | "offline" | null>(null);
  const [lang, setLang] = useState<DocumentLang>(locale === "hi" ? "hi" : "en");

  const load = useCallback(async () => {
    setProblem(null);
    setInvoice(null);
    const res = await orOffline(fetchMyInvoice(slug, { memberId, teamEntryId }));
    if (res.ok && res.data) setInvoice(res.data);
    else if (res.status === 401 || res.status === 403) setProblem("signIn");
    else setProblem(res.status === 404 ? "none" : "offline");
  }, [slug, memberId, teamEntryId]);

  useEffect(() => {
    if (isLoading) return;
    if (signedIn) void load();
    else setProblem("signIn");
  }, [isLoading, signedIn, load]);

  return (
    <div className="mx-auto max-w-2xl space-y-5 pb-10 print:max-w-none print:space-y-0 print:pb-0">
      <Link
        href={signedIn ? "/me" : `/events/${slug}`}
        className="inline-flex min-h-12 items-center gap-2 text-base font-medium text-muted-foreground hover:text-foreground print:hidden"
      >
        <ArrowLeft className="h-5 w-5" aria-hidden="true" />
        {t(signedIn ? "backToProfile" : "backToEvent")}
      </Link>

      {problem && (
        <div role="alert" className="space-y-3 rounded-xl border border-border bg-card p-5 text-base">
          <p>{t(`problem.${problem}`)}</p>
          {problem === "signIn" && (
            <SignInButton next={invoicePath(slug, { memberId, teamEntryId })}>{t("signIn")}</SignInButton>
          )}
          {problem === "none" && (
            <Link
              href="/me"
              className="inline-flex min-h-12 items-center rounded-lg bg-primary px-5 font-semibold text-primary-foreground"
            >
              {t("openProfile")}
            </Link>
          )}
          {problem === "offline" && (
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
            <p className="text-base">{t("keepNote")}</p>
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
