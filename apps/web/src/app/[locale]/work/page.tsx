"use client";

import * as React from "react";
import { AlertTriangle, CalendarRange, ShieldAlert, Trophy, Users } from "lucide-react";
import { useTranslations } from "next-intl";

import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Link, useRouter } from "@/i18n/routing";
import { fetchWorkAssignments } from "@/lib/events/api";
import { localDb, type LocalMatchRecord } from "@/lib/offline/db";

export default function WorkspacePage() {
  const t = useTranslations("work");
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const { openConflictsCount } = useSync();
  const [matches, setMatches] = React.useState<LocalMatchRecord[]>([]);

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
            <CardTitle className="pt-2">{t("festivalsCardTitle")}</CardTitle>
            <CardDescription>{t("festivalsCardDesc")}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild>
              <Link href="/work/festivals">{t("openFestivals")}</Link>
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
      </div>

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
                    {m.module_name} • {m.category_name} • {m.round_label}
                  </div>
                  <div className="mt-1 truncate text-sm font-bold text-foreground">
                    {m.side_a_name} vs {m.side_b_name}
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
