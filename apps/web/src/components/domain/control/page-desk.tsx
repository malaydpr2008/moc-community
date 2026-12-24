"use client";

import dynamic from "next/dynamic";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { useView } from "@/components/domain/control/use-view";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { leadsEvent } from "@/lib/leads";

// Only whoever opens one of them loads it.
const MatchCodePage = dynamic(() => import("@/components/domain/volunteers/match-code-page").then((m) => m.MatchCodePage), { ssr: false });
const StaffSheet = dynamic(() => import("@/components/domain/control/staff-sheet"), { ssr: false });
const STAFF_VIEWS = ["match", "scorer", "code", "missing", "places", "change", "early", "message", "late"];

/**
 * On the schedule, the monitor, the event page and the page of a match (spec 069): admins run a match,
 * and everybody else offers to score it, without leaving the page. The server checks every tap.
 */
export function PageDesk({ slug, festivalId, onChanged }: { slug: string; festivalId?: string | null; onChanged?: () => void }) {
  const t = useTranslations("findMatch");
  const view = useView(true);
  const { session, isLoading } = useAuth();
  if (isLoading || !view.name) return null;
  if (view.name === "ask" && view.id) {
    const close = () => {
      view.close();
      onChanged?.();
    };
    return (
      <Sheet open onOpenChange={(open) => !open && close()}>
        <SheetContent aria-describedby={undefined} className="block max-w-lg overflow-y-auto overscroll-contain bg-background p-4 pb-10">
          <SheetTitle className="flex min-h-12 items-center pr-14 font-heading text-xl leading-6">{t("askTitle")}</SheetTitle>
          <div className="pt-3">
            <MatchCodePage key={view.id} itemId={view.id} inSheet />
          </div>
        </SheetContent>
      </Sheet>
    );
  }
  if (!session.authenticated || !leadsEvent(session, festivalId) || !STAFF_VIEWS.includes(view.name)) return null;
  return <StaffSheet slug={slug} view={view} onChanged={() => onChanged?.()} />;
}
