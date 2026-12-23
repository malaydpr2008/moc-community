"use client";

import { ChevronRight, SlidersHorizontal } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { Link } from "@/i18n/routing";
import { worksInControl } from "@/lib/roles";
import { cn } from "@/lib/utils";

const SHAPE =
  "flex min-h-13 items-center gap-2.5 rounded-xl bg-stone-900 px-4 font-bold text-white hover:bg-stone-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring dark:bg-stone-800";

/** Whether to show the way to Control on a public page. Black always means: only staff sees this. */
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
    <Link href={`/work/events/${slug}/control`} className={cn(SHAPE, className)}>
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
  const works = useWorksHere(festivalId);
  if (!works || (status !== "SCHEDULED" && status !== "IN_PROGRESS")) return null;
  return (
    <Link href={`/work/events/${slug}/control#${status === "IN_PROGRESS" ? "result" : "match"}/${matchId}`} className={cn(SHAPE, "justify-center", className)}>
      {t(status === "IN_PROGRESS" ? "result" : "startOrResult")}
    </Link>
  );
}
