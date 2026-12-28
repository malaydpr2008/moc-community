"use client";

import type { EntryTeam, TeamEntryState, TeamGame } from "@moc-community/api-client";
import { AlertTriangle, ArrowLeft, ChevronDown, Link2, Plus, Search, UserPlus } from "lucide-react";
import { useParams, useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { IntakeExtrasFields } from "@/components/domain/events/intake-extras-fields";
import { RegistrationClosed } from "@/components/domain/events/registration-closed";
import { Face, PersonPicker } from "@/components/domain/teams/person-picker";
import { LoadingBox } from "@/components/ui/loading-box";
import { btn, input, primary, TeamBadge } from "@/components/domain/teams/team-bits";
import { Link, useRouter } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import {
  addEntryPlayer,
  addEntryPlayers,
  addTeamsByName,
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
import { entryPick, giveRole, holderOf, nameLines, roleLabel } from "@/lib/teams";
import { cn } from "@/lib/utils";

/** Spec 017 Part B: enter a lasting team into a group; its squad is copied and can be trimmed. */
export default function TeamEntryPage() {
  const t = useTranslations("teams");
  const te = useTranslations("teams.entry");
  const params = useParams<{ categoryId: string }>();
  const categoryId = String(params?.categoryId ?? "");
  /** One team, opened from its own line in the list. */
  const entry = useSearchParams().get("entry") ?? "";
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

  const teamCard = (team: EntryTeam) =>
    state && (
      <TeamCard
        key={team.id}
        team={team}
        startOpen={team.registration_id === entry}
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
    );
  const one = entry ? state?.teams.find((x) => x.registration_id === entry) : undefined;
  const here = `/work/teams/enter/${categoryId}`;
  const enteredTeams = (state?.teams ?? []).filter((x) => x.registration_id);
  const otherTeams = (state?.teams ?? []).filter((x) => !x.registration_id);
  const withoutPlayers = enteredTeams.filter((x) => !x.players.some((p) => p.in_entry)).length;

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
  // Nothing of the whole group shows first and then jumps away.
  if (entry && !state && !error) return <LoadingBox className="h-40 rounded-xl bg-muted" />;

  return (
    <div className="mx-auto max-w-3xl space-y-4 pb-8">
      <button
        type="button"
        onClick={() => router.back()}
        className="inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("back")}
      </button>
      <div>
        <h1 className="font-heading text-2xl font-bold">{te(one ? "oneTitle" : "title")}</h1>
        <p className="text-base text-muted-foreground">{te(one ? "oneHint" : "hint")}</p>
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

      {one && (
        <>
          {teamCard(one)}
          <Link href={here} onClick={() => setNotice(null)} className={cn(btn, "w-full")}>
            {te("allTeams")}
          </Link>
        </>
      )}

      {!one && state?.runs_event && (
        <AddByName
          categoryId={categoryId}
          askPlaying={state.needs_playing}
          onDone={(next, text) => {
            setState(next);
            setNotice(text);
            setError(null);
          }}
        />
      )}

      {!one && state?.runs_event && (
        <details className="group rounded-xl border border-border bg-card">
          <summary className="flex min-h-14 cursor-pointer items-center justify-between gap-2 px-4 text-lg font-bold">
            {te("limitsTitle")}
            <ChevronDown aria-hidden className="h-5 w-5 shrink-0 transition-transform group-open:rotate-180" />
          </summary>
          <div className="space-y-3 border-t border-border p-4">
          <p className="text-base text-muted-foreground">{te("limitsHint")}</p>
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
          </div>
        </details>
      )}

      {!one && unlinked > 0 && (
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

      {state && !state.runs_event && state.teams.length === 0 && (
        <section className="space-y-3 rounded-xl border border-dashed border-border p-5">
          <p className="text-base">{te("noTeams")}</p>
          <Link href="/work/teams" className={primary}>
            <Plus className="h-5 w-5" />
            {t("newTeam")}
          </Link>
        </section>
      )}
      {!one && enteredTeams.length > 0 && (
        <section className="space-y-2">
          <h2 className="text-lg font-bold">{te("enteredTitle", { count: enteredTeams.length })}</h2>
          {withoutPlayers > 0 && (
            <p className="text-base text-muted-foreground">{te("withoutPlayers", { count: withoutPlayers })}</p>
          )}
          {enteredTeams.map(teamCard)}
        </section>
      )}
      {!one && otherTeams.length > 0 &&
        (state?.runs_event ? (
          <details className="group rounded-xl border border-border bg-card">
            <summary className="flex min-h-14 cursor-pointer items-center justify-between gap-2 px-4 text-lg font-bold">
              {te("otherTeams", { count: otherTeams.length })}
              <ChevronDown aria-hidden className="h-5 w-5 shrink-0 transition-transform group-open:rotate-180" />
            </summary>
            <div className="space-y-2 border-t border-border p-3">{otherTeams.map(teamCard)}</div>
          </details>
        ) : (
          otherTeams.map(teamCard)
        ))}
    </div>
  );
}

/** Spec 065: enter teams that have only a name so far, one below the other. */
function AddByName({
  categoryId,
  askPlaying,
  onDone,
}: {
  categoryId: string;
  askPlaying: boolean;
  onDone: (state: TeamEntryState, text: string) => void;
}) {
  const t = useTranslations("teams");
  const te = useTranslations("teams.entry");
  const [text, setText] = useState("");
  const [playing, setPlaying] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const names = nameLines(text);

  const save = async () => {
    if (names.length === 0 || busy) return;
    if (askPlaying && !Number(playing)) {
      setError(te("problem.playing_needed"));
      return;
    }
    setBusy(true);
    setError(null);
    const res = await orOffline(addTeamsByName(categoryId, names, askPlaying ? Number(playing) : null));
    setBusy(false);
    if (res.ok && res.data) {
      const { added, skipped, state } = res.data;
      setText("");
      onDone(
        state,
        [te("teamsAdded", { count: added }), skipped.length > 0 ? te("teamsSkipped", { names: skipped.join(", ") }) : ""]
          .filter(Boolean)
          .join(" "),
      );
      return;
    }
    // What was typed stays in the box.
    const key = `problem.${res.error ?? ""}`;
    setError(te.has(key) ? te(key) : te("problem.other"));
  };

  return (
    <form
      className="space-y-3 rounded-xl border border-border bg-card p-4"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <h2 className="text-lg font-bold">{te("byNameTitle")}</h2>
      <label className="block space-y-1">
        <span className="block pb-1 text-base text-muted-foreground">{te("byNameHint")}</span>
        <textarea
          className={cn(input, "py-2")}
          rows={4}
          value={text}
          placeholder={te("byNamePlaceholder")}
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      {askPlaying && (
        <label className="block space-y-1">
          <span className="block text-base font-semibold">{te("howManyPlay")}</span>
          <span className="block pb-1 text-base text-muted-foreground">{te("howManyPlayHint")}</span>
          <input
            className={cn(input, "max-w-32")}
            type="number"
            inputMode="numeric"
            min={1}
            max={60}
            value={playing}
            onChange={(e) => setPlaying(e.target.value)}
          />
        </label>
      )}
      {error && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive">
          {error}
        </p>
      )}
      <button type="submit" className={cn(primary, "w-full")} disabled={busy || names.length === 0}>
        <Plus className="h-5 w-5" />
        {names.length > 0 ? te("addTeams", { count: names.length }) : t("add")}
      </button>
    </form>
  );
}

function TeamCard({
  team,
  startOpen,
  categoryId,
  canAct,
  activity,
  onDone,
  onError,
}: {
  team: EntryTeam;
  startOpen: boolean;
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
  const [finding, setFinding] = useState(false);
  const inEntry = team.players.filter((p) => p.in_entry);
  // An entered team is one line until it is opened.
  const [open, setOpen] = useState(!team.registration_id || startOpen);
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
  // Spec 065: staff fill an entered team little by little, so too few does not stop them.
  const forming = entered && activity.runs_event;
  const tooFew = !forming && (Boolean(min && picked.size < min) || picked.size === 0);
  const changed = picked.size !== inEntry.length || inEntry.some((p) => !picked.has(p.member_id));

  const problem = (code: string | null) => {
    const key = `problem.${(code ?? "").trim()}`;
    if (code === "squad_too_big") return te("problem.squad_too_big", { n: max ?? 0 });
    if (code === "squad_too_small") return te("problem.squad_too_small", { n: min ?? 1 });
    return te.has(key) ? te(key) : t.has(key) ? t(key) : te("problem.other");
  };

  const typed = nameLines(newName);
  const add = async (request: ReturnType<typeof addEntryPlayer>, text: string, clear?: () => void) => {
    setAdding(true);
    setExtrasError(null);
    const res = await orOffline(request);
    setAdding(false);
    if (res.ok && res.data) {
      clear?.();
      onDone(res.data, text);
    } else setExtrasError(problem(res.error));
  };
  const addNames = (names: string[], clear?: () => void) => {
    if (names.length === 0 || !team.registration_id) return;
    void add(
      addEntryPlayers(team.registration_id, names),
      names.length === 1 ? te("playerAdded", { name: names[0] }) : te("playersAdded", { team: team.name }),
      clear,
    );
  };

  /** Captain and the like: saved at once, together with the ticks. */
  const setHolder = async (code: string, memberId: string) => {
    if (!team.registration_id) return;
    const chosen = team.players.filter((p) => picked.has(p.member_id));
    setBusy(true);
    setExtrasError(null);
    const res = await orOffline(setEntrySquad(team.registration_id, giveRole(chosen, code, memberId)));
    setBusy(false);
    if (res.ok && res.data) onDone(res.data, te("squadSaved"));
    else setExtrasError(problem(res.error));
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

  /** Opened from the line of one team, the names are what somebody came for: they stand first. */
  const addBox = canAct && entered && (
    <div className={cn("space-y-3", !startOpen && "border-t border-border pt-3")}>
      <form
        className="space-y-2"
        onSubmit={(e) => {
          e.preventDefault();
          addNames(typed, () => setNewName(""));
        }}
      >
        <label className="block space-y-1">
          <span className="block pb-1 text-base font-semibold">{te("addPlayersLabel")}</span>
          <textarea
            className={cn(input, "py-2")}
            rows={3}
            value={newName}
            placeholder={te("addPlayersPlaceholder")}
            onChange={(e) => setNewName(e.target.value)}
          />
        </label>
        <button type="submit" className={cn(startOpen ? primary : btn, "w-full")} disabled={adding || typed.length === 0}>
          <UserPlus className="h-5 w-5" />
          {typed.length > 1 ? te("addPlayers", { count: typed.length }) : te("addPlayer")}
        </button>
      </form>
      <button type="button" className={cn(btn, "w-full")} aria-expanded={finding} onClick={() => setFinding((v) => !v)}>
        <Search className="h-5 w-5" />
        {te("findOnSite")}
      </button>
      {finding && (
        <PersonPicker
          teamId={team.id}
          busy={adding}
          actionLabel={t("add")}
          hideInSquad
          onPick={(p) =>
            void add(
              addEntryPlayer(team.registration_id as string, { member_id: p.id }),
              te("playerAdded", { name: p.full_name }),
            )
          }
        />
      )}
    </div>
  );

  const captainRole = team.roles.find((r) => r.one && r.code);
  const captain = captainRole?.code ? holderOf(inEntry, captainRole.code) : undefined;

  if (entered && !open) {
    return (
      <button
        type="button"
        aria-expanded={false}
        onClick={() => setOpen(true)}
        className="flex min-h-14 w-full items-center gap-3 rounded-xl border border-border bg-card p-3 text-left hover:border-primary"
      >
        <TeamBadge name={team.name} colour={team.colour} logo={team.logo_url} />
        <span className="min-w-0 flex-1">
          <span className="block break-words text-base font-bold">{pickField(locale, team, "name")}</span>
          <span className={cn("block text-base", inEntry.length ? "text-muted-foreground" : "font-semibold text-amber-800 dark:text-amber-300")}>
            {t("players", { count: inEntry.length })}
            {captain && captainRole?.code ? ` · ${roleLabel(team.roles, captainRole.code, locale)}: ${captain.full_name}` : ""}
          </span>
        </span>
        <ChevronDown aria-hidden className="h-5 w-5 shrink-0" />
      </button>
    );
  }

  return (
    <section className="space-y-3 rounded-xl border border-border bg-card p-4">
      <div className="flex items-center gap-3">
        <TeamBadge name={team.name} colour={team.colour} logo={team.logo_url} />
        <div className="min-w-0 flex-1">
          <h3 className="break-words text-lg font-bold">{pickField(locale, team, "name")}</h3>
          <p className="text-sm text-muted-foreground">
            {locale === "hi" && team.game_name_hi ? team.game_name_hi : team.game_name}
          </p>
        </div>
        {entered && !startOpen && (
          <button type="button" aria-expanded className={cn(btn, "w-12 shrink-0 px-0")} aria-label={t("close")} onClick={() => setOpen(false)}>
            <ChevronDown aria-hidden className="h-5 w-5 rotate-180" />
          </button>
        )}
      </div>
      <p className={cn("text-base font-semibold", (tooMany || tooFew) && "text-destructive")}>
        {max ? te("countOfMax", { count: picked.size, max }) : te("count", { count: picked.size })}
        {team.limits.playing ? ` · ${te("playingN", { n: team.limits.playing })}` : ""}
        {forming && min && picked.size < min ? ` · ${te("problem.squad_too_small", { n: min })}` : ""}
      </p>
      {startOpen && addBox}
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
      {canAct && entered && inEntry.length > 0 && (
        <div className="grid gap-2 sm:grid-cols-2">
          {team.roles
            .filter((r) => r.one && r.code)
            .map((r) => (
              <label key={r.code} className="block space-y-1">
                <span className="text-base font-semibold">{roleLabel(team.roles, r.code ?? "", locale)}</span>
                <select
                  className={input}
                  disabled={busy}
                  value={holderOf(inEntry, r.code ?? "")?.member_id ?? ""}
                  onChange={(e) => void setHolder(r.code ?? "", e.target.value)}
                >
                  <option value="">{te("nobodyYet")}</option>
                  {team.players
                    .filter((p) => picked.has(p.member_id))
                    .map((p) => (
                      <option key={p.member_id} value={p.member_id}>
                        {p.full_name}
                      </option>
                    ))}
                </select>
              </label>
            ))}
        </div>
      )}
      {!startOpen && addBox}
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
      {canAct && (!entered || changed) && (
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
