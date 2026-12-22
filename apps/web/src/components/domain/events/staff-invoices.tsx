"use client";

import type { FestivalDetail, StaffInvoiceList } from "@moc-community/api-client";
import { ArrowLeft, MessageCircle, Printer } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";

import { DocumentLangPicker } from "@/components/domain/events/document-lang-picker";
import { invoiceShareText } from "@/components/domain/events/invoice-share";
import { InvoiceCard } from "@/components/domain/events/invoice-card";
import { useSite } from "@/components/domain/site-provider";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchFestivalDetail } from "@/lib/events/api";
import { fetchStaffInvoices } from "@/lib/events/invoice-api";
import { rupees, type DocumentLang } from "@/lib/events/invoice-labels";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** Spec 034: find anyone's invoice and print one or all, for people who are not signed in. */
export function StaffInvoices({ slug }: { slug: string }) {
  const t = useTranslations("staffInvoices");
  const tInvoice = useTranslations("invoice");
  const locale = useLocale();
  const { site } = useSite();
  const [festival, setFestival] = useState<FestivalDetail | null>(null);
  const [kind, setKind] = useState<"PERSON" | "TEAM">("PERSON");
  const [moduleId, setModuleId] = useState("");
  const [typed, setTyped] = useState("");
  const [words, setWords] = useState("");
  const [onlyWithFee, setOnlyWithFee] = useState(false);
  const [lang, setLang] = useState<DocumentLang>(locale === "hi" ? "hi" : "en");
  const [data, setData] = useState<StaffInvoiceList | null>(null);
  const [problem, setProblem] = useState<"denied" | "failed" | null>(null);
  const [onlyOne, setOnlyOne] = useState<string | null>(null);

  useEffect(() => {
    void orOffline(fetchFestivalDetail(slug)).then((r) => r.ok && setFestival(r.data));
  }, [slug]);

  useEffect(() => {
    const timer = window.setTimeout(() => setWords(typed.trim()), 400);
    return () => window.clearTimeout(timer);
  }, [typed]);

  const asked = useRef(0);
  const load = useCallback(async () => {
    const mine = ++asked.current;
    const res = await orOffline(fetchStaffInvoices(slug, { kind, moduleId, q: words }));
    // A slow answer to an earlier search must not replace the newer one.
    if (mine !== asked.current) return;
    if (res.ok && res.data) {
      setData(res.data);
      setProblem(null);
    } else setProblem(res.status === 401 || res.status === 403 ? "denied" : "failed");
  }, [slug, kind, moduleId, words]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const reset = () => setOnlyOne(null);
    window.addEventListener("afterprint", reset);
    return () => window.removeEventListener("afterprint", reset);
  }, []);

  const shown = useMemo(
    () => (data?.results ?? []).filter((i) => !onlyWithFee || i.total > 0 || i.state === "OPEN"),
    [data, onlyWithFee],
  );
  const total = shown.reduce((sum, i) => sum + i.total, 0);

  const print = (number: string | null) => {
    flushSync(() => setOnlyOne(number));
    window.print();
  };

  if (problem === "denied") {
    return <p className="mx-auto max-w-3xl rounded-xl border border-border bg-card p-5 text-base">{t("denied")}</p>;
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5 pb-10 print:max-w-none print:space-y-0 print:pb-0">
      <div className="space-y-4 print:hidden">
        <Link
          href={`/work/events/${slug}`}
          className="inline-flex min-h-12 items-center gap-2 text-base font-semibold text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          {t("back")}
        </Link>
        <header className="space-y-1">
          <h1 className="font-heading text-2xl font-bold">{t("title")}</h1>
          <p className="text-base text-muted-foreground">{t("hint")}</p>
        </header>

        <div className="grid grid-cols-2 gap-2">
          {(["PERSON", "TEAM"] as const).map((k) => (
            <button
              key={k}
              type="button"
              aria-pressed={kind === k}
              onClick={() => setKind(k)}
              className={cn(
                "min-h-12 rounded-lg border px-3 text-base font-semibold",
                kind === k ? "border-primary bg-primary text-primary-foreground" : "border-border bg-card",
              )}
            >
              {t(k === "PERSON" ? "people" : "teams")}
            </button>
          ))}
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block space-y-1">
            <span className="text-base font-medium">{t("search")}</span>
            <input
              type="search"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              placeholder={t("searchHint")}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-base font-medium">{t("game")}</span>
            <select
              value={moduleId}
              onChange={(e) => setModuleId(e.target.value)}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            >
              <option value="">{t("allGames")}</option>
              {(festival?.modules ?? []).map((m) => (
                <option key={m.id} value={m.id}>
                  {pickField(locale, m, "name")}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="flex min-h-12 cursor-pointer items-center gap-3 text-base font-medium">
          <input
            type="checkbox"
            checked={onlyWithFee}
            onChange={(e) => setOnlyWithFee(e.target.checked)}
            className="h-6 w-6 shrink-0"
          />
          {t("onlyWithFee")}
        </label>
        <DocumentLangPicker value={lang} onChange={setLang} />
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={shown.length === 0}
            onClick={() => print(null)}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-60"
          >
            <Printer className="h-5 w-5" aria-hidden="true" />
            {t("printAll", { count: shown.length })}
          </button>
          <p className="text-base font-semibold">{t("feeTotal", { amount: rupees(total) })}</p>
        </div>
        {problem === "failed" && (
          <p role="alert" className="text-base">
            {t("loadFailed")}{" "}
            <button type="button" onClick={() => void load()} className="min-h-12 font-semibold text-primary underline">
              {tInvoice("tryAgain")}
            </button>
          </p>
        )}
        {!data && !problem && <div className="h-40 animate-pulse rounded-xl border border-border bg-card" />}
        {data && shown.length === 0 && (
          <p className="rounded-xl border border-dashed border-border p-6 text-center text-base">
            {t("empty")}
          </p>
        )}
        <ul className="space-y-2">
          {data && shown.map((invoice) => (
            <li key={invoice.number} className="space-y-2 rounded-xl border border-border bg-card p-3">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4">
                <p className="min-w-0 break-words text-base font-bold">
                  {pickField(locale, invoice, "name")}
                  <span className="font-normal text-muted-foreground">
                    {invoice.village_unit ? ` · ${pickField(locale, invoice, "village_unit")}` : ""}
                  </span>
                </p>
                <p className="text-base font-bold tabular-nums">
                  {invoice.state === "TO_PAY" ? rupees(invoice.total) : t(`state.${invoice.state}`)}
                </p>
              </div>
              <p className="break-words text-base text-muted-foreground">
                <span className="font-mono">
                  {[invoice.person_number, invoice.number].filter(Boolean).join(" · ")}
                </span>{" "}
                ·{" "}
                {invoice.lines.map((l) => pickField(locale, l, "module_name")).join(", ")}
              </p>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => print(invoice.number)}
                  className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
                >
                  <Printer className="h-5 w-5" aria-hidden="true" />
                  {t("printOne")}
                </button>
                <a
                  href={`https://wa.me/?text=${encodeURIComponent(
                    invoiceShareText({ t: tInvoice, locale, site, invoice, event: data.event }),
                  )}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
                >
                  <MessageCircle className="h-5 w-5" aria-hidden="true" />
                  {t("sendOne")}
                </a>
              </div>
            </li>
          ))}
        </ul>
      </div>

      {data && (
        <div className="hidden print:block">
          {shown
            .filter((i) => onlyOne === null || i.number === onlyOne)
            .map((invoice) => (
              <InvoiceCard
                key={invoice.number}
                invoice={invoice}
                event={data.event}
                lang={lang}
                className="mb-8"
              />
            ))}
        </div>
      )}
    </div>
  );
}
