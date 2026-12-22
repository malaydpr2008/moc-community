"use client";

import type { FestivalDetail, StaffInvoice, StaffInvoiceList } from "@moc-community/api-client";
import { ArrowLeft, IndianRupee, Printer, Send } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";

import { DocumentLangPicker } from "@/components/domain/events/document-lang-picker";
import { InvoiceCard } from "@/components/domain/events/invoice-card";
import { MarkPaidForm, UndoPaidForm } from "@/components/domain/events/mark-paid-form";
import { MoneyPanel } from "@/components/domain/events/money-panel";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchFestivalDetail } from "@/lib/events/api";
import { fetchStaffInvoices, giveInvoiceAgain, invoiceUrl } from "@/lib/events/invoice-api";
import { rupees, type DocumentLang } from "@/lib/events/invoice-labels";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** Spec 032 (FR-025, FR-027): find anyone's invoice, give the link again, print one or all. */
export function StaffInvoices({ slug }: { slug: string }) {
  const t = useTranslations("staffInvoices");
  const tInvoice = useTranslations("invoice");
  const locale = useLocale();
  const [festival, setFestival] = useState<FestivalDetail | null>(null);
  const [kind, setKind] = useState<"PERSON" | "TEAM">("PERSON");
  const [moduleId, setModuleId] = useState("");
  const [typed, setTyped] = useState("");
  const [words, setWords] = useState("");
  const [onlyOwing, setOnlyOwing] = useState(false);
  const [lang, setLang] = useState<DocumentLang>(locale === "hi" ? "hi" : "en");
  const [data, setData] = useState<StaffInvoiceList | null>(null);
  const [problem, setProblem] = useState<"denied" | "failed" | null>(null);
  const [onlyOne, setOnlyOne] = useState<string | null>(null);
  const [given, setGiven] = useState<{ number: string; text: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const [paying, setPaying] = useState<string | null>(null); // One number, or PICKED for all ticked ones.
  const [undoing, setUndoing] = useState<string | null>(null);
  const [changes, setChanges] = useState(0);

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
    setGiven(null);
    setPicked(new Set());
    setPaying(null);
    setUndoing(null);
    void load();
  }, [load]);

  useEffect(() => {
    const reset = () => setOnlyOne(null);
    window.addEventListener("afterprint", reset);
    return () => window.removeEventListener("afterprint", reset);
  }, []);

  const shown = useMemo(
    () => (data?.results ?? []).filter((i) => !onlyOwing || i.balance_due > 0),
    [data, onlyOwing],
  );
  const due = shown.reduce((sum, i) => sum + i.balance_due, 0);

  const finished = (text: string) => {
    setMessage(text);
    setPicked(new Set());
    setPaying(null);
    setUndoing(null);
    setChanges((n) => n + 1);
    void load();
  };
  const toggle = (number: string) =>
    setPicked((prev) => {
      const next = new Set(prev);
      if (!next.delete(number)) next.add(number);
      return next;
    });
  const chosen = (data?.results ?? []).filter((i) => picked.has(i.number) && i.balance_due > 0);

  const print = (number: string | null) => {
    flushSync(() => setOnlyOne(number));
    window.print();
  };

  const give = async (invoice: StaffInvoice) => {
    setMessage(null);
    const res = await orOffline(
      giveInvoiceAgain(
        slug,
        invoice.kind === "PERSON" && invoice.member_id
          ? { member_id: invoice.member_id }
          : { number: invoice.number },
      ),
    );
    if (!res.ok || !res.data) {
      setMessage(t("giveFailed"));
      return;
    }
    const text = tInvoice("shareText", {
      event: data ? pickField(locale, data.event, "title") : "",
      name: pickField(locale, invoice, "name"),
      number: res.data.number,
      amount: rupees(invoice.balance_due),
      link: invoiceUrl(locale, slug, res.data.token),
    });
    setGiven({ number: invoice.number, text });
  };

  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setMessage(t("copied"));
    } catch {
      setMessage(tInvoice("copyFailed"));
    }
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

        <MoneyPanel slug={slug} refreshKey={changes} />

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
            checked={onlyOwing}
            onChange={(e) => setOnlyOwing(e.target.checked)}
            className="h-6 w-6 shrink-0"
          />
          {t("onlyOwing")}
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
          <p className="text-base font-semibold">{t("dueTotal", { amount: rupees(due) })}</p>
        </div>
        {message && (
          <p role="status" className="text-base font-semibold">
            {message}
          </p>
        )}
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
          {shown.map((invoice) => (
            <li key={invoice.number} className="space-y-2 rounded-xl border border-border bg-card p-3">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4">
                <p className="min-w-0 break-words text-base font-bold">
                  {pickField(locale, invoice, "name")}
                  <span className="font-normal text-muted-foreground">
                    {invoice.village_unit ? ` · ${pickField(locale, invoice, "village_unit")}` : ""}
                  </span>
                </p>
                <p className="text-base font-bold tabular-nums">
                  {t(`state.${invoice.state}`)}
                  {invoice.balance_due > 0 ? ` · ${rupees(invoice.balance_due)}` : ""}
                </p>
              </div>
              <p className="break-words text-base text-muted-foreground">
                <span className="font-mono">{invoice.number}</span> ·{" "}
                {invoice.lines.map((l) => pickField(locale, l, "module_name")).join(", ")}
              </p>
              {invoice.photo_state === "WAITING" && (
                <p className="rounded-lg bg-sky-100 px-3 py-2 text-base font-semibold text-sky-950 dark:bg-sky-950/60 dark:text-sky-100">
                  {t("photoWaiting")}
                </p>
              )}
              {invoice.balance_due > 0 && (
                <label className="flex min-h-12 cursor-pointer items-center gap-3 text-base font-medium">
                  <input
                    type="checkbox"
                    checked={picked.has(invoice.number)}
                    onChange={() => toggle(invoice.number)}
                    className="h-6 w-6 shrink-0"
                  />
                  {t("pick")}
                </label>
              )}
              <div className="flex flex-wrap gap-2">
                {invoice.balance_due > 0 && (
                  <button
                    type="button"
                    onClick={() => setPaying(invoice.number)}
                    className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground"
                  >
                    <IndianRupee className="h-5 w-5" aria-hidden="true" />
                    {t("markPaid")}
                  </button>
                )}
                {invoice.paid_amount > 0 && (
                  <button
                    type="button"
                    onClick={() => setUndoing(invoice.number)}
                    className="inline-flex min-h-12 items-center rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
                  >
                    {t("undoPaid")}
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => print(invoice.number)}
                  className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
                >
                  <Printer className="h-5 w-5" aria-hidden="true" />
                  {t("printOne")}
                </button>
                <button
                  type="button"
                  onClick={() => void give(invoice)}
                  className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
                >
                  <Send className="h-5 w-5" aria-hidden="true" />
                  {t("give")}
                </button>
              </div>
              {paying === invoice.number && (
                <MarkPaidForm
                  slug={slug}
                  invoices={[invoice]}
                  onDone={finished}
                  onCancel={() => setPaying(null)}
                />
              )}
              {undoing === invoice.number && (
                <UndoPaidForm
                  slug={slug}
                  number={invoice.number}
                  onDone={finished}
                  onCancel={() => setUndoing(null)}
                />
              )}
              {given?.number === invoice.number && (
                <div className="space-y-2 rounded-lg bg-muted/50 p-3">
                  <p className="text-base">{t("giveHint")}</p>
                  <p className="whitespace-pre-line break-all rounded bg-background p-2 text-base">
                    {given.text}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <a
                      href={`https://wa.me/?text=${encodeURIComponent(given.text)}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-12 items-center rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground"
                    >
                      {t("whatsapp")}
                    </a>
                    <button
                      type="button"
                      onClick={() => void copy(given.text)}
                      className="min-h-12 rounded-lg border border-border bg-card px-4 text-base font-semibold"
                    >
                      {t("copy")}
                    </button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
        {chosen.length > 0 && (
          <div className="sticky bottom-20 z-20 lg:bottom-4">
            {paying === "PICKED" ? (
              <MarkPaidForm
                slug={slug}
                invoices={chosen}
                onDone={finished}
                onCancel={() => setPaying(null)}
              />
            ) : (
              <button
                type="button"
                onClick={() => setPaying("PICKED")}
                className="min-h-14 w-full rounded-xl bg-primary px-5 text-base font-bold text-primary-foreground shadow-lg"
              >
                {t("markPicked", {
                  count: chosen.length,
                  amount: rupees(chosen.reduce((sum, i) => sum + i.balance_due, 0)),
                })}
              </button>
            )}
          </div>
        )}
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
