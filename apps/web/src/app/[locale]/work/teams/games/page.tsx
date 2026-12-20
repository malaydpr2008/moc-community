"use client";

import type { TeamGame } from "@moc-community/api-client";
import { ArrowLeft, Eye, Pencil, Plus, Trash2, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { btn, input, primary } from "@/components/domain/teams/team-bits";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Link } from "@/i18n/routing";
import {
  createTeamGame,
  deleteTeamGame,
  fetchTeamGames,
  updateTeamGame,
  type TeamGameChange,
  type TeamRoleInput,
} from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { roleLabel } from "@/lib/teams";
import { cn } from "@/lib/utils";

type Form = { name: string; name_hi: string; playing: string; squad_max: string; roles: TeamRoleInput[] };

const blank: Form = { name: "", name_hi: "", playing: "11", squad_max: "15", roles: [] };
const toForm = (g: TeamGame): Form => ({
  name: g.name,
  name_hi: g.name_hi,
  playing: String(g.playing),
  squad_max: String(g.squad_max),
  roles: g.roles.map((r) => ({ code: r.code, en: r.en, hi: r.hi, one: Boolean(r.one) })),
});

/** Spec 017: Admins keep the list of team games and the roles inside a team. */
export default function TeamGamesPage() {
  const t = useTranslations("teams");
  const tg = useTranslations("teams.games");
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const [rows, setRows] = useState<TeamGame[] | null>(null);
  const [editing, setEditing] = useState<TeamGame | "new" | null>(null);
  const [form, setForm] = useState<Form>(blank);
  const [deleting, setDeleting] = useState<TeamGame | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const problem = useCallback(
    (code: string | null) => {
      const key = `problem.${(code ?? "").trim()}`;
      return t.has(key) ? t(key) : t("problem.other");
    },
    [t],
  );

  useEffect(() => {
    if (isLoading || !session.is_global_admin) return;
    void fetchTeamGames().then((res) => {
      if (res.ok && res.data) setRows(res.data);
    });
  }, [isLoading, session.is_global_admin]);

  const replace = (g: TeamGame) =>
    setRows((r) => {
      const list = r ?? [];
      return list.some((x) => x.id === g.id) ? list.map((x) => (x.id === g.id ? g : x)) : [...list, g];
    });

  const save = async () => {
    const body: TeamGameChange = {
      name: form.name,
      name_hi: form.name_hi,
      playing: Number(form.playing) || 1,
      squad_max: Number(form.squad_max) || 1,
      roles: form.roles,
    };
    setBusy(true);
    setError(null);
    const res = editing === "new" ? await createTeamGame(body) : await updateTeamGame((editing as TeamGame).id, body);
    setBusy(false);
    if (res.ok && res.data) {
      replace(res.data);
      setEditing(null);
      setNotice(t("saved"));
    } else setError(problem(res.error));
  };

  const show = async (g: TeamGame) => {
    const res = await updateTeamGame(g.id, { active: true });
    if (res.ok && res.data) replace(res.data);
  };

  const remove = async () => {
    const g = deleting;
    setDeleting(null);
    if (!g) return;
    const res = await deleteTeamGame(g.id);
    if (!res.ok) {
      setError(problem(res.error));
      return;
    }
    if (res.data) {
      replace(res.data);
      setNotice(tg("hiddenInstead"));
    } else {
      setRows((r) => (r ?? []).filter((x) => x.id !== g.id));
      setNotice(tg("deleted"));
    }
  };

  const setRole = (i: number, patch: Partial<TeamRoleInput>) =>
    setForm((f) => ({ ...f, roles: f.roles.map((r, j) => (j === i ? { ...r, ...patch } : r)) }));

  if (isLoading) return null;
  if (!session.is_global_admin) {
    return (
      <Shell back={t("allTeams")}>
        <p className="rounded-xl border border-border bg-card p-5 text-base">{tg("forbidden")}</p>
      </Shell>
    );
  }

  return (
    <Shell back={t("allTeams")}>
      <div>
        <h1 className="font-heading text-2xl font-bold">{tg("title")}</h1>
        <p className="text-base text-muted-foreground">{tg("hint")}</p>
      </div>
      {error && !editing && (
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
      <button
        type="button"
        className={primary}
        onClick={() => {
          setForm(blank);
          setError(null);
          setEditing("new");
        }}
      >
        <Plus className="h-5 w-5" />
        {tg("newGame")}
      </button>
      <div className="grid gap-3 sm:grid-cols-2">
        {(rows ?? []).map((g) => (
          <section
            key={g.id}
            className={cn("space-y-2 rounded-xl border border-border bg-card p-4", !g.active && "border-dashed opacity-70")}
          >
            <div className="flex items-center gap-2">
              <h2 className="flex-1 text-base font-bold">{pickField(locale, g, "name")}</h2>
              {!g.active && (
                <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                  {tg("hidden")}
                </span>
              )}
            </div>
            <p className="text-sm">{tg("facts", { playing: g.playing, max: g.squad_max })}</p>
            {g.roles.length > 0 && (
              <p className="text-sm text-muted-foreground">
                {g.roles.map((r) => roleLabel(g.roles, r.code ?? "", locale)).join(" · ")}
              </p>
            )}
            <p className="text-xs text-muted-foreground">{tg("teamsN", { count: g.teams })}</p>
            <div className="flex flex-wrap gap-2 pt-1">
              <button
                type="button"
                className={btn}
                onClick={() => {
                  setForm(toForm(g));
                  setError(null);
                  setEditing(g);
                }}
              >
                <Pencil className="h-4 w-4" />
                {tg("edit")}
              </button>
              {g.active ? (
                <button type="button" className={btn} onClick={() => setDeleting(g)}>
                  <Trash2 className="h-4 w-4" />
                  {g.teams > 0 ? tg("hide") : tg("delete")}
                </button>
              ) : (
                <button type="button" className={btn} onClick={() => void show(g)}>
                  <Eye className="h-4 w-4" />
                  {tg("show")}
                </button>
              )}
            </div>
          </section>
        ))}
      </div>

      <Sheet open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <SheetContent className="overflow-y-auto">
          <SheetHeader>
            <SheetTitle>{editing === "new" ? tg("newGame") : tg("edit")}</SheetTitle>
            <SheetDescription>{tg("hint")}</SheetDescription>
          </SheetHeader>
          <div className="space-y-3">
            <Field label={tg("name")}>
              <input className={input} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </Field>
            <Field label={tg("nameHi")}>
              <input
                className={input}
                lang="hi"
                value={form.name_hi}
                onChange={(e) => setForm({ ...form, name_hi: e.target.value })}
              />
            </Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label={tg("playing")}>
                <input
                  className={input}
                  type="number"
                  inputMode="numeric"
                  min={1}
                  max={50}
                  value={form.playing}
                  onChange={(e) => setForm({ ...form, playing: e.target.value })}
                />
              </Field>
              <Field label={tg("squadMax")}>
                <input
                  className={input}
                  type="number"
                  inputMode="numeric"
                  min={1}
                  max={60}
                  value={form.squad_max}
                  onChange={(e) => setForm({ ...form, squad_max: e.target.value })}
                />
              </Field>
            </div>
            <p className="text-sm font-bold">{tg("roles")}</p>
            {form.roles.map((r, i) => (
              <div key={i} className="space-y-2 rounded-lg border border-border p-2">
                <div className="grid grid-cols-[1fr_1fr_auto] gap-2">
                  <input
                    className={input}
                    placeholder="English"
                    aria-label={`${tg("roleEn")} ${i + 1}`}
                    value={r.en}
                    onChange={(e) => setRole(i, { en: e.target.value })}
                  />
                  <input
                    className={input}
                    lang="hi"
                    placeholder="हिन्दी"
                    aria-label={`${tg("roleHi")} ${i + 1}`}
                    value={r.hi}
                    onChange={(e) => setRole(i, { hi: e.target.value })}
                  />
                  <button
                    type="button"
                    aria-label={tg("removeRole")}
                    className="inline-flex h-12 w-12 items-center justify-center rounded-lg hover:bg-muted"
                    onClick={() => setForm({ ...form, roles: form.roles.filter((_, j) => j !== i) })}
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
                <label className="flex min-h-11 items-center gap-3 px-1">
                  <input
                    type="checkbox"
                    className="h-5 w-5"
                    checked={Boolean(r.one)}
                    onChange={(e) => setRole(i, { one: e.target.checked })}
                  />
                  <span className="text-sm">{tg("one")}</span>
                </label>
              </div>
            ))}
            {form.roles.length < 12 && (
              <button
                type="button"
                className={btn}
                onClick={() => setForm({ ...form, roles: [...form.roles, { en: "", hi: "", one: false }] })}
              >
                <Plus className="h-4 w-4" />
                {tg("addRole")}
              </button>
            )}
            {error && (
              <p role="alert" className="text-sm font-semibold text-destructive">
                {error}
              </p>
            )}
            <div className="flex gap-2 pt-2">
              <button type="button" className={cn(primary, "flex-1")} disabled={busy} onClick={() => void save()}>
                {t("save")}
              </button>
              <button type="button" className={cn(btn, "flex-1")} onClick={() => setEditing(null)}>
                {t("cancel")}
              </button>
            </div>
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
              {deleting.teams > 0
                ? tg("hideAsk", { name: pickField(locale, deleting, "name") })
                : tg("deleteAsk", { name: pickField(locale, deleting, "name") })}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void remove()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-destructive px-4 font-bold text-white"
              >
                {deleting.teams > 0 ? tg("hide") : tg("delete")}
              </button>
              <button type="button" onClick={() => setDeleting(null)} className={cn(btn, "flex-1")}>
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
