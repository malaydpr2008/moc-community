"use client";

/** Spec 081: the codes that visitors scan. Each says in words what it opens, large enough to read from some steps away. */
import * as React from "react";

import { QrCode } from "@/components/domain/control/match-code";
import { DocumentHeader, SheetHead } from "@/components/domain/events/document-header";
import { byParts, visitorPath, type GroupKind } from "@/lib/events/papers";
import { codeWords, linesOf, nameOf, paperDates, words, type Named } from "@/lib/events/paper-words";
import { cn } from "@/lib/utils";

import { PaperPage, type PaperCommon } from "./paper-frame";

const SMALL_ON_A_PAGE = 8;

export interface CodeOf {
  kind: GroupKind | "event";
  /** The slug of the game; without one the code opens the event. */
  slug?: string;
  name: Named;
  group?: Named & { id: string };
}

const SCAN = { en: "Scan with the camera of your phone", hi: "मोबाइल के कैमरे से स्कैन करें" } as const;
const LIVE = { en: "Scan for live scores and results", hi: "लाइव स्कोर और परिणाम के लिए स्कैन करें" } as const;
const STEPS = {
  en: ["Open the camera.", "Point it at the code.", "Tap the link."],
  hi: ["कैमरा खोलें।", "कोड की ओर करें।", "जो लिंक आए उसे दबाएँ।"],
} as const;

const pathOf = (c: PaperCommon, code: CodeOf) => visitorPath(c.lang, c.event.slug, code.slug, code.group?.id);

function useHost(): string {
  const [host, setHost] = React.useState("");
  React.useEffect(() => setHost(window.location.host), []);
  return host;
}

/** In the head of a paper that hangs on the wall: whoever stands before it sees the scores of this moment. */
export function HeadCode({ code, ...c }: PaperCommon & { code: CodeOf }) {
  const { lang } = c;
  return (
    <div className="flex shrink-0 items-center gap-1.5">
      <p className="w-[24mm] text-right text-[11px] font-bold leading-3.5">
        {linesOf(lang).map((locale) => (
          <span key={locale} className="block">
            {LIVE[locale]}
          </span>
        ))}
      </p>
      <QrCode path={pathOf(c, code)} label={codeWords(lang === "hi" ? "hi" : "en", code.kind, code.name, code.group).opens} className="w-[25mm]" />
    </div>
  );
}

/** One code on a page, to hang up where people wait. */
function Poster({ code, host, ...c }: PaperCommon & { code: CodeOf; host: string }) {
  const { lang, event } = c;
  const say = words(lang);
  const path = pathOf(c, code);
  const locales = linesOf(lang);
  const said = locales.map((locale) => ({ locale, ...codeWords(locale, code.kind, code.name, code.group) }));
  const names = [...new Set(said.map((s) => s.name))];
  // A long name still has to fit on the page.
  const long = Math.max(...names.map((n) => n.length)) > 18;
  return (
    <PaperPage lang={lang} className="flex h-[297mm] flex-col items-center justify-between space-y-0 text-center print:h-[276mm]">
      <DocumentHeader slug={event.slug} lang={lang} className="mb-0" />
      <div className="w-full space-y-[2mm]">
        {names.map((name) => (
          <p key={name} className={cn("break-words font-heading font-extrabold leading-tight", long ? "text-[28pt]" : names.length > 1 ? "text-[38pt]" : "text-[50pt]")}>
            {name}
          </p>
        ))}
        {code.group && <p className="break-words text-[22pt] font-bold leading-tight">{nameOf(lang, code.group)}</p>}
      </div>
      <QrCode path={path} label={said[0]!.opens} className={said.length > 1 ? "w-[118mm]" : "w-[135mm]"} />
      <div className="w-full space-y-[4mm]">
        {said.map(({ locale, opens }) => (
          <div key={locale} className="space-y-[1mm]">
            <p className="text-[21pt] font-extrabold leading-tight">{SCAN[locale]}</p>
            <p className="text-balance break-words text-[14pt] font-medium leading-snug">{opens}</p>
          </div>
        ))}
      </div>
      <div className="grid w-full grid-cols-3 gap-[4mm]">
        {STEPS.en.map((step, i) => (
          <div key={step} className="flex items-center gap-2 border-2 border-black px-2 py-1.5 text-left">
            <span className="text-[24pt] font-extrabold leading-none">{i + 1}</span>
            <span className="min-w-0 text-[11pt] font-semibold leading-tight">
              {locales.map((locale) => (
                <span key={locale} className="block">
                  {STEPS[locale][i]}
                </span>
              ))}
            </span>
          </div>
        ))}
      </div>
      <p className="break-all text-[11pt] font-semibold leading-snug">
        {host}
        {path}
        {code.kind !== "event" && (
          <span className="block break-words text-[10pt] font-normal">
            {[say(event.title, event.title_hi), paperDates(lang, event)].filter(Boolean).join(" · ")}
          </span>
        )}
      </p>
    </PaperPage>
  );
}

/**
 * Eight on a page, to cut apart: for tables, for the backs of chairs, to hand out. The line that says what the code is
 * for has to fit in both languages, so the head is only in one of them.
 */
function SmallCard({ code, ...c }: PaperCommon & { code: CodeOf }) {
  const { lang, event } = c;
  const once = lang === "both" ? "hi" : lang;
  const say = words(once);
  const said = linesOf(lang).map((locale) => ({ locale, ...codeWords(locale, code.kind, code.name, code.group) }));
  const name = [...new Set(said.map((s) => s.name))].join(" / ");
  return (
    <article className="flex h-[65mm] flex-col justify-between overflow-hidden border border-dashed border-stone-500 p-[2.5mm]">
      <SheetHead small slug={event.slug} lang={once} className="grow-0">
        <p className="line-clamp-1 text-[10px] leading-3.5 text-stone-700">
          {[say(event.title, event.title_hi), paperDates(once, event)].filter(Boolean).join(" · ")}
        </p>
      </SheetHead>
      <div className="flex items-center gap-[2.5mm]">
        <QrCode path={pathOf(c, code)} label={said[0]!.opens} className="w-[45mm] shrink-0" />
        <div className="min-w-0 space-y-1.5">
          {/* The name of an event is long in two languages, and has to be there to its end. */}
          <p className={cn("break-words font-extrabold", name.length > 30 ? "line-clamp-5 text-[14px] leading-[17px]" : "line-clamp-3 text-[17px] leading-5")}>
            {name}
          </p>
          {code.group && <p className="line-clamp-2 break-words text-xs font-bold leading-4">{nameOf(lang, code.group)}</p>}
          {said.map(({ locale, behind }) => (
            <p key={locale} className={cn("break-words", said.length > 1 ? "text-[10px] leading-[13px]" : "text-xs leading-4")}>
              <strong>{SCAN[locale]}:</strong> {behind}
            </p>
          ))}
        </div>
      </div>
    </article>
  );
}

export function CodeSheets({ codes, small = false, ...c }: PaperCommon & { codes: readonly CodeOf[]; small?: boolean }) {
  const host = useHost();
  if (!small) return codes.map((code) => <Poster key={`${code.slug}/${code.group?.id}`} {...c} code={code} host={host} />);
  return byParts(codes, SMALL_ON_A_PAGE).map((part, i) => (
    <PaperPage key={i} lang={c.lang}>
      <div className="grid grid-cols-2 gap-[2mm]">
        {part.map((code) => (
          <SmallCard key={`${code.slug}/${code.group?.id}`} {...c} code={code} />
        ))}
      </div>
    </PaperPage>
  ));
}
