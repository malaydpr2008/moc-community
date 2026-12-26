"use client";

import { ChevronRight, Pencil, SlidersHorizontal } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { Link } from "@/i18n/routing";
import { askHref, manageHref, scorerHref } from "@/lib/events/desk-links";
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
