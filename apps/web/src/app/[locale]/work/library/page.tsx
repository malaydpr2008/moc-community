"use client";

import { ArrowLeft, Download, Eye, EyeOff, Pencil, Plus, Trash2, Undo2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { btn, input, primary } from "@/components/domain/teams/team-bits";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Link } from "@/i18n/routing";
import {
  createLibraryItem,
  deleteLibraryItem,
  fetchLibrary,
  loadLibraryStarter,
  updateLibraryItem,
  type LibraryKind,
} from "@/lib/events/api";
import {
  type ActivityType,
  type Division,
  type EventTypeItem,
  type LibraryItem,
  divisionRule,
  ENTRY_KINDS,
  kindFor,
  nameClash,
  RESULT_STYLES,
} from "@/lib/library";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type Form = Record<string, string | boolean>;

const KINDS: LibraryKind[] = ["activities", "divisions", "event-types"];

function toForm(kind: LibraryKind, item: LibraryItem | null): Form {
  if (kind === "activities") {
    const a = (item ?? {}) as Partial<ActivityType>;
    const cfg = (a.template_config ?? {}) as Record<string, unknown>;
    return {
      name: a.name ?? "",
      name_hi: a.name_hi ?? "",
      icon: a.icon ?? "",
      colour: a.colour ?? "",
      template_type: String(a.template_type ?? "SETS_POINTS"),
      entry_kind: String(a.entry_kind ?? "SOLO"),
      rules_summary: a.rules_summary ?? "",
      rules_summary_hi: a.rules_summary_hi ?? "",
      unit_label: String(cfg.unit_label ?? ""),
      best_of: cfg.best_of != null ? String(cfg.best_of) : "",
      points_to_win: cfg.points_to_win != null ? String(cfg.points_to_win) : "",
      track_queen: Boolean(cfg.track_queen),
      overs_per_side: cfg.overs_per_side != null ? String(cfg.overs_per_side) : "",
      score_unit: String(cfg.score_unit ?? ""),
    };
  }
  if (kind === "divisions") {
    const d = (item ?? {}) as Partial<Division>;
    return {
      name: d.name ?? "",
      name_hi: d.name_hi ?? "",
      age_min: d.age_min != null ? String(d.age_min) : "",
      age_max: d.age_max != null ? String(d.age_max) : "",
      gender: d.gender ?? "",
    };
  }
  const e = (item ?? {}) as Partial<EventTypeItem>;
  return { name: e.name ?? "", name_hi: e.name_hi ?? "", icon: e.icon ?? "" };
}

const num = (v: string | boolean) => (v === "" ? null : Number(v));

/** What we send for a form; result style details only for the chosen style. */
function toBody(kind: LibraryKind, f: Form, item: LibraryItem | null): Record<string, unknown> {
  if (kind === "divisions") {
    return { name: f.name, name_hi: f.name_hi, age_min: num(f.age_min), age_max: num(f.age_max), gender: f.gender };
  }
  if (kind === "event-types") return { name: f.name, name_hi: f.name_hi, icon: f.icon };
  const style = String(f.template_type);
  const old = item as ActivityType | null;
  const styleChanged = !old || old.template_type !== style;
  const cfg: Record<string, unknown> = styleChanged ? {} : { ...((old?.template_config ?? {}) as object) };
  if (style === "SETS_POINTS") {
    if (f.unit_label) cfg.unit_label = f.unit_label;
    if (f.best_of) cfg.best_of = Number(f.best_of);
    if (f.points_to_win) cfg.points_to_win = Number(f.points_to_win);
    cfg.track_queen = Boolean(f.track_queen);
  } else if (style === "CRICKET_INNINGS") {
    if (f.overs_per_side) cfg.overs_per_side = Number(f.overs_per_side);
  } else if (style === "GENERIC_SCORE") {
    if (f.score_unit) cfg.score_unit = f.score_unit;
  }
  return {
    name: f.name,
    name_hi: f.name_hi,
    icon: f.icon,
    colour: f.colour,
    kind: kindFor(style),
    template_type: style,
    template_config: cfg,
    entry_kind: f.entry_kind,
    rules_summary: f.rules_summary,
    rules_summary_hi: f.rules_summary_hi,
  };
}

/** Spec 011: Admins keep the samaj's activities, groups and event types. Nothing is fixed in code. */
export default function LibraryPage() {
  const t = useTranslations("library");
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const [kind, setKind] = useState<LibraryKind>("activities");
  const [rows, setRows] = useState<Record<LibraryKind, LibraryItem[] | null>>({
    activities: null,
    divisions: null,
    "event-types": null,
  });
  const [editing, setEditing] = useState<LibraryItem | "new" | null>(null);
  const [form, setForm] = useState<Form>({});
  const [asking, setAsking] = useState<LibraryItem | null>(null);
  const [undo, setUndo] = useState<{ kind: LibraryKind; body: Record<string, unknown>; name: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const problem = useCallback(
    (code: string | null | undefined) => {
      const key = `problem.${(code ?? "").trim()}`;
      return t.has(key) ? t(key) : t("problem.other");
    },
    [t],
  );

  const load = useCallback(async (k: LibraryKind) => {
    const res = await fetchLibrary(k, true);
    if (res.ok && res.data) setRows((r) => ({ ...r, [k]: res.data }));
  }, []);

  useEffect(() => {
    if (isLoading || !session.is_global_admin) return;
    KINDS.forEach((k) => void load(k));
  }, [isLoading, session.is_global_admin, load]);

  const list = rows[kind] ?? [];
  const replace = (item: LibraryItem) =>
    setRows((r) => {
      const cur = r[kind] ?? [];
      const next = cur.some((x) => x.id === item.id) ? cur.map((x) => (x.id === item.id ? item : x)) : [...cur, item];
      return { ...r, [kind]: next };
    });

  const open = (item: LibraryItem | "new") => {
    setForm(toForm(kind, item === "new" ? null : item));
    setError(null);
    setEditing(item);
  };

  const save = async () => {
    const item = editing === "new" ? null : (editing as LibraryItem);
    if (kind === "activities" && nameClash(list as ActivityType[], String(form.name), String(form.template_type), item?.id)) {
      setError(problem("same_name"));
      return;
    }
    setBusy(true);
    setError(null);
    const body = toBody(kind, form, item);
    const res = item ? await updateLibraryItem(kind, item.id, body) : await createLibraryItem(kind, body);
    setBusy(false);
    if (res.ok && res.data) {
      replace(res.data);
      setEditing(null);
      setNotice(t("saved"));
    } else setError(problem(res.error));
  };

  const toggle = async (item: LibraryItem) => {
    const res = await updateLibraryItem(kind, item.id, { active: !item.active });
    if (res.ok && res.data) {
      replace(res.data);
      setNotice(res.data.active ? t("switchedOn", { name: pickField(locale, item, "name") }) : t("switchedOff", { name: pickField(locale, item, "name") }));
    } else setError(problem(res.error));
  };

  const remove = async () => {
    const item = asking;
    setAsking(null);
    if (!item) return;
    if (item.uses > 0) {
      await toggle(item);
      return;
    }
    const res = await deleteLibraryItem(kind, item.id);
    if (!res.ok) {
      setError(problem(res.error));
      return;
    }
    setRows((r) => ({ ...r, [kind]: (r[kind] ?? []).filter((x) => x.id !== item.id) }));
    const body = toBody(kind, toForm(kind, item), null);
    if (kind === "activities") body.template_config = (item as ActivityType).template_config;
    setUndo({ kind, body: { ...body, display_order: item.display_order, active: item.active }, name: pickField(locale, item, "name") });
    setNotice(null);
  };

  const undoDelete = async () => {
    const u = undo;
    setUndo(null);
    if (!u) return;
    const res = await createLibraryItem(u.kind, u.body);
    if (res.ok && res.data) {
      const item = res.data;
      setRows((r) => ({ ...r, [u.kind]: [...(r[u.kind] ?? []), item] }));
    } else setError(problem(res.error));
  };

  const starter = async () => {
    setBusy(true);
    const res = await loadLibraryStarter();
    setBusy(false);
    if (res.ok && res.data) {
      const n = res.data.activities + res.data.divisions + res.data.event_types;
      setNotice(n > 0 ? t("starterAdded", { count: n }) : t("starterNothing"));
      KINDS.forEach((k) => void load(k));
    } else setError(problem(res.error));
  };

  if (isLoading) return null;
  if (!session.is_global_admin) {
    return (
      <Shell back={t("back")}>
        <p className="rounded-xl border border-border bg-card p-5 text-base">{t("forbidden")}</p>
      </Shell>
    );
  }

  const set = (key: string, value: string | boolean) => setForm((f) => ({ ...f, [key]: value }));
  const style = String(form.template_type ?? "");

  return (
    <Shell back={t("back")}>
      <div>
        <h1 className="font-heading text-2xl font-bold">{t("title")}</h1>
        <p className="text-base text-muted-foreground">{t("hint")}</p>
      </div>

      <div role="tablist" className="grid grid-cols-3 gap-1 rounded-xl bg-muted p-1">
        {KINDS.map((k) => (
          <button
            key={k}
            role="tab"
            type="button"
            aria-selected={kind === k}
            onClick={() => {
              setKind(k);
              setError(null);
              setNotice(null);
            }}
            className={cn(
              "min-h-12 rounded-lg px-2 text-sm font-semibold",
              kind === k ? "bg-background shadow-sm" : "text-muted-foreground",
            )}
          >
            {t(`tab.${k}`)}
          </button>
        ))}
      </div>
      <p className="text-sm text-muted-foreground">{t(`tabHint.${kind}`)}</p>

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
      {undo && (
        <div
          role="status"
          className="flex flex-wrap items-center gap-2 rounded-lg bg-amber-100 px-3 py-2 text-base text-amber-950 dark:bg-amber-950/60 dark:text-amber-100"
        >
          <span className="flex-1">{t("deleted", { name: undo.name })}</span>
          <button type="button" className={btn} onClick={() => void undoDelete()}>
            <Undo2 className="h-4 w-4" />
            {t("undo")}
          </button>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <button type="button" className={primary} onClick={() => open("new")}>
          <Plus className="h-5 w-5" />
          {t(`add.${kind}`)}
        </button>
        <button type="button" className={btn} disabled={busy} onClick={() => void starter()}>
          <Download className="h-4 w-4" />
          {t("loadStarter")}
        </button>
      </div>

      {rows[kind] !== null && list.length === 0 && (
        <p className="rounded-xl border border-dashed border-border p-5 text-base text-muted-foreground">{t("empty")}</p>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        {list.map((item) => (
          <section
            key={item.id}
            className={cn("space-y-2 rounded-xl border border-border bg-card p-4", !item.active && "border-dashed opacity-70")}
          >
            <div className="flex items-center gap-2">
              {"icon" in item && item.icon && (
                <span aria-hidden className="text-2xl">
                  {item.icon}
                </span>
              )}
              {"colour" in item && item.colour && (
                <span aria-hidden className="h-4 w-4 rounded-full" style={{ backgroundColor: item.colour }} />
              )}
              <h2 className="flex-1 text-base font-bold">{pickField(locale, item, "name")}</h2>
              {!item.active && (
                <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                  {t("off")}
                </span>
              )}
            </div>
            <ItemFacts kind={kind} item={item} />
            <p className="text-xs text-muted-foreground">{t(`uses.${kind}`, { count: item.uses })}</p>
            <div className="grid grid-cols-3 gap-2 pt-1">
              <button type="button" className={btn} onClick={() => open(item)}>
                <Pencil className="h-4 w-4" />
                {t("edit")}
              </button>
              <button type="button" className={btn} onClick={() => void toggle(item)}>
                {item.active ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                {item.active ? t("switchOff") : t("switchOn")}
              </button>
              <button type="button" className={btn} onClick={() => setAsking(item)}>
                <Trash2 className="h-4 w-4" />
                {t("delete")}
              </button>
            </div>
          </section>
        ))}
      </div>

      <Sheet open={editing !== null} onOpenChange={(o) => !o && setEditing(null)}>
        <SheetContent className="overflow-y-auto">
          <SheetHeader>
            <SheetTitle>{editing === "new" ? t(`add.${kind}`) : t("edit")}</SheetTitle>
            <SheetDescription>{t(`tabHint.${kind}`)}</SheetDescription>
          </SheetHeader>
          <div className="space-y-3">
            <Field label={t("name")}>
              <input className={input} value={String(form.name ?? "")} onChange={(e) => set("name", e.target.value)} />
            </Field>
            <Field label={t("nameHi")}>
              <input
                className={input}
                lang="hi"
                value={String(form.name_hi ?? "")}
                onChange={(e) => set("name_hi", e.target.value)}
              />
            </Field>

            {kind !== "divisions" && (
              <Field label={t("icon")}>
                <input
                  className={input}
                  maxLength={8}
                  value={String(form.icon ?? "")}
                  onChange={(e) => set("icon", e.target.value)}
                  placeholder={t("iconHint")}
                />
              </Field>
            )}

            {kind === "activities" && (
              <>
                <Field label={t("colour")}>
                  <div className="flex items-center gap-2">
                    <input
                      type="color"
                      aria-label={t("colour")}
                      className="h-12 w-16 rounded-lg border border-border bg-background"
                      value={String(form.colour || "#64748b")}
                      onChange={(e) => set("colour", e.target.value)}
                    />
                    {form.colour && (
                      <button type="button" className={btn} onClick={() => set("colour", "")}>
                        {t("noColour")}
                      </button>
                    )}
                  </div>
                </Field>

                <fieldset className="space-y-2">
                  <legend className="text-sm font-semibold">{t("resultStyle")}</legend>
                  {RESULT_STYLES.map((s) => (
                    <label
                      key={s}
                      className={cn(
                        "flex min-h-12 cursor-pointer items-start gap-3 rounded-lg border p-3",
                        style === s ? "border-primary bg-primary/5" : "border-border",
                      )}
                    >
                      <input
                        type="radio"
                        name="style"
                        className="mt-1 h-5 w-5"
                        checked={style === s}
                        onChange={() => set("template_type", s)}
                      />
                      <span>
                        <span className="block text-base font-semibold">{t(`style.${s}`)}</span>
                        <span className="block text-sm text-muted-foreground">{t(`styleHelp.${s}`)}</span>
                      </span>
                    </label>
                  ))}
                </fieldset>

                {style === "SETS_POINTS" && (
                  <div className="grid grid-cols-3 gap-2">
                    <Field label={t("cfg.unit")}>
                      <input className={input} value={String(form.unit_label ?? "")} onChange={(e) => set("unit_label", e.target.value)} />
                    </Field>
                    <Field label={t("cfg.bestOf")}>
                      <input
                        className={input}
                        type="number"
                        inputMode="numeric"
                        min={1}
                        max={9}
                        value={String(form.best_of ?? "")}
                        onChange={(e) => set("best_of", e.target.value)}
                      />
                    </Field>
                    <Field label={t("cfg.pointsToWin")}>
                      <input
                        className={input}
                        type="number"
                        inputMode="numeric"
                        min={1}
                        max={200}
                        value={String(form.points_to_win ?? "")}
                        onChange={(e) => set("points_to_win", e.target.value)}
                      />
                    </Field>
                    <label className="col-span-3 flex min-h-12 items-center gap-3">
                      <input
                        type="checkbox"
                        className="h-5 w-5"
                        checked={Boolean(form.track_queen)}
                        onChange={(e) => set("track_queen", e.target.checked)}
                      />
                      <span className="text-sm">{t("cfg.queen")}</span>
                    </label>
                  </div>
                )}
                {style === "CRICKET_INNINGS" && (
                  <Field label={t("cfg.overs")}>
                    <input
                      className={input}
                      type="number"
                      inputMode="numeric"
                      min={1}
                      max={50}
                      value={String(form.overs_per_side ?? "")}
                      onChange={(e) => set("overs_per_side", e.target.value)}
                    />
                  </Field>
                )}
                {style === "GENERIC_SCORE" && (
                  <Field label={t("cfg.scoreUnit")}>
                    <input className={input} value={String(form.score_unit ?? "")} onChange={(e) => set("score_unit", e.target.value)} />
                  </Field>
                )}
                {style === "JUDGE_RUBRIC" && <p className="text-sm text-muted-foreground">{t("cfg.marksLater")}</p>}

                <fieldset className="space-y-2">
                  <legend className="text-sm font-semibold">{t("entryKind")}</legend>
                  <div className="grid grid-cols-3 gap-2">
                    {ENTRY_KINDS.map((k) => (
                      <button
                        key={k}
                        type="button"
                        aria-pressed={form.entry_kind === k}
                        onClick={() => set("entry_kind", k)}
                        className={cn(btn, form.entry_kind === k && "border-primary bg-primary/10")}
                      >
                        {t(`entry.${k}`)}
                      </button>
                    ))}
                  </div>
                </fieldset>

                <Field label={t("rules")}>
                  <textarea
                    className={cn(input, "min-h-24 py-2")}
                    value={String(form.rules_summary ?? "")}
                    onChange={(e) => set("rules_summary", e.target.value)}
                  />
                </Field>
                <Field label={t("rulesHi")}>
                  <textarea
                    lang="hi"
                    className={cn(input, "min-h-24 py-2")}
                    value={String(form.rules_summary_hi ?? "")}
                    onChange={(e) => set("rules_summary_hi", e.target.value)}
                  />
                </Field>
                <p className="text-sm text-muted-foreground">{t("copyNote")}</p>
              </>
            )}

            {kind === "divisions" && (
              <>
                <div className="grid grid-cols-2 gap-2">
                  <Field label={t("ageFrom")}>
                    <input
                      className={input}
                      type="number"
                      inputMode="numeric"
                      min={0}
                      max={120}
                      value={String(form.age_min ?? "")}
                      onChange={(e) => set("age_min", e.target.value)}
                    />
                  </Field>
                  <Field label={t("ageTo")}>
                    <input
                      className={input}
                      type="number"
                      inputMode="numeric"
                      min={0}
                      max={120}
                      value={String(form.age_max ?? "")}
                      onChange={(e) => set("age_max", e.target.value)}
                    />
                  </Field>
                </div>
                <p className="text-sm text-muted-foreground">{t("ageHint")}</p>
                <fieldset className="space-y-2">
                  <legend className="text-sm font-semibold">{t("gender")}</legend>
                  <div className="grid grid-cols-3 gap-2">
                    {(["", "FEMALE", "MALE"] as const).map((g) => (
                      <button
                        key={g || "any"}
                        type="button"
                        aria-pressed={form.gender === g}
                        onClick={() => set("gender", g)}
                        className={cn(btn, form.gender === g && "border-primary bg-primary/10")}
                      >
                        {t(`genderOpt.${g || "ANY"}`)}
                      </button>
                    ))}
                  </div>
                </fieldset>
              </>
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

      {asking && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <p className="text-base font-semibold">
              {asking.uses > 0
                ? t("inUseAsk", { name: pickField(locale, asking, "name") })
                : t("deleteAsk", { name: pickField(locale, asking, "name") })}
            </p>
            <div className="flex gap-2">
              {(asking.uses === 0 || asking.active) && (
                <button
                  type="button"
                  onClick={() => void remove()}
                  className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-destructive px-4 font-bold text-white"
                >
                  {asking.uses > 0 ? t("switchOff") : t("delete")}
                </button>
              )}
              <button type="button" onClick={() => setAsking(null)} className={cn(btn, "flex-1")}>
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}
    </Shell>
  );
}

function ItemFacts({ kind, item }: { kind: LibraryKind; item: LibraryItem }) {
  const t = useTranslations("library");
  const locale = useLocale();
  if (kind === "activities") {
    const a = item as ActivityType;
    return (
      <>
        <p className="text-sm">
          {t(`style.${a.template_type}`)} · {t(`entry.${a.entry_kind ?? "SOLO"}`)}
        </p>
        {pickField(locale, a, "rules_summary") && (
          <p className="line-clamp-2 text-sm text-muted-foreground">{pickField(locale, a, "rules_summary")}</p>
        )}
      </>
    );
  }
  if (kind === "divisions") {
    const r = divisionRule(item as Division);
    return (
      <p className="text-sm">
        {t(`ageRule.${r.age}`, { min: r.min ?? 0, max: r.max ?? 0 })} · {t(`genderOpt.${r.gender || "ANY"}`)}
      </p>
    );
  }
  return null;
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
        href="/work"
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {back}
      </Link>
      {children}
    </div>
  );
}
