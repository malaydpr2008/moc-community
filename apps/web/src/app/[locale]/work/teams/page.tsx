"use client";

import type { LastingTeamSummary, TeamGame } from "@moc-community/api-client";
import { ArrowLeft, Plus, Settings } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { btn, input, primary, TeamBadge } from "@/components/domain/teams/team-bits";
import { Link, useRouter } from "@/i18n/routing";
import { createTeam, fetchTeamGames, fetchTeams } from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** Spec 017: the teams I run (all of them for Admins and Organizers) and starting a team. */
export default function TeamsPage() {
  const t = useTranslations("teams");
  const locale = useLocale();
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const [teams, setTeams] = useState<LastingTeamSummary[] | null>(null);
  const [staff, setStaff] = useState(false);
  const [games, setGames] = useState<TeamGame[]>([]);
  const [starting, setStarting] = useState(false);
  const [gameId, setGameId] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const problem = useCallback(
    (code: string | null) => {
      const key = `problem.${(code ?? "").trim()}`;
      return t.has(key) ? t(key) : t("problem.other");
    },
    [t],
  );

  useEffect(() => {
    if (!isLoading && !session.authenticated) router.replace("/auth/login?next=/work/teams");
  }, [isLoading, session.authenticated, router]);

  useEffect(() => {
    if (isLoading || !session.authenticated) return;
    void (async () => {
      const [list, g] = await Promise.all([fetchTeams(), fetchTeamGames()]);
      if (list.ok && list.data) {
        setTeams(list.data.teams);
        setStaff(list.data.is_staff);
      }
      if (g.ok && g.data) {
        setGames(g.data.filter((x) => x.active));
        setGameId((id) => id || g.data?.find((x) => x.active)?.id || "");
      }
    })();
  }, [isLoading, session.authenticated]);

  const start = async () => {
    setBusy(true);
    setError(null);
    const res = await createTeam({ game_id: gameId, name });
    setBusy(false);
    if (res.ok && res.data) router.push(`/work/teams/${res.data.id}`);
    else setError(problem(res.error));
  };

  if (isLoading || !session.authenticated) return null;

  return (
    <div className="mx-auto max-w-3xl space-y-4 pb-8">
      <Link
        href={session.has_workspace_access ? "/work" : "/me"}
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("back")}
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-2xl font-bold">{staff ? t("title") : t("myTeamsTitle")}</h1>
          <p className="text-base text-muted-foreground">{t("hint")}</p>
        </div>
        {session.is_global_admin && (
          <Link href="/work/teams/games" className={btn}>
            <Settings className="h-4 w-4" />
            {t("gamesLink")}
          </Link>
        )}
      </div>

      {!starting ? (
        <button type="button" className={primary} onClick={() => setStarting(true)}>
          <Plus className="h-5 w-5" />
          {t("newTeam")}
        </button>
      ) : (
        <section className="space-y-3 rounded-xl border border-border bg-card p-4">
          <h2 className="text-lg font-bold">{t("newTeam")}</h2>
          {games.length === 0 ? (
            <p className="text-base">{t("noGames")}</p>
          ) : (
            <>
              {games.length > 1 && (
                <label className="block space-y-1">
                  <span className="text-sm font-semibold">{t("game")}</span>
                  <select className={input} value={gameId} onChange={(e) => setGameId(e.target.value)}>
                    {games.map((g) => (
                      <option key={g.id} value={g.id}>
                        {pickField(locale, g, "name")}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <label className="block space-y-1">
                <span className="text-sm font-semibold">{t("name")}</span>
                <input className={input} value={name} onChange={(e) => setName(e.target.value)} />
              </label>
              {!staff && <p className="text-sm text-muted-foreground">{t("startHint")}</p>}
              {error && (
                <p role="alert" className="text-sm font-semibold text-destructive">
                  {error}
                </p>
              )}
              <div className="flex gap-2">
                <button
                  type="button"
                  className={cn(primary, "flex-1")}
                  disabled={busy || !name.trim() || !gameId}
                  onClick={() => void start()}
                >
                  {t("create")}
                </button>
                <button type="button" className={cn(btn, "flex-1")} onClick={() => setStarting(false)}>
                  {t("cancel")}
                </button>
              </div>
            </>
          )}
        </section>
      )}

      {teams !== null && teams.length === 0 && (
        <p className="rounded-xl border border-dashed border-border p-5 text-base text-muted-foreground">
          {t("none")}
        </p>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        {(teams ?? []).map((team) => (
          <Link
            key={team.id}
            href={`/work/teams/${team.id}`}
            className={cn(
              "flex min-h-20 items-center gap-3 rounded-xl border border-border bg-card p-4 hover:border-primary",
              !team.active && "border-dashed opacity-70",
            )}
          >
            <TeamBadge name={team.name} colour={team.colour} logo={team.logo_url} />
            <div className="min-w-0 flex-1">
              <p className="truncate text-base font-bold">{pickField(locale, team, "name")}</p>
              <p className="truncate text-sm text-muted-foreground">
                {locale === "hi" && team.game_name_hi ? team.game_name_hi : team.game_name} ·{" "}
                {t("players", { count: team.players })}
              </p>
              <p className="truncate text-sm text-muted-foreground">
                {team.manager_name ? t("managerIs", { name: team.manager_name }) : t("noManager")}
              </p>
            </div>
            {!team.active && (
              <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                {t("hiddenBadge")}
              </span>
            )}
          </Link>
        ))}
      </div>
    </div>
  );
}
