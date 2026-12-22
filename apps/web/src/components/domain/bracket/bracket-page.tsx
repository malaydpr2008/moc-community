"use client";

import { DocumentFooter } from "@/components/domain/events/document-footer";
import { DocumentHeader } from "@/components/domain/events/document-header";
import { ArrowLeft, Printer } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { BracketTabsMobile } from "@/components/domain/BracketTabsMobile";
import { BracketTreeDesktop } from "@/components/domain/BracketTreeDesktop";
import { ShareButton } from "@/components/domain/ShareButton";
import { Link } from "@/i18n/routing";
import { bracketRounds, printSize } from "@/lib/bracket";
import type { LocalMatchRecord } from "@/lib/offline/db";
import { sideName } from "@/lib/draw";
import type { GroupStandings } from "@moc-community/api-client";

import { GroupTables, goingThrough } from "./group-tables";

const DONE = new Set(["COMPLETED", "WALKOVER"]);

/** Spec 012 US5: one group's bracket: tree on a computer, round cards on a phone, share, print. */
export function BracketPage({
  slug,
  moduleSlug,
  categoryId,
  eventTitle,
  gameName,
  groupName,
  format,
  matches,
  groups = [],
  print,
}: {
  slug: string;
  moduleSlug?: string;
  categoryId: string;
  eventTitle: string;
  gameName: string;
  groupName: string;
  format: string;
  matches: LocalMatchRecord[];
  groups?: GroupStandings[];
  print: boolean;
}) {
  const t = useTranslations("bracketPage");
  const tEvents = useTranslations("events");
  const locale = useLocale();
  const real = matches.filter((m) => !m.score_payload?.bye);
  const played = real.filter((m) => DONE.has(m.status)).length;
  const path = `/events/${slug}/bracket/${categoryId}`;
  const title = `${gameName} — ${groupName}`;
  // Groups then knockout: the group matches show as tables, the tree shows the knockout.
  const tree = matches.filter((m) => m.stage !== "GROUP");

  if (print) {
    return (
      <PrintBracket
        slug={slug}
        title={title}
        eventTitle={eventTitle}
        matches={tree}
        backHref={path}
      />
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <Link
        href={moduleSlug ? `/events/${slug}/activities/${moduleSlug}` : `/events/${slug}`}
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {moduleSlug ? gameName : t("allDraws")}
      </Link>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
            {gameName}
          </p>
          <h1 className="font-heading text-2xl font-bold">{groupName}</h1>
          <p className="text-sm text-muted-foreground">
            {t("played", { done: played, total: real.length })}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ShareButton
            title={`${title} · ${eventTitle}`}
            text={t("shareText", { title })}
            path={path}
          />
          <Link
            href={`${path}?print=1`}
            className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-border px-4 text-sm font-semibold hover:border-primary"
          >
            <Printer className="h-4 w-4" />
            {t("print")}
          </Link>
        </div>
      </div>

      {matches.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-base text-muted-foreground">
          {t("notYet")}
        </p>
      ) : format === "ROUND_ROBIN" ? (
        <LeagueRounds
          matches={matches}
          locale={locale}
          roundWord={(n) => tEvents("roundN", { n })}
        />
      ) : (
        <>
          <GroupTables
            groups={groups}
            advance={goingThrough(matches, groups.length)}
            innings={matches[0]?.module_template_type === "CRICKET_INNINGS"}
          />
          {groups.length > 0 && (
            <h2 className="pt-2 text-lg font-bold">{t("knockoutTitle")}</h2>
          )}
          <BracketTreeDesktop matches={tree} />
          <BracketTabsMobile matches={tree} />
        </>
      )}
    </div>
  );
}

function LeagueRounds({
  matches,
  locale,
  roundWord,
}: {
  matches: LocalMatchRecord[];
  locale: string;
  roundWord: (n: number) => string;
}) {
  const rounds = bracketRounds(matches, locale, roundWord);
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {rounds.map((round) => (
        <section
          key={round.key}
          className="space-y-2 rounded-xl border border-border bg-card p-3"
        >
          <h2 className="text-sm font-bold uppercase text-muted-foreground">
            {round.label}
          </h2>
          {round.matches.map((m) => (
            <div
              key={m.id}
              className="rounded-lg bg-muted/40 px-3 py-2 text-sm"
            >
              <span className={m.winner_side === "A" ? "font-bold" : ""}>
                {sideName(m.side_a_name, locale)}
              </span>
              {" v "}
              <span className={m.winner_side === "B" ? "font-bold" : ""}>
                {sideName(m.side_b_name, locale)}
              </span>
              {m.score_payload?.summary ? (
                <span className="ml-2 text-muted-foreground tabular-nums">
                  {String(m.score_payload.summary)}
                </span>
              ) : null}
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}

/** Black on white, one page: 16 places on A4 landscape, more on A3 (SC-003). */
function PrintBracket({
  slug,
  title,
  eventTitle,
  matches,
  backHref,
}: {
  slug: string;
  title: string;
  eventTitle: string;
  matches: LocalMatchRecord[];
  backHref: string;
}) {
  const t = useTranslations("bracketPage");
  const tEvents = useTranslations("events");
  const locale = useLocale();
  const rounds = bracketRounds(matches, locale, (n) =>
    tEvents("roundN", { n }),
  );
  const firstRound = rounds.find((r) => !r.third)?.matches.length ?? 1;
  const size = printSize(firstRound);
  const small = firstRound > 8;
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  return (
    <div>
      <style>{`
        @page { size: ${size} landscape; margin: 8mm; }
        @media print {
          html, body { background: #fff !important; }
          body > *:not(#print-root) { display: none !important; }
          #print-root { display: block !important; }
        }
        @media screen { #print-root { display: none; } }
      `}</style>
      <div className="no-print mx-auto mb-4 flex max-w-6xl flex-wrap items-center gap-2">
        <Link
          href={backHref}
          className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-border px-4 text-sm font-semibold"
        >
          <ArrowLeft className="h-4 w-4" />
          {t("backToBracket")}
        </Link>
        <button
          type="button"
          onClick={() => window.print()}
          className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-bold text-primary-foreground"
        >
          <Printer className="h-4 w-4" />
          {t("printNow", { size })}
        </button>
      </div>
      <Sheet />
      {mounted &&
        createPortal(
          <div id="print-root">
            <Sheet />
          </div>,
          document.body,
        )}
    </div>
  );

  function Sheet() {
    return (
      <div className="mx-auto max-w-6xl overflow-x-auto bg-white p-4 text-black">
        <DocumentHeader slug={slug} lang={locale === "hi" ? "hi" : "en"} variant="line" />
        <h1 className="text-lg font-bold">{title}</h1>
        <p className="mb-3 text-sm">{eventTitle}</p>
        <div className="flex items-stretch gap-3">
          {rounds.map((round) => (
            <div key={round.key} className="flex min-w-0 flex-1 flex-col">
              <p className="mb-1 border-b border-black pb-0.5 text-center text-[10px] font-bold uppercase">
                {round.label}
              </p>
              <div className="flex flex-1 flex-col justify-around gap-1">
                {round.matches.map((m) => (
                  <div
                    key={m.id}
                    className={`border border-black ${small ? "text-[8px]" : "text-[10px]"}`}
                  >
                    <PrintSide
                      name={sideName(m.side_a_name, locale)}
                      won={m.winner_side === "A"}
                    />
                    <div className="border-t border-black" />
                    <PrintSide
                      name={m.score_payload?.bye ? t("bye") : sideName(m.side_b_name, locale)}
                      won={m.winner_side === "B"}
                    />
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
        <DocumentFooter lang={locale === "hi" ? "hi" : "en"} className="mt-2 text-black" />
      </div>
    );
  }
}

function PrintSide({ name, won }: { name: string; won: boolean }) {
  return (
    <div
      className={`truncate px-1 py-0.5 leading-tight ${won ? "font-bold" : ""}`}
    >
      {name || "\u00a0"}
      {won ? " ✓" : ""}
    </div>
  );
}
