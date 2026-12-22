"use client";

import type { Invoice } from "@moc-community/api-client";
import { ArrowLeft, FileText, Printer, Share2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { DocumentLangPicker } from "@/components/domain/events/document-lang-picker";
import { InvoiceCard } from "@/components/domain/events/invoice-card";
import { InvoicePhoto } from "@/components/domain/events/invoice-photo";
import { Link } from "@/i18n/routing";
import { fetchInvoice, invoicePath, invoiceUrl } from "@/lib/events/invoice-api";
import { inLang, rupees, type DocumentLang } from "@/lib/events/invoice-labels";

/** Save or print, and share: on the invoice page and right after signing up. */
export function InvoiceActions({
  slug,
  token,
  invoice,
}: {
  slug: string;
  token: string;
  invoice: Invoice;
}) {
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
      amount: rupees(invoice.balance_due),
      link: invoiceUrl(locale, slug, token),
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
          onClick={() => void share()}
          className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground"
        >
          <Share2 className="h-5 w-5" aria-hidden="true" />
          {copied ? t("copied") : t("share")}
        </button>
        <button
          type="button"
          onClick={() => window.print()}
          className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold"
        >
          <Printer className="h-5 w-5" aria-hidden="true" />
          {t("print")}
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

type Problem = "noLink" | "notFound" | "busy" | "offline";

/** Spec 032 (FR-005): the private invoice page. The secret in the address opens it, nothing else. */
export function InvoicePage({ slug }: { slug: string }) {
  const t = useTranslations("invoice");
  const locale = useLocale();
  const [token, setToken] = useState<string | null>(null);
  const [invoice, setInvoice] = useState<Invoice | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [lang, setLang] = useState<DocumentLang>(locale === "hi" ? "hi" : "en");

  useEffect(() => {
    const read = () => setToken(window.location.hash.replace(/^#/, "").trim());
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);

  const load = useCallback(async (value: string, quiet = false) => {
    setProblem(null);
    if (!quiet) setInvoice(null);
    if (!value) {
      setProblem("noLink");
      return;
    }
    try {
      const res = await fetchInvoice(value);
      if (res.ok && res.data) setInvoice(res.data);
      else setProblem(res.status === 404 ? "notFound" : res.status === 429 ? "busy" : "offline");
    } catch {
      setProblem("offline");
    }
  }, []);

  useEffect(() => {
    if (token !== null) void load(token);
  }, [token, load]);

  return (
    <div className="mx-auto max-w-2xl space-y-5 pb-10 print:max-w-none print:space-y-0 print:pb-0">
      <Link
        href={`/events/${slug}`}
        className="inline-flex min-h-12 items-center gap-2 text-base font-medium text-muted-foreground hover:text-foreground print:hidden"
      >
        <ArrowLeft className="h-5 w-5" aria-hidden="true" />
        {t("backToEvent")}
      </Link>

      {problem && (
        <div role="alert" className="space-y-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-base text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
          <p>{t(`problem.${problem}`)}</p>
          {(problem === "busy" || problem === "offline") && token && (
            <button
              type="button"
              onClick={() => void load(token)}
              className="min-h-12 rounded-lg border border-current px-4 font-semibold"
            >
              {t("tryAgain")}
            </button>
          )}
        </div>
      )}

      {!problem && !invoice && (
        <div className="h-64 animate-pulse rounded-2xl border border-border bg-card" />
      )}

      {invoice?.event && token && (
        <>
          <div className="space-y-3 print:hidden">
            <p className="text-base">{t("keepNote")}</p>
            <InvoiceActions slug={slug} token={token} invoice={invoice} />
            <DocumentLangPicker value={lang} onChange={setLang} />
          </div>
          <InvoiceCard
            invoice={invoice}
            event={invoice.event}
            lang={lang}
            renderTeamLink={(teamToken) => (
              <Link
                href={invoicePath(slug, teamToken)}
                onClick={() => setToken(teamToken)}
                className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-stone-400 px-4 font-semibold print:hidden"
              >
                <FileText className="h-5 w-5" aria-hidden="true" />
                {t("openTeam")}
              </Link>
            )}
          />
          <InvoicePhoto token={token} invoice={invoice} onSent={() => void load(token, true)} />
        </>
      )}
    </div>
  );
}
