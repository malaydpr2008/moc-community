"use client";

import type {
  CashSheet,
  FestivalDetail,
  PaperworkDocTypeEnum,
  PaperworkPackResponse,
} from "@moc-community/api-client";
import {
  AlertCircle,
  ArrowLeft,
  ExternalLink,
  Lock,
  Printer,
  RefreshCw,
  ShieldCheck,
  WifiOff,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BracketFixtureSheet } from "@/components/domain/events/paperwork/bracket-fixture-sheet";
import { JudgeRubricSheet } from "@/components/domain/events/paperwork/judge-rubric-sheet";
import { MassStartHeatSheet } from "@/components/domain/events/paperwork/mass-start-heat-sheet";
import { MatchScorecardSheet } from "@/components/domain/events/paperwork/match-scorecard-sheet";
import {
  InningsGameSheets,
  type InningsSheetPart,
} from "@/components/domain/events/paperwork/innings-game-sheets";
import { CashSheets, DayTotalSheet } from "@/components/domain/events/paperwork/cash-sheets";
import { ScheduleSheet } from "@/components/domain/events/paperwork/schedule-sheet";
import { SetPointsSheet } from "@/components/domain/events/paperwork/set-points-sheet";
import { SignupForm } from "@/components/domain/events/paperwork/signup-forms";
import { TeamSheet } from "@/components/domain/events/paperwork/team-sheet";
import { UncheckedPeopleNote } from "@/components/domain/events/paperwork/unchecked-people-note";
import { WinnersSheet } from "@/components/domain/events/paperwork/winners-sheet";
import { StageCallingSheet } from "@/components/domain/events/paperwork/stage-calling-sheet";
import type {
  PaperworkCategory,
  PaperworkLang,
  PaperworkModule,
} from "@/components/domain/events/paperwork/paperwork-types";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { useSync } from "@/components/domain/sync-provider";
import { Button } from "@/components/ui/button";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchFestivalDetail, fetchFestivalPaperworkPack } from "@/lib/events/api";
import { fetchCashSheet } from "@/lib/events/invoice-api";
import { printableMatches } from "@/lib/events/innings-sheet";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";

const MATCH_TEMPLATES = new Set([
  "SETS_POINTS",
  "WIN_DRAW_LOSS",
  "CRICKET_INNINGS",
  "GENERIC_SCORE",
]);

/** Papers made here from other data; the API's paper list never holds fees or private details. */
type OwnPaper = "signup_form" | "late_form" | "cash_sheet" | "day_total";
type Paper = PaperworkDocTypeEnum | OwnPaper;

const OWN_PAPERS: ReadonlySet<Paper> = new Set<OwnPaper>(["signup_form", "late_form", "cash_sheet", "day_total"]);
const MONEY_PAPERS: ReadonlySet<Paper> = new Set<OwnPaper>(["cash_sheet", "day_total"]);

/** FR-030: the papers in the order they are used. `links` print from their own page. */
const PAPER_GROUPS: Array<{
  key: "signup" | "money" | "teams" | "matches" | "scoring" | "cultural" | "results";
  papers: Paper[];
  links?: Array<"names" | "checkin" | "invoices" | "feeList" | "honors">;
}> = [
  { key: "signup", papers: ["signup_form", "late_form"], links: ["names", "checkin"] },
  { key: "money", papers: ["cash_sheet", "day_total"], links: ["invoices", "feeList"] },
  { key: "teams", papers: ["team_sheets"] },
  { key: "matches", papers: ["brackets", "schedule"] },
  { key: "scoring", papers: ["scorecards", "set_points", "innings", "heats"] },
  { key: "cultural", papers: ["rubrics", "stage_queue"] },
  { key: "results", papers: ["winners"], links: ["honors"] },
];

const LINK_PATHS = {
  names: (slug: string) => `/events/${slug}/participants/print`,
  checkin: (slug: string) => `/work/events/${slug}/print-checkin`,
  invoices: (slug: string) => `/work/events/${slug}/invoices`,
  feeList: (slug: string) => `/work/events/${slug}/print-fee-register`,
  honors: (slug: string) => `/work/events/${slug}/print-honors`,
};

interface ModuleOption {
  id: string;
  name: string;
  name_hi: string;
  categories: Array<{ id: string; name: string; name_hi: string }>;
}

function toPaperworkModule(raw: PaperworkPackResponse["modules"][number]): PaperworkModule {
  return {
    id: raw.id,
    slug: raw.slug,
    name: raw.name,
    name_hi: raw.name_hi,
    kind: raw.kind,
    template_type: raw.template_type,
    template_config:
      raw.template_config && typeof raw.template_config === "object"
        ? (raw.template_config as Record<string, unknown>)
        : {},
    categories: raw.categories.map((c) => toPaperworkCategory(c)),
  };
}

function toPaperworkCategory(
  raw: PaperworkPackResponse["modules"][number]["categories"][number],
): PaperworkCategory {
  return {
    id: raw.id,
    name: raw.name,
    name_hi: raw.name_hi,
    entry_type: raw.entry_type,
    format: raw.format,
    draw_state: raw.draw_state,
    calling_queue_locked: raw.calling_queue_locked,
    calling_session_starts_at: raw.calling_session_starts_at,
    calling_slot_duration_minutes: raw.calling_slot_duration_minutes,
    calling_stage_label: raw.calling_stage_label,
    calling_stage_label_hi: raw.calling_stage_label_hi,
    playing: raw.playing,
    squad_max: raw.squad_max,
    participants: raw.participants,
    matches: raw.matches,
    heats: raw.heats,
    podium: raw.podium,
    performances: raw.performances,
  };
}

function shouldRenderBracket(mod: PaperworkModule, cat: PaperworkCategory): boolean {
  if (mod.template_type === "JUDGE_RUBRIC" || mod.template_type === "PARTICIPATION") {
    return false;
  }
  if (cat.format === "DIRECT_PODIUM") {
    return false;
  }
  return true;
}

function shouldRenderRubric(mod: PaperworkModule): boolean {
  return mod.template_type === "JUDGE_RUBRIC";
}

function shouldRenderHeats(cat: PaperworkCategory): boolean {
  return (
    cat.format === "DIRECT_PODIUM" ||
    cat.heats.length > 0 ||
    cat.podium.length > 0
  );
}

function shouldRenderStageQueue(mod: PaperworkModule, cat: PaperworkCategory): boolean {
  return (
    mod.template_type === "JUDGE_RUBRIC" ||
    mod.template_type === "PARTICIPATION" ||
    cat.performances.length > 0 ||
    Boolean(cat.calling_queue_locked)
  );
}

function parseBoundedInt(raw: string, min: number, max: number): number | null {
  const trimmed = raw.trim();
  if (!/^\d+$/.test(trimmed)) return null;
  const num = Number(trimmed);
  if (!Number.isInteger(num) || num < min || num > max) return null;
  return num;
}

export function PaperworkPackHub({ slug }: { slug: string }) {
  const t = useTranslations("paperworkPack");
  const replyError = useReplyError();
  const locale = useLocale();
  const { isOnline } = useSync();

  const [docType, setDocType] = React.useState<Paper>("all");
  // Spec 031: which innings game sheets to print (the super over only when asked).
  const [inningsParts, setInningsParts] = React.useState<ReadonlySet<InningsSheetPart>>(
    () => new Set<InningsSheetPart>(["fixtures", "team_sheet", "innings", "squad_form"]),
  );
  // One match of an innings game to print; "" prints them all.
  const [chosenMatch, setChosenMatch] = React.useState("");
  const [langMode, setLangMode] = React.useState<PaperworkLang>(
    locale === "hi" ? "hi" : "both",
  );
  const [selectedModuleIds, setSelectedModuleIds] = React.useState<string[]>([]);
  const [selectedCategoryIds, setSelectedCategoryIds] = React.useState<string[]>([]);
  const [blankCountInput, setBlankCountInput] = React.useState("0");
  const [judgeCopiesInput, setJudgeCopiesInput] = React.useState("1");

  const [moduleOptions, setModuleOptions] = React.useState<ModuleOption[]>([]);
  const [data, setData] = React.useState<PaperworkPackResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [denied, setDenied] = React.useState(false);
  const [offlineEmpty, setOfflineEmpty] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const reqSeqRef = React.useRef(0);
  const [event, setEvent] = React.useState<FestivalDetail | null>(null);
  const [cash, setCash] = React.useState<CashSheet | null>(null);
  const [moneyDenied, setMoneyDenied] = React.useState(false);
  const [ownFailed, setOwnFailed] = React.useState(false);
  const ownSeqRef = React.useRef(0);
  const [ownReady, setOwnReady] = React.useState(false);
  const wholeEvent = data?.scope === "FULL_FESTIVAL";

  const parsedBlankCount = parseBoundedInt(blankCountInput, 0, 50);
  const parsedJudgeCopies = parseBoundedInt(judgeCopiesInput, 1, 10);
  const optionsValid = parsedBlankCount !== null && parsedJudgeCopies !== null;

  const effectiveBlankCount = parsedBlankCount ?? 0;
  const effectiveJudgeCopies = parsedJudgeCopies ?? 1;

  const loadPack = React.useCallback(async () => {
    if (!slug) return;
    if (!optionsValid) return;
    const apiPaper = OWN_PAPERS.has(docType) ? "all" : (docType as PaperworkDocTypeEnum);

    const seq = ++reqSeqRef.current;
    setLoading(true);
    setDenied(false);
    setOfflineEmpty(false);
    setError(null);

    const isBrowserOffline =
      !isOnline || (typeof navigator !== "undefined" && !navigator.onLine);
    if (isBrowserOffline) {
      if (!data) {
        setOfflineEmpty(true);
      }
      setLoading(false);
      return;
    }

    try {
      const res = await fetchFestivalPaperworkPack(slug, {
        doc_type: apiPaper,
        module_id: selectedModuleIds.length > 0 ? selectedModuleIds : undefined,
        category_id: selectedCategoryIds.length > 0 ? selectedCategoryIds : undefined,
        blank_count: effectiveBlankCount,
        judge_copies: effectiveJudgeCopies,
      });
      if (seq !== reqSeqRef.current) return;

      if (res.status === 401 || res.status === 403) {
        setData(null);
        setDenied(true);
        return;
      }
      if (!res.ok || !res.data) {
        setError(replyError(res, t("loadError")));
        return;
      }

      setData(res.data);
      if (selectedModuleIds.length === 0 && selectedCategoryIds.length === 0) {
        setModuleOptions(
          res.data.modules.map((m) => ({
            id: m.id,
            name: m.name,
            name_hi: m.name_hi,
            categories: m.categories.map((c) => ({
              id: c.id,
              name: c.name,
              name_hi: c.name_hi,
            })),
          })),
        );
      }
    } catch {
      if (seq !== reqSeqRef.current) return;
      if (!data) {
        setOfflineEmpty(!navigator.onLine);
      }
      if (navigator.onLine) {
        setError(t("loadError"));
      }
    } finally {
      if (seq === reqSeqRef.current) {
        setLoading(false);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    slug,
    docType,
    selectedModuleIds,
    selectedCategoryIds,
    effectiveBlankCount,
    effectiveJudgeCopies,
    optionsValid,
    isOnline,
    replyError,
    t,
  ]);

  React.useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadPack();
    }, 150);
    return () => window.clearTimeout(timer);
  }, [loadPack]);

  // The sign-up form needs the games and fees, the cash sheet needs who still owes.
  const loadOwn = React.useCallback(async () => {
    if (!wholeEvent || !isOnline) return;
    const seq = ++ownSeqRef.current;
    setOwnReady(false);
    const [detail, sheet] = await Promise.all([
      orOffline(fetchFestivalDetail(slug)),
      orOffline(fetchCashSheet(slug, selectedModuleIds)),
    ]);
    if (seq !== ownSeqRef.current) return;
    const denied = sheet.status === 401 || sheet.status === 403;
    if (detail.ok) setEvent(detail.data);
    setCash(sheet.ok ? sheet.data : null);
    setMoneyDenied(denied);
    setOwnFailed(!detail.ok || (!sheet.ok && !denied));
    setOwnReady(true);
  }, [slug, wholeEvent, isOnline, selectedModuleIds]);

  React.useEffect(() => {
    void loadOwn();
  }, [loadOwn]);

  const availableCategories = React.useMemo(() => {
    const activeMods =
      selectedModuleIds.length > 0
        ? moduleOptions.filter((m) => selectedModuleIds.includes(m.id))
        : moduleOptions;
    const out: Array<{ id: string; label: string }> = [];
    for (const mod of activeMods) {
      const modLabel = pick(locale, mod.name, mod.name_hi);
      for (const cat of mod.categories) {
        const catLabel = pick(locale, cat.name, cat.name_hi);
        out.push({
          id: cat.id,
          label: activeMods.length > 1 ? `${modLabel} · ${catLabel}` : catLabel,
        });
      }
    }
    return out;
  }, [moduleOptions, selectedModuleIds, locale]);

  const toggleModule = (modId: string) => {
    setSelectedModuleIds((prev) => {
      const next = prev.includes(modId)
        ? prev.filter((id) => id !== modId)
        : [...prev, modId];
      // Clear category selections that no longer belong to the selected modules.
      if (next.length > 0) {
        const validCatIds = new Set(
          moduleOptions
            .filter((m) => next.includes(m.id))
            .flatMap((m) => m.categories.map((c) => c.id)),
        );
        setSelectedCategoryIds((cats) => cats.filter((id) => validCatIds.has(id)));
      }
      return next;
    });
  };

  const toggleCategory = (catId: string) => {
    setSelectedCategoryIds((prev) =>
      prev.includes(catId) ? prev.filter((id) => id !== catId) : [...prev, catId],
    );
  };

  const matchOptions = React.useMemo(() => {
    const games = (data?.modules ?? []).filter((m) => m.template_type === "CRICKET_INNINGS").map(toPaperworkModule);
    return games.flatMap((mod) =>
      printableMatches(mod.categories).map(({ key, group, match }) => {
        const tbd = t("matchSideUnknown");
        const sides = `${pick(locale, match.side_a_name ?? "", match.side_a_name_hi ?? "") || tbd} vs ${pick(locale, match.side_b_name ?? "", match.side_b_name_hi ?? "") || tbd}`;
        const where = [
          games.length > 1 ? pick(locale, mod.name, mod.name_hi ?? "") : "",
          mod.categories.length > 1 ? pick(locale, group.name, group.name_hi ?? "") : "",
          pick(locale, match.round_label ?? "", match.round_label_hi ?? ""),
        ].filter(Boolean);
        return { key, label: [`${match.match_number}. ${sides}`, ...where].join(" · ") };
      }),
    );
  }, [data, locale, t]);
  // Only on the innings sheets, and back to all when the match is no longer in the list.
  const matchKey =
    docType === "innings" && matchOptions.some((m) => m.key === chosenMatch) ? chosenMatch : "";

  const renderedSheets = React.useMemo(() => {
    if (!data) return [];
    const nodes: React.ReactNode[] = [];
    const wantAll = docType === "all";
    const common = { festival: data.festival, lang: langMode, generatedAt: data.generated_at };
    const copies = Array.from({ length: Math.max(1, effectiveBlankCount) }, (_, i) => i);

    if (event && wholeEvent) {
      for (const [paper, late] of [["signup_form", false], ["late_form", true]] as const) {
        if (docType !== paper && !wantAll) continue;
        for (const i of copies) {
          nodes.push(<SignupForm key={`${paper}-${i}`} {...common} event={event} late={late} />);
        }
      }
    }
    const moneyPapers = () => {
      if (!wholeEvent || moneyDenied) return;
      if (cash && (wantAll || docType === "cash_sheet")) {
        nodes.push(<CashSheets key="cash" {...common} sheet={cash} blankCount={effectiveBlankCount} />);
      }
      if (wantAll || docType === "day_total") {
        for (const i of copies) nodes.push(<DayTotalSheet key={`day-${i}`} {...common} />);
      }
    };
    if (OWN_PAPERS.has(docType)) {
      moneyPapers();
      return nodes;
    }
    if (docType === "schedule" || (wantAll && data.schedule.length > 0)) {
      nodes.push(<ScheduleSheet key="schedule" {...common} rows={data.schedule} blankCount={effectiveBlankCount} />);
    }

    for (const rawMod of data.modules) {
      const mod = toPaperworkModule(rawMod);
      const isInningsGame = mod.template_type === "CRICKET_INNINGS";
      // Spec 031: innings games print their own sheets in place of the summary scorecard.
      if (isInningsGame && (wantAll || docType === "innings" || docType === "scorecards")) {
        nodes.push(
          <InningsGameSheets
            key={`innings-${mod.id}`}
            festival={data.festival}
            module={mod}
            lang={langMode}
            generatedAt={data.generated_at}
            parts={docType === "scorecards" ? new Set<InningsSheetPart>(["innings"]) : inningsParts}
            blankCount={effectiveBlankCount}
            matchKey={matchKey}
          />,
        );
      }
      const isMatchTemplate = MATCH_TEMPLATES.has(mod.template_type) && !isInningsGame;

      // Module-level blank scorecard pack (per selected game module).
      const isSetGame = mod.template_type === "SETS_POINTS";
      // Team games in sets get the big point-by-point sheet instead of the small card.
      const bigSetSheet = (cat: PaperworkCategory) =>
        isSetGame && (docType === "set_points" || (wantAll && cat.entry_type === "TEAM"));
      const teamGroups = mod.categories.filter((cat) => cat.entry_type === "TEAM");
      const hasBlankSetSheets =
        isSetGame &&
        (docType === "set_points" || (wantAll && teamGroups.length > 0 && effectiveBlankCount > 0));

      if (!isInningsGame && teamGroups.length > 0 && (wantAll || docType === "team_sheets")) {
        for (const cat of teamGroups) {
          for (const team of cat.participants) {
            nodes.push(<TeamSheet key={`team-${team.registration_id}`} {...common} module={mod} category={cat} team={team} />);
          }
        }
        for (const i of copies) {
          nodes.push(
            <TeamSheet key={`team-blank-${mod.id}-${i}`} {...common} module={mod} category={teamGroups.length === 1 ? teamGroups[0] : undefined} />,
          );
        }
      }

      const hasBlankScorecards =
        isMatchTemplate &&
        !(wantAll && isSetGame && teamGroups.length === mod.categories.length) &&
        (wantAll || docType === "scorecards") &&
        effectiveBlankCount > 0;

      for (const cat of mod.categories) {
        if ((wantAll || docType === "brackets") && shouldRenderBracket(mod, cat)) {
          const hasBracketContent =
            cat.matches.length > 0 ||
            cat.participants.length > 0 ||
            effectiveBlankCount > 0;
          if (hasBracketContent || docType === "brackets") {
            nodes.push(
              <BracketFixtureSheet
                key={`bracket-${cat.id}`}
                festival={data.festival}
                module={mod}
                category={cat}
                lang={langMode}
                generatedAt={data.generated_at}
                blankCount={effectiveBlankCount}
              />,
            );
          }
        }

        if (bigSetSheet(cat)) {
          for (const m of cat.matches.filter((x) => !x.is_bye)) {
            nodes.push(<SetPointsSheet key={`sets-${cat.id}-${m.match_number}`} {...common} module={mod} category={cat} match={m} />);
          }
        } else if ((wantAll || docType === "scorecards") && isMatchTemplate) {
          const nonByeMatches = cat.matches.filter((m) => !m.is_bye);
          if (nonByeMatches.length > 0) {
            nodes.push(
              <MatchScorecardSheet
                key={`scorecard-${cat.id}`}
                festival={data.festival}
                module={mod}
                category={cat}
                matches={nonByeMatches}
                lang={langMode}
                generatedAt={data.generated_at}
                blankCount={0}
              />,
            );
          }
        }

        if ((wantAll || docType === "rubrics") && shouldRenderRubric(mod)) {
          if (cat.performances.length > 0 || cat.participants.length > 0 || effectiveBlankCount > 0 || docType === "rubrics") {
            nodes.push(
              <JudgeRubricSheet
                key={`rubric-${cat.id}`}
                festival={data.festival}
                module={mod}
                category={cat}
                lang={langMode}
                generatedAt={data.generated_at}
                judgeCopies={effectiveJudgeCopies}
                blankRows={effectiveBlankCount}
              />,
            );
          }
        }

        if ((wantAll || docType === "heats") && shouldRenderHeats(cat)) {
          nodes.push(
            <MassStartHeatSheet
              key={`heats-${cat.id}`}
              festival={data.festival}
              module={mod}
              category={cat}
              lang={langMode}
              generatedAt={data.generated_at}
              blankCount={effectiveBlankCount}
            />,
          );
        }

        if ((wantAll || docType === "stage_queue") && shouldRenderStageQueue(mod, cat)) {
          if (
            cat.performances.length > 0 ||
            cat.participants.length > 0 ||
            effectiveBlankCount > 0 ||
            docType === "stage_queue"
          ) {
            nodes.push(
              <StageCallingSheet
                key={`stage-${cat.id}`}
                festival={data.festival}
                module={mod}
                category={cat}
                lang={langMode}
                generatedAt={data.generated_at}
                blankCount={effectiveBlankCount}
              />,
            );
          }
        }
      }

      // Render blank scorecards once per selected game module (never multiplied per group).
      if (hasBlankScorecards) {
        nodes.push(
          <MatchScorecardSheet
            key={`scorecard-blank-${mod.id}`}
            festival={data.festival}
            module={mod}
            matches={[]}
            lang={langMode}
            generatedAt={data.generated_at}
            blankCount={effectiveBlankCount}
          />,
        );
      }
      if (hasBlankSetSheets) {
        for (const i of copies) {
          nodes.push(<SetPointsSheet key={`sets-blank-${mod.id}-${i}`} {...common} module={mod} category={teamGroups[0]} />);
        }
      }
    }
    if (data.modules.length > 0 && (wantAll || docType === "winners")) {
      const winners = new Map(data.modules.flatMap((m) => m.categories.map((cat) => [cat.id, cat.winners])));
      nodes.push(<WinnersSheet key="winners" {...common} modules={data.modules.map(toPaperworkModule)} winners={winners} />);
    }
    if (wantAll) moneyPapers();

    return nodes;
  }, [data, docType, langMode, effectiveBlankCount, effectiveJudgeCopies, inningsParts, matchKey, event, wholeEvent, cash, moneyDenied]);

  const paperGroups = PAPER_GROUPS.filter(
    (g) => wholeEvent || (g.key !== "signup" && g.key !== "money"),
  ).filter((g) => g.key !== "money" || !moneyDenied);
  // Printing before these arrive would leave out the forms and the cash sheet without a word.
  const ownPending =
    wholeEvent && isOnline && !ownReady && (docType === "all" || OWN_PAPERS.has(docType));
  const showsMoney = wholeEvent && !moneyDenied && (docType === "all" || MONEY_PAPERS.has(docType));
  const paperButton = (paper: Paper) => (
    <button
      key={paper}
      type="button"
      aria-pressed={docType === paper}
      onClick={() => setDocType(paper)}
      className={cn(
        "min-h-12 rounded-xl border px-4 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        docType === paper
          ? "border-primary bg-primary text-primary-foreground"
          : "border-border bg-background text-foreground hover:bg-secondary",
      )}
    >
      {t(`paper.${paper}`)}
    </button>
  );

  const langOptions: Array<{ key: PaperworkLang; label: string }> = [
    { key: "en", label: t("langEn") },
    { key: "hi", label: t("langHi") },
    { key: "both", label: t("langBoth") },
  ];

  const totalGroups = React.useMemo(
    () => (data ? data.modules.reduce((acc, m) => acc + m.categories.length, 0) : 0),
    [data],
  );

  const isAssignedOnly = data?.scope === "ASSIGNED_ACTIVITIES";
  const backHref = isAssignedOnly ? "/work" : `/work/events/${slug}`;
  const backLabel = isAssignedOnly ? t("backToWorkspace") : t("backToEventManager");

  if (denied) {
    return (
      <div className="mx-auto max-w-xl px-4 py-10">
        <section
          role="alert"
          className="space-y-4 rounded-2xl border border-destructive/40 bg-card p-6 text-center"
        >
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-destructive/10 text-destructive">
            <Lock className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="font-heading text-xl font-bold text-foreground">
            {t("accessDeniedTitle")}
          </h1>
          <p className="text-base leading-relaxed text-muted-foreground">
            {t("accessDeniedBody")}
          </p>
          <Link
            href={slug ? `/events/${slug}` : "/"}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border px-5 text-base font-semibold text-foreground hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <ArrowLeft className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t("backToEvent")}</span>
          </Link>
        </section>
      </div>
    );
  }

  return (
    <div className="mx-auto w-full max-w-6xl min-w-0 space-y-6 px-3 py-5 sm:px-4 print:max-w-none print:space-y-0 print:px-0 print:py-0">
      {/* Screen-only controls */}
      <div className="space-y-4 print:hidden">
        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
          <Link
            href={backHref}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl px-2 text-base font-semibold text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <ArrowLeft className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{backLabel}</span>
          </Link>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={loading || !optionsValid}
              onClick={() => {
                void loadPack();
                void loadOwn();
              }}
              className="min-h-12 text-base"
            >
              <RefreshCw
                className={cn("h-5 w-5 shrink-0", loading && "animate-spin")}
                aria-hidden="true"
              />
              <span>{t("refreshButton")}</span>
            </Button>

            <Button
              type="button"
              disabled={loading || ownPending || renderedSheets.length === 0}
              onClick={() => window.print()}
              className="min-h-12 px-5 text-base font-bold"
            >
              <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
              <span>{t(docType === "all" ? "printEverything" : "printButton")}</span>
            </Button>
          </div>
        </div>

        {slug && <UncheckedPeopleNote slug={slug} />}

        <header className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="font-heading text-2xl font-extrabold text-foreground">
              {t("title")}
            </h1>
            {data && (
              <span
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-base font-semibold",
                  isAssignedOnly
                    ? "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200"
                    : "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200",
                )}
              >
                {isAssignedOnly ? (
                  <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
                ) : (
                  <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
                )}
                {isAssignedOnly ? t("scopeAssignedActivities") : t("scopeFullFestival")}
              </span>
            )}
          </div>
          <p className="text-base text-muted-foreground">{t("subtitle")}</p>
          {isAssignedOnly && (
            <p className="text-base font-medium text-amber-900 dark:text-amber-200">
              {t("scopeAssignedHint")}
            </p>
          )}
        </header>

        {/* Controls card */}
        <section className="space-y-5 rounded-2xl border border-border bg-card p-4 sm:p-5">
          {/* The papers, grouped by when they are used */}
          <div role="group" aria-label={t("docTypeLabel")} className="space-y-4">
            <p className="text-base font-semibold text-foreground">{t("docTypeLabel")}</p>
            <div className="space-y-1">
              {paperButton("all")}
              <p className="text-base text-muted-foreground">{t("everythingHint")}</p>
            </div>
            {paperGroups.map((group) => (
              <div key={group.key} className="space-y-2">
                <h2 className="text-base font-bold text-foreground">{t(`group.${group.key}`)}</h2>
                <div className="flex flex-wrap gap-2">
                  {group.papers.map(paperButton)}
                  {wholeEvent &&
                    group.links?.map((link) => (
                      <Link
                        key={link}
                        href={LINK_PATHS[link](slug)}
                        className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-dashed border-border px-4 text-base font-semibold text-foreground hover:bg-secondary"
                      >
                        {t(`link.${link}`)}
                        <ExternalLink className="h-4 w-4 shrink-0" aria-hidden="true" />
                      </Link>
                    ))}
                </div>
              </div>
            ))}
          </div>

          {docType === "innings" && matchOptions.length > 0 && (
            <div className="space-y-2">
              <label htmlFor="innings-match" className="block text-base font-semibold text-foreground">
                {t("matchLabel")}
              </label>
              <select
                id="innings-match"
                value={matchKey}
                onChange={(e) => setChosenMatch(e.target.value)}
                className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base"
              >
                <option value="">{t("matchAll")}</option>
                {matchOptions.map((m) => (
                  <option key={m.key} value={m.key}>
                    {m.label}
                  </option>
                ))}
              </select>
              {matchKey && <p className="text-base text-muted-foreground">{t("matchHint")}</p>}
            </div>
          )}

          {(docType === "innings" || docType === "all") && (
            <fieldset className="space-y-2">
              <legend className="text-base font-semibold text-foreground">{t("inningsPartsLabel")}</legend>
              <div className="flex flex-wrap gap-2">
                {(["fixtures", "team_sheet", "innings", "super_over", "squad_form"] as InningsSheetPart[]).map((part) => {
                  const on = inningsParts.has(part);
                  return (
                    <button
                      key={part}
                      type="button"
                      aria-pressed={on}
                      onClick={() =>
                        setInningsParts((prev) => {
                          const next = new Set(prev);
                          if (next.has(part)) next.delete(part);
                          else next.add(part);
                          return next;
                        })
                      }
                      className={cn(
                        "min-h-12 rounded-xl border px-4 text-base font-semibold",
                        on ? "border-primary bg-primary/10 text-primary" : "border-border bg-background text-foreground",
                      )}
                    >
                      {t(`inningsPart.${part}`)}
                    </button>
                  );
                })}
              </div>
              <p className="text-sm text-muted-foreground">{t("inningsPartsHint")}</p>
            </fieldset>
          )}

          {/* Language + numeric controls */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3 md:items-start">
            <div className="space-y-2">
              <p className="text-base font-semibold text-foreground">
                {t("languageLabel")}
              </p>
              <div
                role="group"
                aria-label={t("languageLabel")}
                className="inline-flex w-full rounded-xl border border-border bg-background p-1 sm:w-auto"
              >
                {langOptions.map((opt) => (
                  <button
                    key={opt.key}
                    type="button"
                    aria-pressed={langMode === opt.key}
                    onClick={() => setLangMode(opt.key)}
                    className={cn(
                      "min-h-12 flex-1 rounded-lg px-3 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:flex-none",
                      langMode === opt.key
                        ? "bg-primary text-primary-foreground"
                        : "text-foreground hover:bg-secondary",
                    )}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            <label className="block min-w-0 space-y-1.5">
              <span className="text-base font-semibold text-foreground">
                {t("blankCountLabel")}
              </span>
              <input
                type="number"
                inputMode="numeric"
                min={0}
                max={50}
                step={1}
                value={blankCountInput}
                onChange={(e) => setBlankCountInput(e.target.value)}
                className="flex min-h-12 w-full rounded-xl border border-input bg-background px-3 text-base text-foreground tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
              <span className="block text-base text-muted-foreground">
                {t("blankCountHint")}
              </span>
            </label>

            <label className="block min-w-0 space-y-1.5">
              <span className="text-base font-semibold text-foreground">
                {t("judgeCopiesLabel")}
              </span>
              <input
                type="number"
                inputMode="numeric"
                min={1}
                max={10}
                step={1}
                value={judgeCopiesInput}
                onChange={(e) => setJudgeCopiesInput(e.target.value)}
                className="flex min-h-12 w-full rounded-xl border border-input bg-background px-3 text-base text-foreground tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
              <span className="block text-base text-muted-foreground">
                {t("judgeCopiesHint")}
              </span>
            </label>
          </div>

          {!optionsValid && (
            <p
              role="alert"
              className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-base font-medium text-destructive"
            >
              {t("invalidOptionsHint")}
            </p>
          )}

          {/* Activities multi-select filter */}
          {moduleOptions.length > 0 && (
            <div className="space-y-2 border-t border-border pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-base font-semibold text-foreground">
                  {t("activitiesLabel")}
                </p>
                <div className="flex flex-wrap gap-2">
                  {selectedModuleIds.length > 0 && (
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedModuleIds([]);
                        setSelectedCategoryIds([]);
                      }}
                      className="min-h-12 rounded-xl border border-border px-3 text-base font-semibold text-foreground hover:bg-secondary"
                    >
                      {t("clearSelection")}
                    </button>
                  )}
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  aria-pressed={selectedModuleIds.length === 0}
                  onClick={() => {
                    setSelectedModuleIds([]);
                    setSelectedCategoryIds([]);
                  }}
                  className={cn(
                    "min-h-12 rounded-full border px-4 text-base font-semibold transition-colors",
                    selectedModuleIds.length === 0
                      ? "border-foreground bg-foreground text-background"
                      : "border-border bg-background text-foreground hover:bg-secondary",
                  )}
                >
                  {t("allActivities")}
                </button>
                {moduleOptions.map((mod) => {
                  const active = selectedModuleIds.includes(mod.id);
                  return (
                    <button
                      key={mod.id}
                      type="button"
                      aria-pressed={active}
                      onClick={() => toggleModule(mod.id)}
                      className={cn(
                        "min-h-12 max-w-full rounded-full border px-4 text-base font-semibold transition-colors",
                        active
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-border bg-background text-foreground hover:bg-secondary",
                      )}
                    >
                      <span className="truncate">{pick(locale, mod.name, mod.name_hi)}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Optional category multi-select filter */}
          {availableCategories.length > 1 && (
            <div className="space-y-2 border-t border-border pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-base font-semibold text-foreground">
                  {t("categoriesLabel")}
                </p>
                {selectedCategoryIds.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setSelectedCategoryIds([])}
                    className="min-h-12 rounded-xl border border-border px-3 text-base font-semibold text-foreground hover:bg-secondary"
                  >
                    {t("clearSelection")}
                  </button>
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  aria-pressed={selectedCategoryIds.length === 0}
                  onClick={() => setSelectedCategoryIds([])}
                  className={cn(
                    "min-h-12 rounded-full border px-4 text-base font-semibold transition-colors",
                    selectedCategoryIds.length === 0
                      ? "border-foreground bg-foreground text-background"
                      : "border-border bg-background text-foreground hover:bg-secondary",
                  )}
                >
                  {t("allCategories")}
                </button>
                {availableCategories.map((cat) => {
                  const active = selectedCategoryIds.includes(cat.id);
                  return (
                    <button
                      key={cat.id}
                      type="button"
                      aria-pressed={active}
                      onClick={() => toggleCategory(cat.id)}
                      className={cn(
                        "min-h-12 max-w-full rounded-full border px-4 text-base font-semibold transition-colors",
                        active
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-border bg-background text-foreground hover:bg-secondary",
                      )}
                    >
                      <span className="truncate">{cat.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </section>

        {/* Privacy notice + summary */}
        <div className="flex flex-col gap-2 rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-3 text-base text-emerald-950 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-100 sm:flex-row sm:items-center sm:justify-between">
          <p className="flex items-start gap-2 font-medium">
            <ShieldCheck className="mt-1 h-5 w-5 shrink-0 text-emerald-700 dark:text-emerald-300" aria-hidden="true" />
            <span>{t("privacyNotice")}</span>
          </p>
          {data && (
            <p className="shrink-0 font-semibold tabular-nums">
              {t("summaryActivities", { count: data.modules.length })} ·{" "}
              {t("summaryGroups", { count: totalGroups })}
            </p>
          )}
        </div>

        {showsMoney && (
          <p className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-base font-medium text-amber-950 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-100">
            <Lock className="mt-1 h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t(docType === "all" ? "moneyInAll" : "moneyOnly")}</span>
          </p>
        )}

        {ownFailed && (docType === "all" || OWN_PAPERS.has(docType)) && (
          <p role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-base text-destructive">
            {t("someMissing")}
          </p>
        )}

        {!isOnline && data && (
          <div
            role="status"
            className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-base font-medium text-amber-950 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-100"
          >
            <WifiOff className="mt-1 h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t("offlineBody")}</span>
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-base text-destructive"
          >
            <AlertCircle className="mt-1 h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}
      </div>

      {/* Main Preview / State Area */}
      {offlineEmpty && !data ? (
        <section
          role="status"
          className="space-y-3 rounded-2xl border border-amber-300 bg-amber-50 p-6 text-center text-amber-950 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-100 print:hidden"
        >
          <WifiOff className="mx-auto h-10 w-10" aria-hidden="true" />
          <h2 className="font-heading text-xl font-bold">{t("offlineTitle")}</h2>
          <p className="mx-auto max-w-lg text-base leading-relaxed">{t("offlineBody")}</p>
        </section>
      ) : (loading && !data) || (ownPending && renderedSheets.length === 0) ? (
        <div
          role="status"
          aria-live="polite"
          className="space-y-3 rounded-2xl border border-border bg-card p-8 text-center text-base text-muted-foreground print:hidden"
        >
          <div className="mx-auto h-8 w-8 animate-spin rounded-full border-4 border-primary/30 border-t-primary" />
          <p>{t("loading")}</p>
        </div>
      ) : data && renderedSheets.length === 0 ? (
        <section className="space-y-2 rounded-2xl border border-dashed border-border bg-card p-8 text-center print:hidden">
          <h2 className="font-heading text-xl font-bold text-foreground">
            {t("emptyTitle")}
          </h2>
          <p className="mx-auto max-w-lg text-base text-muted-foreground">
            {t("emptyBody")}
          </p>
          <p className="mx-auto max-w-lg text-base text-muted-foreground">
            {t("emptyGroupHint")}
          </p>
        </section>
      ) : data ? (
        <div className="w-full min-w-0 space-y-6 overflow-x-auto pb-4 print:space-y-0 print:overflow-visible print:pb-0 print:[&>*:not(:last-child)]:break-after-page print:[&>*:last-child]:break-after-auto">
          {renderedSheets}
        </div>
      ) : null}
    </div>
  );
}
