"use client";

import * as React from "react";
import { AlertTriangle, CalendarRange, GitBranch, Library, Mic2, Settings, Shield, ShieldAlert, ShieldCheck, Trophy, Users } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { AssignedCulturalCategory } from "@moc-community/api-client";

import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Link, useRouter } from "@/i18n/routing";
import { fetchWorkAssignments } from "@/lib/events/api";
import { localDb, type LocalMatchRecord } from "@/lib/offline/db";
import { pickField } from "@/lib/pick";
import { isMemberStaff } from "@/lib/roles";
import { sideName } from "@/lib/draw";

export default function WorkspacePage() {
  const t = useTranslations("work");
  const locale = useLocale();
  const tCultural = useTranslations("cultural");
  const tp = useTranslations("people");
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const { openConflictsCount } = useSync();
  const [matches, setMatches] = React.useState<LocalMatchRecord[]>([]);
  const [culturalCats, setCulturalCats] = React.useState<AssignedCulturalCategory[]>([]);

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) {
      router.replace("/auth/login?next=/work");
    }
  }, [isLoading, session.authenticated, router]);

  React.useEffect(() => {
    let active = true;
    async function loadAssignments() {
      const cached = await localDb.matches
        .filter((m) => !m.is_casual && !m.score_payload?.bye)
        .toArray();
      if (active && cached.length > 0) {
        setMatches(cached.slice(0, 20));
      }
      const res = await fetchWorkAssignments();
      if (active && res.ok && res.data) {
        const list = (res.data.matches ?? []) as unknown as LocalMatchRecord[];
        setMatches(list);
        setCulturalCats(res.data.assigned_cultural_categories ?? []);
        if (list.length) await localDb.matches.bulkPut(list).catch(() => {});
      }
    }
    if (session.authenticated && session.has_workspace_access) {
      void loadAssignments();
    }
    return () => {
      active = false;
    };
  }, [session.authenticated, session.has_workspace_access]);

  if (isLoading || !session.authenticated) {
    return null;
  }

  if (!session.has_workspace_access) {
    return (
      <Card className="mx-auto max-w-lg text-center">
        <CardHeader className="items-center">
          <ShieldAlert className="h-10 w-10 text-destructive" />
          <CardTitle className="pt-2">{t("accessDeniedTitle")}</CardTitle>
          <CardDescription>{t("accessDeniedBody")}</CardDescription>
        </CardHeader>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">{t("title")}</h1>
        <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Card>
          <CardHeader>
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-orange-50 text-orange-700 dark:bg-orange-950/50 dark:text-orange-300">
              <CalendarRange className="h-5 w-5" />
            </div>
            <CardTitle className="pt-2">{t("eventsCardTitle")}</CardTitle>
            <CardDescription>{t("eventsCardDesc")}</CardDescription>
          </CardHeader>
          <CardContent>
            {/* Spec 011 Part D: events open their dashboard; New event starts the helper. */}
            <Button asChild>
              <Link href="/work/events">{t("openEvents")}</Link>
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent text-accent-foreground">
              <Users className="h-5 w-5" />
            </div>
            <CardTitle className="pt-2">{t("membersCardTitle")}</CardTitle>
            <CardDescription>{t("membersCardDesc")}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild variant="outline">
              <Link href="/work/members">{t("openMembers")}</Link>
            </Button>
          </CardContent>
        </Card>

        {isMemberStaff(session.profile?.roles) && (
          <Card>
            <CardHeader>
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent text-accent-foreground">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <CardTitle className="pt-2">{tp("title")}</CardTitle>
              <CardDescription>{tp("cardDesc")}</CardDescription>
            </CardHeader>
            <CardContent>
              <Button asChild variant="outline">
                <Link href="/work/people">{tp("open")}</Link>
              </Button>
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-300">
                <AlertTriangle className="h-5 w-5" />
              </div>
              {openConflictsCount > 0 && (
                <Badge className="bg-rose-600 text-white tabular-nums">
                  {openConflictsCount}
                </Badge>
              )}
            </div>
            <CardTitle className="pt-2">{t("conflictsCardTitle")}</CardTitle>
            <CardDescription>{t("conflictsCardDesc")}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild variant="outline">
              <Link href="/work/conflicts">{t("openConflicts")}</Link>
            </Button>
          </CardContent>
        </Card>

        {session.is_global_admin && (
          <Card>
            <CardHeader>
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent text-accent-foreground">
                <Settings className="h-5 w-5" />
              </div>
              <CardTitle className="pt-2">{t("siteCardTitle")}</CardTitle>
              <CardDescription>{t("siteCardDesc")}</CardDescription>
            </CardHeader>
            <CardContent>
              <Button asChild variant="outline">
                <Link href="/work/settings/site">{t("openSite")}</Link>
              </Button>
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader>
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent text-accent-foreground">
              <Shield className="h-5 w-5" />
            </div>
            <CardTitle className="pt-2">{t("teamsCardTitle")}</CardTitle>
            <CardDescription>{t("teamsCardDesc")}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild variant="outline">
              <Link href="/work/teams">{t("openTeams")}</Link>
            </Button>
          </CardContent>
        </Card>

        {session.is_global_admin && (
          <Card>
            <CardHeader>
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent text-accent-foreground">
                <Library className="h-5 w-5" />
              </div>
              <CardTitle className="pt-2">{t("libraryCardTitle")}</CardTitle>
              <CardDescription>{t("libraryCardDesc")}</CardDescription>
            </CardHeader>
            <CardContent>
              <Button asChild variant="outline">
                <Link href="/work/library">{t("openLibrary")}</Link>
              </Button>
            </CardContent>
          </Card>
        )}

        {session.is_global_admin && (
          <Card>
            <CardHeader>
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent text-accent-foreground">
                <GitBranch className="h-5 w-5" />
              </div>
              <CardTitle className="pt-2">{t("bracketsCardTitle")}</CardTitle>
              <CardDescription>{t("bracketsCardDesc")}</CardDescription>
            </CardHeader>
            <CardContent>
              <Button asChild variant="outline">
                <Link href="/work/brackets">{t("openBrackets")}</Link>
              </Button>
            </CardContent>
          </Card>
        )}
      </div>

      {/* Assigned Cultural Judging List */}
      {culturalCats.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <Mic2 className="h-5 w-5 text-indigo-600" />
            <h2 className="font-heading text-lg font-bold">{tCultural("judgeWorkspaceTitle")}</h2>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            {culturalCats.map((cc) => (
              <div
                key={cc.category_id}
                className="flex items-center justify-between gap-3 rounded-xl border border-indigo-200 bg-card p-4 shadow-xs dark:border-indigo-900"
              >
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold text-indigo-700 dark:text-indigo-300">
                    {pickField(locale, cc, "festival_title")} • {pickField(locale, cc, "module_name")}
                  </div>
                  <div className="mt-1 truncate text-sm font-bold text-foreground">
                    {pickField(locale, cc, "category_name")}
                  </div>
                  <div className="mt-0.5 flex items-center gap-2 text-xs text-muted-foreground tabular-nums">
                    <span>
                      {tCultural("scoredProgress", {
                        scored: cc.scored_count,
                        total: cc.total_performances_count,
                      })}
                    </span>
                    {cc.winners_published && (
                      <Badge className="bg-emerald-600 text-white">
                        {tCultural("winnersPublishedBadge")}
                      </Badge>
                    )}
                  </div>
                </div>
                <Button asChild size="sm" className="bg-indigo-600 hover:bg-indigo-700">
                  <Link href={`/work/judge/${cc.category_id}`}>{tCultural("openJudgeSheet")}</Link>
                </Button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Assigned Matches Quick-Score List */}
      <div className="space-y-3">
        <div className="flex items-center gap-2">
          <Trophy className="h-5 w-5 text-primary" />
          <h2 className="font-heading text-lg font-bold">{t("assignedMatchesTitle")}</h2>
        </div>

        {matches.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border bg-card p-6 text-center text-sm text-muted-foreground">
            {t("noAssignedMatches")}
          </div>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {matches.map((m) => (
              <div
                key={m.id}
                className="flex items-center justify-between gap-3 rounded-xl border border-border bg-card p-4 shadow-xs"
              >
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold text-muted-foreground">
                    {pickField(locale, m, "module_name")} • {pickField(locale, m, "category_name")} •{" "}
                    {m.round_label}
                  </div>
                  <div className="mt-1 truncate text-sm font-bold text-foreground">
                    {sideName(m.side_a_name, locale)} vs {sideName(m.side_b_name, locale)}
                  </div>
                  <div className="mt-0.5 text-xs text-muted-foreground tabular-nums">
                    {String(m.score_payload?.summary ?? m.status)}
                  </div>
                </div>
                <Button asChild size="sm">
                  <Link href={`/work/score/${m.id}`}>{t("scoreAction")}</Link>
                </Button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
