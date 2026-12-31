"use client";

import { ChevronRight, ListChecks, Pencil, SlidersHorizontal, Trophy } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { Link } from "@/i18n/routing";
import { gameHref } from "@/lib/event-desk";
import { askHref, manageHref, scorerHref } from "@/lib/events/desk-links";
import { stageHref } from "@/lib/events/stage";
import { leadsEvent } from "@/lib/leads";
import { matchButton, scoresThis, worksInControl } from "@/lib/roles";
import { cn } from "@/lib/utils";

/** Black always means: only staff sees this. */
export const STAFF_BAR =
  "flex min-h-13 items-center gap-2.5 rounded-xl bg-stone-900 px-4 font-bold text-white hover:bg-stone-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring dark:bg-stone-800";

/** Whether to show the way to Control on a public page. */
export function useWorksHere(festivalId?: string | null): boolean {
  const { session, isLoading } = useAuth();
  return (
    !isLoading &&
    session.authenticated &&
    session.has_workspace_access &&
    worksInControl(session.profile?.roles, Boolean(session.is_global_admin), festivalId)
  );
}

export function StaffBar({ slug, festivalId, className }: { slug: string; festivalId?: string | null; className?: string }) {
  const t = useTranslations("control");
  if (!useWorksHere(festivalId)) return null;
  return (
    <Link href={`/work/events/${slug}/control`} className={cn(STAFF_BAR, className)}>
      <SlidersHorizontal className="h-5 w-5 shrink-0" aria-hidden="true" />
      <span className="flex-1">{t("openControl")}</span>
      <ChevronRight className="h-5 w-5 shrink-0" aria-hidden="true" />
    </Link>
  );
}

/** "Start" or "Result" of one match, on the public pages, for people who may. */
export function StaffMatchButton({
  slug,
  matchId,
  status,
  festivalId,
  className,
}: {
  slug: string;
  matchId: string;
  status: string;
  festivalId?: string | null;
  className?: string;
}) {
  const t = useTranslations("control");
  const { session } = useAuth();
  const works = useWorksHere(festivalId);
  const words = matchButton(session.profile?.roles, leadsEvent(session, festivalId), matchId, status);
  if (!works || !words) return null;
  const look = cn(STAFF_BAR, "justify-center", className);
  // An admin stays on this page; the scorer of the match has it on their own.
  return leadsEvent(session, festivalId) ? (
    <a href={manageHref(matchId)} className={look}>
      {t(words)}
    </a>
  ) : (
    <Link href={`/work/events/${slug}/control#match/${matchId}`} className={look}>
      {t(words)}
    </Link>
  );
}

/** On the public page of a stage programme: who is on stage, for its scorer and the admins; its places, for the admins. */
export function StaffStageButtons({
  slug,
  moduleSlug,
  programmeId,
  festivalId,
}: {
  slug: string;
  moduleSlug: string;
  programmeId: string;
  festivalId?: string | null;
}) {
  const t = useTranslations("stagePage");
  const { session } = useAuth();
  const works = useWorksHere(festivalId);
  const leads = leadsEvent(session, festivalId);
  if (!works || (!leads && !scoresThis(session.profile?.roles, programmeId))) return null;
  return (
    <div className="space-y-2.5 print:hidden">
      <Link href={stageHref(slug, programmeId)} className={STAFF_BAR}>
        <ListChecks className="h-5 w-5 shrink-0" aria-hidden="true" />
        <span className="flex-1">{t("openStage")}</span>
        <ChevronRight className="h-5 w-5 shrink-0" aria-hidden="true" />
      </Link>
      {leads && (
        <Link href={gameHref(slug, moduleSlug, "winners", programmeId)} className={STAFF_BAR}>
          <Trophy className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span className="flex-1">{t("places")}</span>
          <ChevronRight className="h-5 w-5 shrink-0" aria-hidden="true" />
        </Link>
      )}
    </div>
  );
}

/** On the page of a match: an admin chooses who scores it, and with `offers` everybody else can offer to (spec 058). */
export function MatchScorerButton({
  matchId,
  status,
  festivalId,
  offers,
}: {
  matchId: string;
  status: string;
  festivalId?: string | null;
  offers: boolean;
}) {
  const t = useTranslations("findMatch");
  const { session, isLoading } = useAuth();
  if (isLoading || (status !== "SCHEDULED" && status !== "IN_PROGRESS")) return null;
  if (session.authenticated && scoresThis(session.profile?.roles, matchId)) return null;
  const admin = session.authenticated && leadsEvent(session, festivalId);
  if (!admin && !offers) return null;
  return (
    <a
      href={admin ? scorerHref(matchId) : askHref(matchId)}
      className={
        admin
          ? cn(STAFF_BAR, "justify-center")
          : "flex min-h-13 items-center justify-center gap-2.5 rounded-xl border border-border bg-card px-4 font-bold hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      }
    >
      <Pencil className="h-5 w-5 shrink-0" aria-hidden="true" />
      {t(admin ? "whoScores" : "iCan")}
    </a>
  );
}
