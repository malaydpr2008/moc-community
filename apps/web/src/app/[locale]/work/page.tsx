"use client";

import * as React from "react";
import {
  AlertTriangle,
  CalendarPlus,
  CalendarRange,
  ChevronRight,
  ClipboardList,
  GitBranch,
  Library,
  Mic2,
  Printer,
  Settings,
  Shield,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  Trash2,
  Trophy,
  Upload,
  Users,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { AssignedCulturalCategory } from "@moc-community/api-client";

import { useAuth } from "@/components/domain/auth-provider";
import { ControlLinks } from "@/components/domain/control/control-links";
import { QuickResultSheet } from "@/components/domain/events/quick-result-sheet";
import { NewsLink } from "@/components/domain/news/news-link";
import { useSite } from "@/components/domain/site-provider";
import { useSync } from "@/components/domain/sync-provider";
import { VolunteersLink } from "@/components/domain/volunteers/volunteers-link";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Link, useRouter } from "@/i18n/routing";
import { fetchWorkAssignments } from "@/lib/events/api";
import { sideName } from "@/lib/draw";
import { localDb, type LocalMatchRecord } from "@/lib/offline/db";
import { putListedMatches } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { usesRally } from "@/lib/rally";
import { isMemberStaff, manageScope, worksInControl } from "@/lib/roles";

/** Whoever has only these does one thing, and the papers are not part of it. */
const ONLY_ONE_THING = [
  "EDITOR",
  "EVENT_ADMIN",
  "JOURNALIST",
  "MATCH_SCORER",
  "MATCH_STARTER",
  "STAGE",
  "TRUSTED_SCORER",
  "TRUSTED_WRITER",
];

/** Spec 022 US5 / FR-011: focused 3-area Workspace for a 1–2 person organizing team. */
export default function WorkspacePage() {
  const t = useTranslations("work");
  const tSimple = useTranslations("workSimple");
  const tCleanUp = useTranslations("cleanUp");
  const tRecord = useTranslations("volunteerRecord");
  const tPractice = useTranslations("practice");
  const tFree = useTranslations("volunteer.scoring");
  const locale = useLocale();
  const tCultural = useTranslations("cultural");
  const tDirectPodium = useTranslations("directPodium");
  const tQueue = useTranslations("callingQueue");
  const tp = useTranslations("people");
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const { current } = useSite();
  const { openConflictsCount } = useSync();
  const [matches, setMatches] = React.useState<LocalMatchRecord[]>([]);
  const [culturalCats, setCulturalCats] = React.useState<AssignedCulturalCategory[]>([]);
  const [directPodiumCats, setDirectPodiumCats] = React.useState<
    Array<{ id: string; name: string; name_hi: string; module_id: string; module_name: string; module_name_hi: string }>
  >([]);
  const [assignedFestivals, setAssignedFestivals] = React.useState<
    Array<{ slug: string; title: string; title_hi: string }>
  >([]);
  const [practiceSlug, setPracticeSlug] = React.useState<string | null>(null);
  const tRally = useTranslations("rally");
  const [quickMatch, setQuickMatch] = React.useState<LocalMatchRecord | null>(null);

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) {
      router.replace("/auth/login?next=/work");
    }
  }, [isLoading, session.authenticated, router]);

  const seesAll = Boolean(session.is_global_admin) || manageScope(session.profile?.roles).all;

  const loadAssignments = React.useCallback(async () => {
    // Whoever sees every event has a separate way to the made-up matches of the practice event.
    const practice = seesAll ? await localDb.festivals.filter((f) => Boolean(f.is_practice)).first().catch(() => undefined) : undefined;
    const cached = await localDb.matches
      .filter((m) => !m.is_casual && !m.score_payload?.bye && (!practice || m.festival_id !== practice.id))
      .toArray();
    if (cached.length > 0) {
      setMatches(cached.slice(0, 20));
    }
    const cachedPodiumCats = await localDb.categories
      .filter((c) => c.format === "DIRECT_PODIUM")
      .toArray()
      .catch(() => []);
    if (cachedPodiumCats.length > 0) {
      const modIds = Array.from(new Set(cachedPodiumCats.map((c) => c.module_id)));
      const mods = await localDb.modules.where("id").anyOf(modIds).toArray().catch(() => []);
      const modById = new Map(mods.map((m) => [m.id, m]));
      setDirectPodiumCats(
        cachedPodiumCats.filter((c) => !practice || modById.get(c.module_id)?.festival_id !== practice.id).map((c) => {
          const mod = modById.get(c.module_id);
          return {
            id: c.id,
            name: c.name ?? "",
            name_hi: c.name_hi ?? "",
            module_id: c.module_id,
            module_name: mod?.name ?? "",
            module_name_hi: mod?.name_hi ?? "",
          };
        }),
      );
    }
    const res = await fetchWorkAssignments();
    if (res.ok && res.data) {
      const list = (res.data.matches ?? []) as unknown as LocalMatchRecord[];
      const cats = res.data.assigned_cultural_categories ?? [];
      setMatches(list);
      setCulturalCats(cats);
      const festMap = new Map<string, { slug: string; title: string; title_hi: string }>();
      setPracticeSlug(res.data.festivals?.find((f) => f.is_practice)?.slug ?? null);
      for (const f of res.data.festivals ?? []) {
        if (f.is_practice) continue;
        if (f.slug && !festMap.has(f.slug)) {
          festMap.set(f.slug, {
            slug: f.slug,
            title: f.title ?? f.slug,
            title_hi: f.title_hi ?? "",
          });
        }
      }
      const hidden = res.data.festivals?.find((f) => f.is_practice)?.slug;
      for (const cc of cats) {
        if (cc.festival_slug && cc.festival_slug !== hidden && !festMap.has(cc.festival_slug)) {
          festMap.set(cc.festival_slug, {
            slug: cc.festival_slug,
            title: cc.festival_title ?? cc.festival_slug,
            title_hi: cc.festival_title_hi ?? "",
          });
        }
      }
      setAssignedFestivals(Array.from(festMap.values()));
      if (list.length) await putListedMatches(list).catch(() => {});
    }
  }, [seesAll]);

  React.useEffect(() => {
    if (session.authenticated && session.has_workspace_access) {
      void loadAssignments();
    }
  }, [session.authenticated, session.has_workspace_access, loadAssignments]);

  const paperworkFestivals = React.useMemo(() => {
    if (assignedFestivals.length > 0) return assignedFestivals;
    const active = current?.festival;
    if (active?.slug) {
      return [{ slug: active.slug, title: active.title ?? active.slug, title_hi: active.title_hi ?? "" }];
    }
    return [];
  }, [assignedFestivals, current?.festival]);
  // The big buttons open the event of the front page, not just the first one of the list.
  const mainEvent = paperworkFestivals.find((f) => f.slug === current?.festival?.slug) ?? paperworkFestivals[0];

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

  const eventScope = manageScope(session.profile?.roles);
  const canManageEvents =
    session.is_global_admin || eventScope.all || eventScope.eventIds.length > 0;
  const canManagePeople = session.is_global_admin || isMemberStaff(session.profile?.roles);
  const runsEvent = (session.profile?.roles ?? []).some((r) => r.role === "EVENT_ADMIN");
  const onlyEditor = (session.profile?.roles ?? []).every((r) => ONLY_ONE_THING.includes(r.role));
  const showAreasGrid = canManageEvents || canManagePeople || session.is_global_admin;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">{t("title")}</h1>
        <p className="text-base text-muted-foreground">{tSimple("subtitle")}</p>
      </div>

      {/* Conditional Sync Conflicts banner — shown only when conflicts actually exist */}
      {openConflictsCount > 0 && (
        <Link
          href="/work/conflicts"
          role="alert"
          className="flex min-h-14 flex-wrap items-center justify-between gap-3 rounded-xl border-2 border-rose-400 bg-rose-50 px-4 py-3 text-rose-950 hover:border-rose-500 dark:border-rose-800 dark:bg-rose-950/50 dark:text-rose-100"
        >
          <div className="flex items-center gap-3">
            <AlertTriangle className="h-5 w-5 shrink-0 text-rose-600" />
            <span className="text-base font-bold">
              {tSimple("conflictsAlert", { count: openConflictsCount })}
            </span>
          </div>
          <span className="inline-flex items-center gap-1 text-sm font-bold">
            {t("openConflicts")}
            <ChevronRight className="h-4 w-4" />
          </span>
        </Link>
      )}

      {/* 3 Clear Solo-Organizer Areas (role-scoped per US5 AS3) */}
      {showAreasGrid && (
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* 1. Events (Admins & Organizers) */}
        {canManageEvents && (
        <Card className="flex flex-col">
          <CardHeader>
            <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-orange-50 text-orange-700 dark:bg-orange-950/50 dark:text-orange-300">
              <CalendarRange className="h-6 w-6" />
            </div>
            <CardTitle className="pt-2 text-lg">{tSimple("eventsTitle")}</CardTitle>
            <CardDescription className="text-sm">{tSimple("eventsDesc")}</CardDescription>
          </CardHeader>
          <CardContent className="mt-auto flex flex-col gap-2">
            <Button asChild className="min-h-12 w-full justify-between text-base">
              <Link href="/work/events">
                {t("openEvents")}
                <ChevronRight className="h-5 w-5" />
              </Link>
            </Button>
            <Button asChild variant="outline" className="min-h-12 w-full justify-start gap-2 text-base">
              <Link href="/work/events/new">
                <CalendarPlus className="h-5 w-5" />
                {tSimple("newEvent")}
              </Link>
            </Button>
            {mainEvent && <ControlLinks slug={mainEvent.slug} />}
            {mainEvent && <VolunteersLink slug={mainEvent.slug} />}
            {mainEvent && <NewsLink slug={mainEvent.slug} />}
            {mainEvent && (
              <Button
                asChild
                variant="outline"
                className="min-h-12 w-full justify-start gap-2 border-primary/50 text-base font-semibold text-primary hover:bg-primary/10"
              >
                <Link href={`/work/events/${mainEvent.slug}/paperwork`}>
                  <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
                  <span className="truncate">{tSimple("printPaperworkPack")}</span>
                </Link>
              </Button>
            )}
          </CardContent>
        </Card>
        )}

        {/* 2. People & Teams (Admins, Organizers, Member Managers) */}
        {canManagePeople && (
        <Card className="flex flex-col">
          <CardHeader>
            <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-accent text-accent-foreground">
              <Users className="h-6 w-6" />
            </div>
            <CardTitle className="pt-2 text-lg">{tSimple("peopleTitle")}</CardTitle>
            <CardDescription className="text-sm">{tSimple("peopleDesc")}</CardDescription>
          </CardHeader>
          <CardContent className="mt-auto flex flex-col gap-2">
            <WorkRow href="/work/members" icon={<Users className="h-4 w-4" />} label={t("membersCardTitle")} />
            <WorkRow href="/work/members/import" icon={<Upload className="h-4 w-4" />} label={tSimple("importExcel")} />
            <WorkRow href="/work/teams" icon={<Shield className="h-4 w-4" />} label={t("teamsCardTitle")} />
            <WorkRow href="/work/people" icon={<ShieldCheck className="h-4 w-4" />} label={tp("title")} />
          </CardContent>
        </Card>
        )}

        {/* 3. Setup & Library (Global Admin) */}
        {session.is_global_admin && (
          <Card className="flex flex-col">
            <CardHeader>
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-accent text-accent-foreground">
                <Settings className="h-6 w-6" />
              </div>
              <CardTitle className="pt-2 text-lg">{tSimple("setupTitle")}</CardTitle>
              <CardDescription className="text-sm">{tSimple("setupDesc")}</CardDescription>
            </CardHeader>
            <CardContent className="mt-auto flex flex-col gap-2">
              <WorkRow href="/work/library" icon={<Library className="h-4 w-4" />} label={tSimple("libraryLink")} />
              <WorkRow href="/work/brackets" icon={<GitBranch className="h-4 w-4" />} label={t("bracketsCardTitle")} />
              <WorkRow href="/work/settings/site" icon={<Settings className="h-4 w-4" />} label={t("siteCardTitle")} />
              <WorkRow href="/work/settings/fresh-start" icon={<Trash2 className="h-4 w-4" />} label={tCleanUp("freshTitle")} />
              <WorkRow href="/work/settings/practice" icon={<SlidersHorizontal className="h-4 w-4" />} label={tPractice("title")} />
              <WorkRow href="/work/settings/volunteer-record" icon={<ClipboardList className="h-4 w-4" />} label={tRecord("title")} />
            </CardContent>
          </Card>
        )}
      </div>
      )}

      {/* Spec 013: scorers, judges and editors send news too. */}
      {!canManageEvents && mainEvent && (
        <div className="grid gap-2">
          {worksInControl(session.profile?.roles, false, null) && <ControlLinks slug={mainEvent.slug} large />}
          {runsEvent && <VolunteersLink slug={mainEvent.slug} />}
          <NewsLink slug={mainEvent.slug} />
          {(session.profile?.roles ?? []).some((r) => r.role === "TRUSTED_SCORER") && (
            <WorkRow href={`/events/${mainEvent.slug}/volunteer`} icon={<ClipboardList className="h-4 w-4" />} label={tFree("free")} />
          )}
        </div>
      )}

      {/* Spec 054 story 5: apart from the real event, for the people who try things there. */}
      {practiceSlug && !session.is_global_admin && worksInControl(session.profile?.roles, false, null) && (
        <WorkRow href={`/work/events/${practiceSlug}/control`} icon={<SlidersHorizontal className="h-4 w-4" />} label={tPractice("title")} />
      )}

      {/* Assigned Cultural Judging List */}
      {directPodiumCats.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <Trophy className="h-5 w-5 text-amber-600" aria-hidden="true" />
            <h2 className="font-heading text-lg font-bold">{tDirectPodium("sectionTitle")}</h2>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {directPodiumCats.map((dp) => (
              <div
                key={dp.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-card p-4 shadow-xs dark:border-amber-900"
              >
                <div className="min-w-0">
                  {dp.module_name && (
                    <div className="truncate text-sm font-semibold text-amber-700 dark:text-amber-300">
                      {pickField(locale, dp, "module_name")}
                    </div>
                  )}
                  <div className="mt-0.5 truncate text-base font-bold text-foreground">
                    {pickField(locale, dp, "name")}
                  </div>
                </div>
                <Button asChild size="sm" className="min-h-12 text-base">
                  <Link href={`/work/podium/${dp.id}`}>{tDirectPodium("openScorer")}</Link>
                </Button>
              </div>
            ))}
          </div>
        </div>
      )}

      {paperworkFestivals.length > 0 && !onlyEditor && (!canManageEvents || paperworkFestivals.length > 1) && (
        <section className="space-y-3 rounded-2xl border border-primary/30 bg-card p-4">
          <div className="space-y-1">
            <h2 className="flex items-center gap-2 font-heading text-lg font-bold text-foreground">
              <Printer className="h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
              <span>{tSimple("paperworkSectionTitle")}</span>
            </h2>
            <p className="text-base text-muted-foreground">{tSimple("paperworkSectionDesc")}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {paperworkFestivals.map((f) => (
              <Button
                key={f.slug}
                asChild
                variant="outline"
                className="min-h-12 max-w-full border-primary/50 text-base font-semibold text-primary hover:bg-primary/10"
              >
                <Link href={`/work/events/${f.slug}/paperwork`}>
                  <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
                  <span className="truncate">
                    {tSimple("printPaperworkPack")} · {pickField(locale, f, "title")}
                  </span>
                </Link>
              </Button>
            ))}
          </div>
        </section>
      )}

      {culturalCats.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <Mic2 className="h-5 w-5 text-indigo-600" />
            <h2 className="font-heading text-lg font-bold">{tCultural("judgeWorkspaceTitle")}</h2>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {culturalCats.map((cc) => (
              <div
                key={cc.category_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-indigo-200 bg-card p-4 shadow-xs dark:border-indigo-900"
              >
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold text-indigo-700 dark:text-indigo-300">
                    {pickField(locale, cc, "festival_title")} · {pickField(locale, cc, "module_name")}
                  </div>
                  <div className="mt-1 truncate text-base font-bold text-foreground">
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
                <div className="flex flex-wrap gap-2">
                  <Button asChild size="sm" variant="outline" className="min-h-12 text-base">
                    <Link href={`/work/stage/${cc.category_id}`}>{tQueue("openPanel")}</Link>
                  </Button>
                  <Button asChild size="sm" className="min-h-12 bg-indigo-600 hover:bg-indigo-700">
                    <Link href={`/work/judge/${cc.category_id}`}>{tCultural("openJudgeSheet")}</Link>
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Assigned Matches Quick-Result / Scoreboard List */}
      {matches.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <Trophy className="h-5 w-5 text-primary" />
            <h2 className="font-heading text-lg font-bold">{t("assignedMatchesTitle")}</h2>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {matches.map((m) => (
              <div
                key={m.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card p-4 shadow-xs"
              >
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold text-muted-foreground">
                    {pickField(locale, m, "module_name")} · {pickField(locale, m, "category_name")} ·{" "}
                    {m.round_label}
                  </div>
                  <div className="mt-1 truncate text-base font-bold text-foreground">
                    {sideName(m.side_a_name, locale)} vs {sideName(m.side_b_name, locale)}
                  </div>
                  <div className="mt-0.5 text-xs text-muted-foreground tabular-nums">
                    {String(m.score_payload?.summary ?? m.status)}
                  </div>
                </div>
                {usesRally(m) ? (
                  <Button asChild size="sm" className="min-h-12">
                    <Link href={`/work/score/${m.id}/points`}>{tRally("score")}</Link>
                  </Button>
                ) : m.module_template_type === "CRICKET_INNINGS" ? (
                  <Button asChild size="sm" className="min-h-12">
                    <Link href={`/work/scorecard/${m.id}`}>{tSimple("scoreboard")}</Link>
                  </Button>
                ) : (
                  <Button
                    type="button"
                    size="sm"
                    className="min-h-12"
                    onClick={() => setQuickMatch(m)}
                  >
                    {tSimple("enterResult")}
                  </Button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      <QuickResultSheet
        match={quickMatch}
        allowDraw={quickMatch?.stage === "GROUP" || quickMatch?.stage === ""}
        onOpenChange={(open) => !open && setQuickMatch(null)}
        onSaved={() => loadAssignments()}
      />
    </div>
  );
}

function WorkRow({
  href,
  icon,
  label,
}: {
  href: string;
  icon: React.ReactNode;
  label: string;
}) {
  return (
    <Link
      href={href}
      className="flex min-h-12 items-center justify-between gap-2 rounded-lg border border-border bg-background px-3 text-base font-semibold hover:border-primary"
    >
      <span className="flex items-center gap-2.5">
        <span className="text-muted-foreground">{icon}</span>
        {label}
      </span>
      <ChevronRight className="h-4 w-4 text-muted-foreground" />
    </Link>
  );
}
