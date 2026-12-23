"use client";

import type { LastingTeam, SquadPlayer, TeamPerson } from "@moc-community/api-client";
import { ArrowLeft, Eye, EyeOff, ImagePlus, Trash2, UserMinus, UserPlus, X } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { Face, PersonPicker } from "@/components/domain/teams/person-picker";
import { btn, input, primary, TeamBadge } from "@/components/domain/teams/team-bits";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Link, useRouter } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import {
  addTeamPlayer,
  bringBackTeamPlayer,
  deleteTeam,
  fetchTeam,
  removeTeamPlayer,
  setTeamManager,
  setTeamPlayerRoles,
  updateTeam,
  uploadTeamLogo,
  type TeamChange,
} from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { roleLabel, squadOrder, toggleRole } from "@/lib/teams";
import { cn } from "@/lib/utils";

type Details = { name: string; name_hi: string; short_name: string; colour: string; area: string };

const toDetails = (team: LastingTeam): Details => ({
  name: team.name,
  name_hi: team.name_hi,
  short_name: team.short_name,
  colour: team.colour || "#1d4ed8",
  area: team.area,
});

type Notice = { text: string; undo?: SquadPlayer };

/** Spec 017: one team: details, logo, manager, and the squad with team roles. */
export default function TeamPage() {
  const t = useTranslations("teams");
  const tp = useTranslations("teams.page");
  const locale = useLocale();
  const params = useParams<{ teamId: string }>();
  const teamId = String(params?.teamId ?? "");
  const { session, isLoading } = useAuth();
  const [team, setTeam] = useState<LastingTeam | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [details, setDetails] = useState<Details | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [adding, setAdding] = useState(false);
  const [choosingManager, setChoosingManager] = useState(false);
  const router = useRouter();
  const [deleting, setDeleting] = useState(false);
  const [removing, setRemoving] = useState<SquadPlayer | null>(null);
  const logoInput = useRef<HTMLInputElement>(null);

  const problem = useCallback(
    (code: string | null) => {
      const key = `problem.${(code ?? "").trim()}`;
      return t.has(key) ? t(key) : t("problem.other");
    },
    [t],
  );

  useEffect(() => {
    if (isLoading || !session.authenticated || !teamId) return;
    void fetchTeam(teamId).then((res) => {
      if (res.status === 403) setForbidden(true);
      if (res.ok && res.data) {
        setTeam(res.data);
        setDetails(toDetails(res.data));
      }
    });
  }, [isLoading, session.authenticated, teamId]);

  /** Run a change; on success keep the new team and return true. */
  const run = async (call: () => ReturnType<typeof fetchTeam>, onError?: (code: string | null) => string) => {
    setBusy(true);
    setError(null);
    const res = await call();
    setBusy(false);
    if (res.ok && res.data) {
      setTeam(res.data);
      return res.data;
    }
    setError(onError ? onError(res.error) : problem(res.error));
    return null;
  };

  const players = useMemo(
    () => (team ? squadOrder(team.players, team.game.roles) : []),
    [team],
  );

  if (isLoading || !session.authenticated) return null;
  if (forbidden) {
    return (
      <Shell back={t("allTeams")}>
        <p className="rounded-xl border border-border bg-card p-5 text-base">{t("forbidden")}</p>
      </Shell>
    );
  }
  if (!team || !details) return <Shell back={t("allTeams")}>{null}</Shell>;

  const roles = team.game.roles;
  const setD = (patch: Partial<Details>) => setDetails((d) => (d ? { ...d, ...patch } : d));

  const saveDetails = async () => {
    const body: TeamChange = { ...details };
    const done = await run(() => updateTeam(team.id, body));
    if (done) {
      setDetails(toDetails(done));
      setNotice({ text: t("saved") });
    }
  };

  const add = async (who: { member_id?: string; name?: string }, label: string) => {
    const done = await run(
      () => addTeamPlayer(team.id, who),
      (code) => (code === "already_in" ? t("alreadyIn", { name: label }) : problem(code)),
    );
    if (done) setNotice({ text: t("added", { name: label }) });
  };

  const remove = async () => {
    const p = removing;
    setRemoving(null);
    if (!p) return;
    const done = await run(() => removeTeamPlayer(team.id, p.id));
    if (done) setNotice({ text: t("removed", { name: p.full_name }), undo: p });
  };

  const deleteForGood = async () => {
    setDeleting(false);
    setBusy(true);
    setError(null);
    const res = await orOffline(deleteTeam(team.id));
    setBusy(false);
    if (res.ok) {
      router.replace("/work/teams");
      return;
    }
    setError(
      res.error === "team_entered"
        ? t("teamEntered", { where: String(res.errorBody?.value ?? "") })
        : problem(res.error),
    );
    window.scrollTo({ top: 0 });
  };

  const undo = async (p: SquadPlayer) => {
    const done = await run(() => bringBackTeamPlayer(team.id, p.id));
    if (done) setNotice({ text: t("broughtBack", { name: p.full_name }) });
  };

  const pickManager = async (person: TeamPerson | null) => {
    setChoosingManager(false);
    const done = await run(() => setTeamManager(team.id, person?.id ?? null));
    if (done)
      setNotice({
        text: person ? t("managerSet", { name: person.full_name }) : t("managerCleared"),
      });
  };

  const onLogo = async (file: File | undefined) => {
    if (!file) return;
    const done = await run(() => uploadTeamLogo(team.id, file));
    if (done) setNotice({ text: t("logoSaved") });
  };

  return (
    <Shell back={t("allTeams")}>
      <div className="flex items-center gap-3">
        <TeamBadge name={team.name} colour={team.colour} logo={team.logo_url} size="lg" />
        <div className="min-w-0">
          <h1 className="font-heading text-2xl font-bold">{pickField(locale, team, "name")}</h1>
          <p className="text-base text-muted-foreground">
            {pickField(locale, team.game, "name")} · {t("players", { count: team.players.length })}
          </p>
          {team.active && (
            <Link href={`/teams/${team.slug}`} className="inline-flex min-h-11 items-center text-sm font-semibold text-primary hover:underline">
              {tp("publicPage")}
            </Link>
          )}
        </div>
      </div>
      {!team.active && (
        <p className="rounded-lg bg-amber-100 px-3 py-2 text-base font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
          {t("hiddenNote")}
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive">
          {error}
        </p>
      )}
      {notice && (
        <div
          role="status"
          className="flex flex-wrap items-center gap-2 rounded-lg bg-emerald-100 px-3 py-2 text-base text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
        >
          <span className="flex-1">{notice.text}</span>
          {notice.undo && (
            <button
              type="button"
              className="min-h-11 rounded-lg px-3 font-bold underline"
              disabled={busy}
              onClick={() => notice.undo && void undo(notice.undo)}
            >
              {t("undo")}
            </button>
          )}
        </div>
      )}

      {/* Squad first: it is what the manager does most. */}
      <section className="space-y-3 rounded-xl border border-border bg-card p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="flex-1 text-lg font-bold">{t("squad")}</h2>
          <button type="button" className={primary} onClick={() => setAdding(true)}>
            <UserPlus className="h-5 w-5" />
            {t("addPlayer")}
          </button>
        </div>
        {roles.length > 0 && <p className="text-sm text-muted-foreground">{t("squadHint")}</p>}
        {players.length === 0 && <p className="text-base text-muted-foreground">{t("emptySquad")}</p>}
        <ul className="space-y-2">
          {players.map((p) => (
            <li key={p.id} className="space-y-2 rounded-lg border border-border p-3">
              <div className="flex items-center gap-3">
                <Face name={p.full_name} url={p.avatar_url} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-base font-semibold">{p.full_name}</p>
                  {p.is_card && <p className="text-xs text-muted-foreground">{t("card")}</p>}
                </div>
                <button
                  type="button"
                  aria-label={`${t("remove")}: ${p.full_name}`}
                  className="inline-flex h-12 w-12 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted hover:text-destructive"
                  disabled={busy}
                  onClick={() => setRemoving(p)}
                >
                  <UserMinus className="h-5 w-5" />
                </button>
              </div>
              {roles.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {roles.map((r) => {
                    const code = r.code ?? "";
                    const on = p.roles.includes(code);
                    return (
                      <button
                        key={code}
                        type="button"
                        aria-pressed={on}
                        disabled={busy}
                        onClick={() => void run(() => setTeamPlayerRoles(team.id, p.id, toggleRole(p.roles, code)))}
                        className={cn(
                          "min-h-11 rounded-full border px-3 text-sm font-semibold",
                          on
                            ? "border-primary bg-primary text-primary-foreground"
                            : "border-border bg-background text-muted-foreground hover:border-primary",
                        )}
                      >
                        {roleLabel(roles, code, locale)}
                      </button>
                    );
                  })}
                </div>
              )}
            </li>
          ))}
        </ul>
      </section>

      {team.former.length > 0 && (
        <section className="space-y-3 rounded-xl border border-border bg-card p-4">
          <h2 className="text-lg font-bold">{tp("formerTitle")}</h2>
          <ul className="space-y-2">
            {team.former.map((p) => (
              <li key={p.id} className="flex min-h-14 items-center gap-3 rounded-lg border border-border p-2">
                <Face name={p.full_name} url={p.avatar_url} />
                <span className="min-w-0 flex-1 truncate text-base">{p.full_name}</span>
                <button type="button" className={btn} disabled={busy} onClick={() => void undo(p)}>
                  {tp("bringBack")}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="space-y-3 rounded-xl border border-border bg-card p-4">
        <h2 className="text-lg font-bold">{t("manager")}</h2>
        <p className="text-sm text-muted-foreground">{t("managerHint")}</p>
        {team.manager ? (
          <div className="flex items-center gap-3">
            <Face name={team.manager.full_name} url={team.manager.avatar_url} />
            <p className="flex-1 text-base font-semibold">{team.manager.full_name}</p>
          </div>
        ) : (
          <p className="text-base">{t("noManager")}</p>
        )}
        {team.is_staff && (
          <div className="flex flex-wrap gap-2">
            <button type="button" className={btn} disabled={busy} onClick={() => setChoosingManager(true)}>
              {team.manager ? t("changeManager") : t("chooseManager")}
            </button>
            {team.manager && (
              <button type="button" className={btn} disabled={busy} onClick={() => void pickManager(null)}>
                <X className="h-4 w-4" />
                {t("removeManager")}
              </button>
            )}
          </div>
        )}
      </section>

      <section className="space-y-3 rounded-xl border border-border bg-card p-4">
        <h2 className="text-lg font-bold">{t("details")}</h2>
        <Field label={t("name")}>
          <input className={input} value={details.name} onChange={(e) => setD({ name: e.target.value })} />
        </Field>
        <Field label={t("nameHi")}>
          <input
            className={input}
            lang="hi"
            value={details.name_hi}
            onChange={(e) => setD({ name_hi: e.target.value })}
          />
        </Field>
        <div className="grid grid-cols-[1fr_auto] gap-2">
          <Field label={t("shortName")}>
            <input
              className={input}
              maxLength={12}
              value={details.short_name}
              onChange={(e) => setD({ short_name: e.target.value })}
            />
          </Field>
          <Field label={t("colour")}>
            <input
              type="color"
              className="h-12 w-16 cursor-pointer rounded-lg border border-border bg-background p-1"
              value={details.colour}
              onChange={(e) => setD({ colour: e.target.value })}
            />
          </Field>
        </div>
        <p className="text-xs text-muted-foreground">{t("shortHint")}</p>
        <Field label={t("area")}>
          <input className={input} value={details.area} onChange={(e) => setD({ area: e.target.value })} />
        </Field>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={primary} disabled={busy} onClick={() => void saveDetails()}>
            {t("save")}
          </button>
          <button type="button" className={btn} disabled={busy} onClick={() => logoInput.current?.click()}>
            <ImagePlus className="h-4 w-4" />
            {team.logo_url ? t("changeLogo") : t("uploadLogo")}
          </button>
          <input
            ref={logoInput}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="hidden"
            onChange={(e) => void onLogo(e.target.files?.[0])}
          />
          {team.is_staff && (
            <button
              type="button"
              className={btn}
              disabled={busy}
              onClick={() => void run(() => updateTeam(team.id, { active: !team.active }))}
            >
              {team.active ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              {team.active ? t("hideTeam") : t("showTeam")}
            </button>
          )}
          {team.is_staff && (
            <button
              type="button"
              className={cn(btn, "text-destructive")}
              disabled={busy}
              onClick={() => setDeleting(true)}
            >
              <Trash2 className="h-4 w-4" />
              {t("deleteTeam")}
            </button>
          )}
        </div>
      </section>

      <Sheet open={adding} onOpenChange={setAdding}>
        <SheetContent className="overflow-y-auto">
          <SheetHeader>
            <SheetTitle>{t("addPlayer")}</SheetTitle>
            <SheetDescription>{pickField(locale, team, "name")}</SheetDescription>
          </SheetHeader>
          <div className="space-y-3">
            <PersonPicker
              teamId={team.id}
              busy={busy}
              actionLabel={t("add")}
              onPick={(p) => void add({ member_id: p.id }, p.full_name)}
              onNew={(name) => void add({ name }, name)}
            />
            {notice && !notice.undo && <p className="text-sm font-semibold text-emerald-700">{notice.text}</p>}
            {error && <p className="text-sm font-semibold text-destructive">{error}</p>}
            <button type="button" className={cn(btn, "w-full")} onClick={() => setAdding(false)}>
              {t("close")}
            </button>
          </div>
        </SheetContent>
      </Sheet>

      <Sheet open={choosingManager} onOpenChange={setChoosingManager}>
        <SheetContent className="overflow-y-auto">
          <SheetHeader>
            <SheetTitle>{t("chooseManager")}</SheetTitle>
            <SheetDescription>{t("managerHint")}</SheetDescription>
          </SheetHeader>
          <div className="space-y-3">
            <PersonPicker
              teamId={team.id}
              busy={busy}
              actionLabel={t("choose")}
              onPick={(p) => void pickManager(p)}
            />
          </div>
        </SheetContent>
      </Sheet>

      {deleting && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <p className="text-base font-semibold">
              {t("deleteAsk", { name: pickField(locale, team, "name") })}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void deleteForGood()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-destructive px-4 font-bold text-white"
              >
                {t("deleteYes")}
              </button>
              <button type="button" onClick={() => setDeleting(false)} className={cn(btn, "flex-1")}>
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}

      {removing && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <p className="text-base font-semibold">{t("removeAsk", { name: removing.full_name })}</p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void remove()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-destructive px-4 font-bold text-white"
              >
                {t("remove")}
              </button>
              <button type="button" onClick={() => setRemoving(null)} className={cn(btn, "flex-1")}>
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}
    </Shell>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1">
      <span className="text-sm font-semibold">{label}</span>
      {children}
    </label>
  );
}

function Shell({ back, children }: { back: string; children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-3xl space-y-4 pb-8">
      <Link
        href="/work/teams"
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {back}
      </Link>
      {children}
    </div>
  );
}
