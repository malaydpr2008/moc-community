"use client";

import type { PaperworkPackResponse } from "@moc-community/api-client";
import { Printer, RotateCw } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Do, Nothing, PageHead, SOFT, Waits } from "@/components/domain/event-desk/bits";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { useHeadReady } from "@/components/domain/events/document-header";
import { PaperPreview } from "@/components/domain/events/papers/paper-preview";
import type { PaperCommon } from "@/components/domain/events/papers/paper-frame";
import { BUTTON, DARK, troubleOf, type Trouble } from "@/components/domain/news/bits";
import { orOffline } from "@/lib/connection";
import { fetchFestivalPaperworkPack, type PaperworkPackQuery } from "@/lib/events/api";
import type { DocumentLang } from "@/lib/events/document-lang";
import { papersHref } from "@/lib/events/papers";
import { cn } from "@/lib/utils";

/** A logo that is still on its way would be missing on the paper. */
async function printNow() {
  const coming = [...document.querySelectorAll<HTMLImageElement>("[data-paper] img")].filter((img) => !img.complete);
  if (coming.length) await Promise.all(coming.map((img) => img.decode().catch(() => undefined)));
  window.print();
}

const LANGS: readonly DocumentLang[] = ["en", "hi", "both"];
const LANG_KEY = "moc:papers:lang";

/** The language of the paper: that of the screen, until somebody chooses another one on this device. */
export function usePaperLang(): [DocumentLang, (lang: DocumentLang) => void] {
  const locale = useLocale();
  const [lang, setLang] = React.useState<DocumentLang>(locale === "hi" ? "hi" : "en");
  React.useEffect(() => {
    try {
      const kept = LANGS.find((l) => l === window.localStorage.getItem(LANG_KEY));
      if (kept) setLang(kept);
    } catch {
      // Private browsing: it is only not remembered.
    }
  }, []);
  const choose = (next: DocumentLang) => {
    setLang(next);
    try {
      window.localStorage.setItem(LANG_KEY, next);
    } catch {
      // As above.
    }
  };
  return [lang, choose];
}

export interface Pack {
  data: PaperworkPackResponse | null;
  trouble: Trouble | "";
  again: () => void;
}

/** The rows for the papers. `null`: these papers need none. */
export function usePack(query: PaperworkPackQuery | null): Pack {
  const { slug } = useEventDesk();
  const key = query ? JSON.stringify(query) : "";
  const [answer, setAnswer] = React.useState<{ key: string; data: Pack["data"]; trouble: Pack["trouble"] }>({ key: "", data: null, trouble: "" });
  const [turn, setTurn] = React.useState(0);
  React.useEffect(() => {
    if (!key) return;
    let here = true;
    void orOffline(fetchFestivalPaperworkPack(slug, JSON.parse(key) as PaperworkPackQuery)).then((res) => {
      if (here) setAnswer({ key, data: res.ok ? res.data : null, trouble: res.ok ? "" : troubleOf(res.status) });
    });
    return () => {
      here = false;
    };
  }, [slug, key, turn]);
  const again = React.useCallback(() => setTurn((n) => n + 1), []);
  const own = answer.key === key;
  return { data: own ? answer.data : null, trouble: own ? answer.trouble : "", again };
}

/** What to choose on the left, the pages on the right; on a phone below each other. The button says how many pages come. */
export function PrintFrame({
  title,
  sub,
  options,
  pack,
  chosen,
  children,
}: {
  title: string;
  sub?: string;
  options?: React.ReactNode;
  /** Undefined for papers that need no rows of the server. */
  pack?: Pack;
  /** False while nothing is ticked. */
  chosen: boolean;
  children: (common: PaperCommon) => React.ReactNode;
}) {
  const t = useTranslations("papers");
  const tDesk = useTranslations("desk");
  const { slug, festival } = useEventDesk();
  const [lang, setLang] = usePaperLang();
  const [pages, setPages] = React.useState(0);
  const [opened] = React.useState(() => new Date().toISOString());
  const headReady = useHeadReady(slug);
  React.useEffect(() => {
    // In new browsers scrollTo gives something back, which React would take for a clean-up.
    window.scrollTo(0, 0);
  }, []);
  const ready = chosen && headReady && (!pack || pack.data !== null);
  const printedAt = pack?.data?.generated_at ?? opened;
  // Kept while only the number of pages changes: counting the pages of a large event takes a moment.
  const sheets = React.useMemo(
    () => (ready && festival ? children({ event: { ...festival, slug, title: festival.title ?? "" }, lang, printedAt }) : null),
    [ready, festival, slug, lang, printedAt, children],
  );
  if (!festival) return null;

  const button = (className: string) => (
    <button type="button" disabled={!ready || pages === 0} onClick={() => void printNow()} className={cn(BUTTON, DARK, "w-full", className)}>
      <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
      {t("print", { count: ready ? pages : 0 })}
    </button>
  );
  return (
    <div className="space-y-4 print:space-y-0">
      <PageHead title={title} sub={sub} back={{ href: papersHref(slug), label: t("title") }} />
      <div className="gap-8 space-y-6 lg:grid lg:grid-cols-[340px_minmax(0,1fr)] lg:items-start lg:space-y-0 print:block print:space-y-0">
        {/* On a computer it stays beside the pages, and scrolls by itself where the window is too low for it. */}
        <div className="space-y-5 lg:sticky lg:top-[calc(var(--head,69px)+0.75rem)] lg:max-h-[calc(100vh-var(--head,69px)-1.5rem)] lg:overflow-y-auto lg:px-1 lg:pb-2 print:hidden">
          {options}
          <fieldset className="space-y-2">
            <legend className="text-[17px] font-bold">{t("lang")}</legend>
            <div className="grid grid-cols-3 gap-2">
              {LANGS.map((l) => (
                <Do key={l} look={l === lang ? "dark" : "line"} aria-pressed={l === lang} onClick={() => setLang(l)} className="px-2">
                  {t(`langs.${l}`)}
                </Do>
              ))}
            </div>
          </fieldset>
        </div>
        <section aria-label={t("preview")} className="min-w-0">
          {chosen && (
            <div className="sticky top-[var(--head,69px)] z-10 mb-4 hidden items-center gap-4 border-b border-border bg-background py-2.5 lg:flex print:hidden">
              {button("max-w-72 shrink-0")}
              <p className="text-muted-foreground">{t("pdf")}</p>
            </div>
          )}
          {!chosen ? (
            <Nothing>{t("tickFirst")}</Nothing>
          ) : pack?.trouble ? (
            <div role="alert" className={cn(SOFT, "space-y-3 print:hidden")}>
              <p className="font-semibold">{pack.trouble === "denied" ? t("denied") : tDesk(pack.trouble)}</p>
              {pack.trouble !== "denied" && (
                <Do icon={RotateCw} onClick={pack.again}>
                  {t("again")}
                </Do>
              )}
            </div>
          ) : !ready ? (
            <Waits what={t("loading")} />
          ) : (
            <PaperPreview label={t("preview")} onPages={setPages}>
              {sheets}
            </PaperPreview>
          )}
        </section>
      </div>
      {/* On a phone it stays above the menu, however long the preview is. */}
      {chosen && <div className="sticky bottom-[72px] z-20 rounded-[10px] bg-background lg:hidden print:hidden">{button("shadow-lg")}</div>}
    </div>
  );
}

/** A line with a box to tick. */
export function TickRow({ on, onChange, title, children }: { on: boolean; onChange: (on: boolean) => void; title: string; children?: React.ReactNode }) {
  return (
    <li>
      <label className="flex min-h-14 cursor-pointer items-start gap-3 py-2.5">
        <input type="checkbox" checked={on} onChange={(e) => onChange(e.target.checked)} className="mt-0.5 h-6 w-6 shrink-0 accent-foreground" />
        <span className="min-w-0">
          <span className="block break-words text-[17px] font-bold leading-6">{title}</span>
          {children && <span className="block break-words leading-6 text-muted-foreground">{children}</span>}
        </span>
      </label>
    </li>
  );
}

/** What is chosen stands in the address, so that Back and a sent link open the same papers. */
export function keepInAddress(href: string): void {
  window.history.replaceState(null, "", `${window.location.pathname}${href.includes("?") ? href.slice(href.indexOf("?")) : ""}`);
}
