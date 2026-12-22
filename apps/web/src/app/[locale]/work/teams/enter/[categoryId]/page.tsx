"use client";

import type { EntryTeam, TeamEntryState, TeamGame } from "@moc-community/api-client";
import { AlertTriangle, ArrowLeft, Check, Link2, Plus, UserPlus } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { IntakeExtrasFields } from "@/components/domain/events/intake-extras-fields";
import { RegistrationClosed } from "@/components/domain/events/registration-closed";
import { Face } from "@/components/domain/teams/person-picker";
import { btn, input, primary, TeamBadge } from "@/components/domain/teams/team-bits";
import { Link, useRouter } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import {
  addEntryPlayer,
  enterTeam,
  fetchTeamEntries,
  fetchTeamGames,
  linkImportedTeams,
  setEntrySquad,
  updateCategory,
} from "@/lib/events/api";
import { asIntakePrompts, intakeExtrasProblem, type IntakeAnswers } from "@/lib/events/intake";
import { sideName } from "@/lib/draw";
import { pickField } from "@/lib/pick";
import { entryPick, roleLabel } from "@/lib/teams";
import { cn } from "@/lib/utils";

/** Spec 017 Part B: enter a lasting team into a group; its squad is copied and can be trimmed. */
export default function TeamEntryPage() {
  const t = useTranslations("teams");
  const te = useTranslations("teams.entry");
  const params = useParams<{ categoryId: string }>();
  const categoryId = String(params?.categoryId ?? "");
  const router = useRouter();
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const [state, setState] = useState<TeamEntryState | null>(null);
  const [limits, setLimits] = useState({ squad_min: "", squad_max: "", playing: "" });
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [games, setGames] = useState<TeamGame[]>([]);
  const [gameId, setGameId] = useState("");
  const [linking, setLinking] = useState(false);

  const load = useCallback(async () => {
    const res = await orOffline(fetchTeamEntries(categoryId));
    if (res.error === "offline") setError(te("problem.offline"));
    if (res.ok && res.data) {
      setState(res.data);
      setLimits({
        squad_min: res.data.limits.squad_min ? String(res.data.limits.squad_min) : "",
        squad_max: res.data.limits.squad_max ? String(res.data.limits.squad_max) : "",
        playing: res.data.limits.playing ? String(res.data.limits.playing) : "",
      });
    }
  }, [categoryId, te]);

  const unlinked = state?.runs_event ? state.unlinked_entries : 0;
  useEffect(() => {
    if (!unlinked || games.length > 0) return;
    void orOffline(fetchTeamGames()).then((res) => {
      if (!res.ok || !res.data) return;
      const active = res.data.filter((g) => g.active);
      setGames(active);
      setGameId((cur) => cur || state?.suggested_game_id || (active.length === 1 ? active[0].id : ""));
    });
  }, [unlinked, games.length, state?.suggested_game_id]);

  const linkTeams = async () => {
    if (!gameId) return;
    setLinking(true);
    setError(null);
    const res = await orOffline(linkImportedTeams(categoryId, gameId));
    setLinking(false);
    if (res.ok && res.data) {
      setState(res.data);
      setNotice(te("linked", { count: unlinked }));
    } else {
      const key = `problem.${res.error ?? ""}`;
      setError(te.has(key) ? te(key) : t.has(key) ? t(key) : te("problem.other"));
    }
  };

  useEffect(() => {
    if (!isLoading && !session.authenticated) router.replace(`/auth/login?next=/work/teams/enter/${categoryId}`);
    if (!isLoading && session.authenticated && categoryId) void load();
  }, [isLoading, session.authenticated, categoryId, load, router]);

  const saveLimits = async () => {
    const num = (v: string) => (v.trim() ? Number(v) : null);
    const res = await orOffline(
      updateCategory(categoryId, {
        squad_min: num(limits.squad_min),
        squad_max: num(limits.squad_max),
        playing: num(limits.playing),
      }),
    );
    if (res.ok) {
      setNotice(t("saved"));
      void load();
    } else setError(te(res.error === "offline" ? "problem.offline" : "problem.other"));
  };

  if (isLoading || !session.authenticated) return null;

  return (
    <div className="mx-auto max-w-3xl space-y-4 pb-8">
      <button
        type="button"
        onClick={() => router.back()}
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("back")}
      </button>
      <div>
        <h1 className="font-heading text-2xl font-bold">{te("title")}</h1>
        <p className="text-base text-muted-foreground">{te("hint")}</p>
      </div>
      {state && !state.entries_open && (
        <p className="rounded-lg bg-amber-100 px-3 py-2 text-base font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
          {state.runs_event ? te("closedStaff") : te("closed")}
        </p>
      )}
      <RegistrationClosed closesAt={state?.closes_at} />
      {error && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive">
          {error}
        </p>
      )}
      {notice && (
        <p
          role="status"
          className="rounded-lg bg-emerald-100 px-3 py-2 text-base text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
        >
          {notice}
        </p>
      )}

      {state?.runs_event && (
        <section className="space-y-3 rounded-xl border border-border bg-card p-4">
          <h2 className="text-lg font-bold">{te("limitsTitle")}</h2>
          <p className="text-sm text-muted-foreground">{te("limitsHint")}</p>
          <div className="grid grid-cols-3 gap-2">
            {(["squad_min", "squad_max", "playing"] as const).map((key) => (
              <label key={key} className="block space-y-1">
                <span className="text-sm font-semibold">{te(key)}</span>
                <input
                  className={input}
                  type="number"
                  inputMode="numeric"
                  min={1}
                  max={60}
                  value={limits[key]}
                  onChange={(e) => setLimits({ ...limits, [key]: e.target.value })}
                />
              </label>
            ))}
          </div>
          <button type="button" className={btn} onClick={() => void saveLimits()}>
            {t("save")}
          </button>
        </section>
      )}

      {unlinked > 0 && (
        <section className="space-y-3 rounded-xl border-2 border-amber-400 bg-amber-50 p-4 dark:bg-amber-950/40">
          <h2 className="text-lg font-bold">{te("unlinkedTitle", { count: unlinked })}</h2>
          <p className="text-base">{te("unlinkedHint")}</p>
          <label className="block space-y-1">
            <span className="text-sm font-semibold">{te("unlinkedGame")}</span>
            <select className={input} value={gameId} onChange={(e) => setGameId(e.target.value)}>
              <option value="">{te("unlinkedPickGame")}</option>
              {games.map((g) => (
                <option key={g.id} value={g.id}>
                  {pickField(locale, g, "name")}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className={cn(primary, "w-full")}
            disabled={!gameId || linking}
            onClick={() => void linkTeams()}
          >
            <Link2 className="h-5 w-5" />
            {te("unlinkedButton", { count: unlinked })}
          </button>
        </section>
      )}

      {state && state.teams.length === 0 && (
        <section className="space-y-3 rounded-xl border border-dashed border-border p-5">
          <p className="text-base">{te("noTeams")}</p>
          <Link href="/work/teams" className={primary}>
            <Plus className="h-5 w-5" />
            {t("newTeam")}
          </Link>
        </section>
      )}
      {state?.teams.map((team) => (
        <TeamCard
          key={team.id}
          team={team}
          categoryId={categoryId}
          canAct={state.entries_open || state.runs_event}
          activity={state}
          onDone={(next, text) => {
            setState((s) => (s ? { ...s, teams: s.teams.map((x) => (x.id === next.id ? next : x)) } : s));
            setNotice(text);
            setError(null);
          }}
          onError={(text) => {
            setError(text);
            setNotice(null);
          }}
        />
      ))}
    </div>
  );
}

function TeamCard({
  team,
  categoryId,
  canAct,
  activity,
  onDone,
  onError,
}: {
  team: EntryTeam;
  categoryId: string;
  canAct: boolean;
  /** Spec 028: the activity's own questions and rules, asked when a team is entered. */
  activity: TeamEntryState;
  onDone: (team: EntryTeam, text: string) => void;
  onError: (text: string) => void;
}) {
  const t = useTranslations("teams");
  const te = useTranslations("teams.entry");
  const tl = useTranslations("teams.lineup");
  const tIntake = useTranslations("intake");
  const locale = useLocale();
  const entered = Boolean(team.registration_id);
  const [picked, setPicked] = useState<Set<string>>(() => entryPick(team.players, team.limits.squad_max, entered));
  const [busy, setBusy] = useState(false);
  const [answers, setAnswers] = useState<IntakeAnswers>({});
  const [rulesAccepted, setRulesAccepted] = useState(false);
  const [extrasError, setExtrasError] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [adding, setAdding] = useState(false);
  // Organizers may enter a team without the answers, so nothing is marked as required for them.
  const prompts = asIntakePrompts(activity.intake_prompts).map((p) =>
    activity.runs_event ? { ...p, required: false } : p,
  );
  const rulesAsked = activity.rules_declaration_required;

  useEffect(() => {
    setPicked(entryPick(team.players, team.limits.squad_max, Boolean(team.registration_id)));
  }, [team]);

  const max = team.limits.squad_max;
  const min = team.limits.squad_min;
  const tooMany = Boolean(max && picked.size > max);
  const tooFew = Boolean(min && picked.size < min) || picked.size === 0;

  const problem = (code: string | null) => {
    const key = `problem.${(code ?? "").trim()}`;
    if (code === "squad_too_big") return te("problem.squad_too_big", { n: max ?? 0 });
    if (code === "squad_too_small") return te("problem.squad_too_small", { n: min ?? 1 });
    return te.has(key) ? te(key) : t.has(key) ? t(key) : te("problem.other");
  };

  const addPlayer = async () => {
    const name = newName.trim();
    if (!name || !team.registration_id) return;
    setAdding(true);
    setExtrasError(null);
    const res = await orOffline(addEntryPlayer(team.registration_id, { name }));
    setAdding(false);
    if (res.ok && res.data) {
      setNewName("");
      onDone(res.data, te("playerAdded", { name }));
    } else setExtrasError(problem(res.error));
  };

  const toggle = (id: string) =>
    setPicked((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const submit = async () => {
    setExtrasError(null);
    if (!entered) {
      const wrong = intakeExtrasProblem(prompts, answers, {
        required: rulesAsked && !activity.runs_event,
        accepted: rulesAccepted,
      });
      if (wrong) {
        setExtrasError(tIntake(wrong));
        return;
      }
    }
    setBusy(true);
    const ids = team.players.filter((p) => picked.has(p.member_id)).map((p) => p.member_id);
    const request = entered
      ? setEntrySquad(
          team.registration_id as string,
          team.players.filter((p) => picked.has(p.member_id)).map((p) => ({ member_id: p.member_id, roles: p.roles })),
        )
      : enterTeam(categoryId, team.id, ids, {
          ...(prompts.length > 0 ? { custom_responses: answers } : {}),
          ...(rulesAsked ? { rules_declaration_accepted: rulesAccepted } : {}),
        });
    const res = await orOffline(request);
    setBusy(false);
    if (res.ok && res.data) onDone(res.data, entered ? te("squadSaved") : te("entered", { name: team.name }));
    else if (res.error === "offline") setExtrasError(problem(res.error)); // Beside the button.
    else onError(problem(res.error));
  };

  return (
    <section className="space-y-3 rounded-xl border border-border bg-card p-4">
      <div className="flex items-center gap-3">
        <TeamBadge name={team.name} colour={team.colour} logo={team.logo_url} />
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-lg font-bold">{pickField(locale, team, "name")}</h2>
          <p className="text-sm text-muted-foreground">
            {locale === "hi" && team.game_name_hi ? team.game_name_hi : team.game_name}
          </p>
        </div>
        {entered && (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-3 py-1 text-sm font-semibold text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
            <Check className="h-4 w-4" />
            {te("isEntered")}
          </span>
        )}
      </div>
      <p className={cn("text-base font-semibold", (tooMany || tooFew) && "text-destructive")}>
        {max ? te("countOfMax", { count: picked.size, max }) : te("count", { count: picked.size })}
        {team.limits.playing ? ` · ${te("playingN", { n: team.limits.playing })}` : ""}
      </p>
      <ul className="space-y-2">
        {team.players.map((p) => {
          const blocked = Boolean(p.other_team);
          return (
            <li key={p.member_id}>
              <label
                className={cn(
                  "flex min-h-14 items-center gap-3 rounded-lg border border-border p-2",
                  blocked ? "opacity-60" : "cursor-pointer hover:border-primary",
                  picked.has(p.member_id) && "border-primary bg-primary/5",
                )}
              >
                <input
                  type="checkbox"
                  className="h-6 w-6 shrink-0"
                  disabled={blocked || !canAct}
                  checked={picked.has(p.member_id)}
                  onChange={() => toggle(p.member_id)}
                />
                <Face name={p.full_name} url={p.avatar_url} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-base font-semibold">{p.full_name}</p>
                  {p.roles.length > 0 && (
                    <p className="truncate text-sm text-muted-foreground">
                      {p.roles.map((c) => roleLabel(team.roles, c, locale)).join(" · ")}
                    </p>
                  )}
                  {(blocked || p.misfit.length > 0 || !p.in_squad) && (
                    <p className="flex flex-wrap items-center gap-1 text-sm text-amber-800 dark:text-amber-300">
                      <AlertTriangle className="h-4 w-4" />
                      {[
                        blocked ? te("otherTeam", { name: p.other_team ?? "" }) : "",
                        p.misfit.includes("age") ? te("misfitAge") : "",
                        p.misfit.includes("gender") ? te("misfitGender") : "",
                        !p.in_squad ? te("leftSquad") : "",
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                  )}
                </div>
              </label>
            </li>
          );
        })}
      </ul>
      {canAct && entered && (
        <form
          className="flex flex-wrap gap-2 border-t border-border pt-3"
          onSubmit={(e) => {
            e.preventDefault();
            void addPlayer();
          }}
        >
          <label className="min-w-0 flex-1 basis-56">
            <span className="sr-only">{te("addPlayerLabel")}</span>
            <input
              className={input}
              value={newName}
              maxLength={150}
              placeholder={te("addPlayerLabel")}
              onChange={(e) => setNewName(e.target.value)}
            />
          </label>
          <button type="submit" className={btn} disabled={adding || !newName.trim()}>
            <UserPlus className="h-5 w-5" />
            {te("addPlayer")}
          </button>
        </form>
      )}
      {team.matches.length > 0 && (
        <div className="space-y-2 border-t border-border pt-3">
          <p className="text-sm font-bold">{tl("matchesTitle")}</p>
          {team.matches.map((m) => (
            <Link
              key={m.id}
              href={`/work/lineup/${m.id}`}
              className="flex min-h-12 items-center gap-2 rounded-lg border border-border px-3 hover:border-primary"
            >
              <span className="min-w-0 flex-1 truncate text-base">
                {pickField(locale, m, "round_label")} · {tl("vs", { name: sideName(m.opponent, locale) })}
              </span>
              <span className="text-sm font-semibold text-primary">{tl("open")}</span>
            </Link>
          ))}
        </div>
      )}
      {canAct && !entered && (
        <IntakeExtrasFields
          prompts={prompts}
          answers={answers}
          onAnswer={(key, value) => setAnswers((prev) => ({ ...prev, [key]: value }))}
          rulesRequired={rulesAsked}
          rulesText={pickField(locale, activity, "rules_declaration_text")}
          rulesAccepted={rulesAccepted}
          onRulesAccepted={setRulesAccepted}
        />
      )}
      {extrasError && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive">
          {extrasError}
        </p>
      )}
      {canAct && (
        <button
          type="button"
          className={cn(primary, "w-full")}
          disabled={busy || tooMany || tooFew}
          onClick={() => void submit()}
        >
          {entered ? te("saveSquad") : te("enter")}
        </button>
      )}
    </section>
  );
}
