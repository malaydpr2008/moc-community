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
  fetchCategoryModules,
  fetchLibrary,
  loadLibraryStarter,
  updateLibraryItem,
  type LibraryKind,
} from "@/lib/events/api";
import {
  type ActivityType,
  type CategoryModuleDimension,
  type CategoryModuleItem,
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

type TabKey = "activities" | "formats" | "groups" | "age-tiers" | "event-types";

const TABS: TabKey[] = ["activities", "formats", "groups", "age-tiers", "event-types"];

function tabDimension(tab: TabKey): CategoryModuleDimension | null {
  if (tab === "formats") return "FORMAT";
  if (tab === "groups") return "GROUP";
  if (tab === "age-tiers") return "AGE_TIER";
  return null;
}

function apiKindFor(tab: TabKey): LibraryKind {
  if (tab === "activities" || tab === "event-types") return tab;
  return "category-modules";
}

function toForm(tab: TabKey, item: LibraryItem | null): Form {
  if (tab === "activities") {
    const a = (item ?? {}) as Partial<ActivityType>;
    const cfg = (a.template_config ?? {}) as Record<string, unknown>;
    return {
      name: a.name ?? "",
      name_hi: a.name_hi ?? "",
      icon: a.icon ?? "",
      colour: a.colour ?? "",
      template_type: String(a.template_type ?? "SETS_POINTS"),
      entry_kind: String(a.entry_kind ?? "SOLO"),
      kind: String(a.kind ?? "GAME"),
      rules_summary: a.rules_summary ?? "",
      rules_summary_hi: a.rules_summary_hi ?? "",
      unit_label: String(cfg.unit_label ?? ""),
      best_of: cfg.best_of != null ? String(cfg.best_of) : "",
      points_to_win: cfg.points_to_win != null ? String(cfg.points_to_win) : "",
      track_queen: Boolean(cfg.track_queen),
      last_set_points: cfg.last_set_points != null ? String(cfg.last_set_points) : "",
      rally_scoring: Boolean(cfg.rally_scoring),
      overs_per_side: cfg.overs_per_side != null ? String(cfg.overs_per_side) : "",
      score_unit: String(cfg.score_unit ?? ""),
    };
  }
  const dim = tabDimension(tab);
  if (dim) {
    const m = (item ?? {}) as Partial<CategoryModuleItem>;
    return {
      name: m.name ?? "",
      name_hi: m.name_hi ?? "",
      entry_type: m.entry_type ?? "SOLO",
      gender: m.gender ?? "",
      youth_name: m.youth_name ?? "",
      youth_name_hi: m.youth_name_hi ?? "",
      doubles_name: m.doubles_name ?? "",
      doubles_name_hi: m.doubles_name_hi ?? "",
      age_min: m.age_min != null ? String(m.age_min) : "",
      age_max: m.age_max != null ? String(m.age_max) : "",
      is_default_neutral: Boolean(m.is_default_neutral),
    };
  }
  const e = (item ?? {}) as Partial<EventTypeItem>;
  return { name: e.name ?? "", name_hi: e.name_hi ?? "", icon: e.icon ?? "" };
}

const num = (v: string | boolean) => (v === "" ? null : Number(v));

function toBody(tab: TabKey, f: Form, item: LibraryItem | null): Record<string, unknown> {
  const dim = tabDimension(tab);
  if (dim) {
    return {
      dimension: dim,
      name: f.name,
      name_hi: f.name_hi,
      ...(dim === "FORMAT" ? { entry_type: String(f.entry_type || "SOLO") } : {}),
      ...(dim === "GROUP"
        ? {
            gender: String(f.gender || ""),
            youth_name: String(f.youth_name ?? "").trim(),
            youth_name_hi: String(f.youth_name_hi ?? "").trim(),
            doubles_name: String(f.doubles_name ?? "").trim(),
            doubles_name_hi: String(f.doubles_name_hi ?? "").trim(),
          }
        : {}),
      ...(dim === "AGE_TIER"
        ? {
            age_min: num(f.age_min),
            age_max: num(f.age_max),
            is_default_neutral: Boolean(f.is_default_neutral),
          }
        : {}),
    };
  }
  if (tab === "event-types") return { name: f.name, name_hi: f.name_hi, icon: f.icon };
  const style = String(f.template_type);
  const old = item as ActivityType | null;
  const styleChanged = !old || old.template_type !== style;
  const cfg: Record<string, unknown> = styleChanged ? {} : { ...((old?.template_config ?? {}) as object) };
  if (style === "SETS_POINTS") {
    if (f.unit_label) cfg.unit_label = f.unit_label;
    if (f.best_of) cfg.best_of = Number(f.best_of);
    if (f.points_to_win) cfg.points_to_win = Number(f.points_to_win);
    cfg.track_queen = Boolean(f.track_queen);
    cfg.last_set_points = f.last_set_points ? Number(f.last_set_points) : null;
    cfg.rally_scoring = Boolean(f.rally_scoring);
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
    kind: String(f.kind || kindFor(style)),
    template_type: style,
    template_config: cfg,
    entry_kind: f.entry_kind,
    rules_summary: f.rules_summary,
    rules_summary_hi: f.rules_summary_hi,
  };
}

/** Spec 011 & Spec 022 US1: Admins keep games, Play formats, Groups, Age tiers, and Event types. */
export default function LibraryPage() {
  const t = useTranslations("library");
  const tGames = useTranslations("gamesSetup");
  const tRally = useTranslations("rally.settings");
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const [tab, setTab] = useState<TabKey>("activities");
  const [rows, setRows] = useState<Record<TabKey, LibraryItem[] | null>>({
    activities: null,
    formats: null,
    groups: null,
    "age-tiers": null,
    "event-types": null,
  });
  const [editing, setEditing] = useState<LibraryItem | "new" | null>(null);
  const [form, setForm] = useState<Form>({});
  const [asking, setAsking] = useState<LibraryItem | null>(null);
  const [undo, setUndo] = useState<{ tab: TabKey; body: Record<string, unknown>; name: string } | null>(null);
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

  const loadTab = useCallback(async (target: TabKey) => {
    const dim = tabDimension(target);
    if (dim) {
      const res = await fetchCategoryModules(dim, true);
      if (res.ok && res.data) setRows((r) => ({ ...r, [target]: res.data }));
      return;
    }
    const res = await fetchLibrary(apiKindFor(target), true);
    if (res.ok && res.data) setRows((r) => ({ ...r, [target]: res.data }));
  }, []);

  useEffect(() => {
    if (isLoading || !session.is_global_admin) return;
    TABS.forEach((k) => void loadTab(k));
  }, [isLoading, session.is_global_admin, loadTab]);

  const list = rows[tab] ?? [];
  const replace = (target: TabKey, item: LibraryItem) =>
    setRows((r) => {
      const cur = r[target] ?? [];
      const next = cur.some((x) => x.id === item.id) ? cur.map((x) => (x.id === item.id ? item : x)) : [...cur, item];
      return { ...r, [target]: next };
    });

  const open = (item: LibraryItem | "new") => {
    setForm(toForm(tab, item === "new" ? null : item));
    setError(null);
    setEditing(item);
  };

  const save = async () => {
    const item = editing === "new" ? null : (editing as LibraryItem);
    if (tab === "activities" && nameClash(list as ActivityType[], String(form.name), String(form.template_type), item?.id)) {
      setError(problem("same_name"));
      return;
    }
    setBusy(true);
    setError(null);
    const kind = apiKindFor(tab);
    const body = toBody(tab, form, item);
    const res = item ? await updateLibraryItem(kind, item.id, body) : await createLibraryItem(kind, body);
    setBusy(false);
    if (res.ok && res.data) {
      replace(tab, res.data);
      setEditing(null);
      setNotice(t("saved"));
    } else setError(problem(res.error));
  };

  const toggle = async (item: LibraryItem) => {
    const res = await updateLibraryItem(apiKindFor(tab), item.id, { active: !item.active });
    if (res.ok && res.data) {
      replace(tab, res.data);
      setNotice(
        res.data.active
          ? t("switchedOn", { name: pickField(locale, item, "name") })
          : t("switchedOff", { name: pickField(locale, item, "name") }),
      );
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
    const res = await deleteLibraryItem(apiKindFor(tab), item.id);
    if (!res.ok) {
      setError(problem(res.error));
      return;
    }
    setRows((r) => ({ ...r, [tab]: (r[tab] ?? []).filter((x) => x.id !== item.id) }));
    const body = toBody(tab, toForm(tab, item), null);
    if (tab === "activities") body.template_config = (item as ActivityType).template_config;
    setUndo({
      tab,
      body: { ...body, display_order: item.display_order, active: item.active },
      name: pickField(locale, item, "name"),
    });
    setNotice(null);
  };

  const undoDelete = async () => {
    const u = undo;
    setUndo(null);
    if (!u) return;
    const res = await createLibraryItem(apiKindFor(u.tab), u.body);
    if (res.ok && res.data) {
      replace(u.tab, res.data);
    } else setError(problem(res.error));
  };

  const starter = async () => {
    setBusy(true);
    const res = await loadLibraryStarter();
    setBusy(false);
    if (res.ok && res.data) {
      const n =
        res.data.activities +
        res.data.divisions +
        res.data.event_types +
        (res.data.category_modules ?? 0);
      setNotice(n > 0 ? t("starterAdded", { count: n }) : t("starterNothing"));
      TABS.forEach((k) => void loadTab(k));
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
  const dim = tabDimension(tab);

  return (
    <Shell back={t("back")}>
      <div>
        <h1 className="font-heading text-2xl font-bold">{t("title")}</h1>
        <p className="text-base text-muted-foreground">{t("hint")}</p>
      </div>

      <div role="tablist" className="grid grid-cols-2 gap-1 rounded-xl bg-muted p-1 sm:grid-cols-5">
        {TABS.map((k) => (
          <button
            key={k}
            role="tab"
            type="button"
            aria-selected={tab === k}
            onClick={() => {
              setTab(k);
              setError(null);
              setNotice(null);
            }}
            className={cn(
              "min-h-12 rounded-lg px-2 text-sm font-semibold",
              tab === k ? "bg-background shadow-sm" : "text-muted-foreground",
            )}
          >
            {t(`tab.${k}`)}
          </button>
        ))}
      </div>
      <p className="text-base text-muted-foreground">{t(`tabHint.${tab}`)}</p>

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
          {t(`add.${tab}`)}
        </button>
        <button type="button" className={btn} disabled={busy} onClick={() => void starter()}>
          <Download className="h-4 w-4" />
          {t("loadStarter")}
        </button>
      </div>

      {rows[tab] !== null && list.length === 0 && (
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
            <ItemFacts tab={tab} item={item} />
            <p className="text-base text-muted-foreground">{t(`uses.${tab}`, { count: item.uses })}</p>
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
            <SheetTitle>{editing === "new" ? t(`add.${tab}`) : t("edit")}</SheetTitle>
            <SheetDescription>{t(`tabHint.${tab}`)}</SheetDescription>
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

            {!dim && (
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

            {tab === "activities" && (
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
                        onChange={() =>
                          setForm((f) => ({
                            ...f,
                            template_type: s,
                            // A fun game stays one whatever way its result is kept.
                            kind: f.kind === "FUN" ? "FUN" : kindFor(s),
                          }))
                        }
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
                    <label className="col-span-3 flex min-h-12 items-center gap-3">
                      <input
                        type="checkbox"
                        className="h-5 w-5"
                        checked={Boolean(form.rally_scoring)}
                        onChange={(e) => set("rally_scoring", e.target.checked)}
                      />
                      <span className="text-base">{tRally("on")}</span>
                    </label>
                    <div className="col-span-3">
                      <Field label={tRally("last")}>
                        <input
                          className={input}
                          type="number"
                          inputMode="numeric"
                          min={1}
                          max={200}
                          value={String(form.last_set_points ?? "")}
                          onChange={(e) => set("last_set_points", e.target.value)}
                        />
                      </Field>
                    </div>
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

                <Field label={t("gameKind")}>
                  <select
                    className={input}
                    value={String(form.kind ?? "GAME")}
                    onChange={(e) => set("kind", e.target.value)}
                  >
                    {(["GAME", "FUN", "CULTURAL", "OTHER"] as const).map((k) => (
                      <option key={k} value={k}>
                        {tGames(`kinds.${k}`)}
                      </option>
                    ))}
                  </select>
                </Field>
                {form.kind === "FUN" && (
                  <p className="text-base text-muted-foreground">{tGames("funHint")}</p>
                )}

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

            {dim === "FORMAT" && (
              <fieldset className="space-y-2">
                <legend className="text-sm font-semibold">{t("entryKind")}</legend>
                <div className="grid grid-cols-3 gap-2">
                  {ENTRY_KINDS.map((k) => (
                    <button
                      key={k}
                      type="button"
                      aria-pressed={form.entry_type === k}
                      onClick={() => set("entry_type", k)}
                      className={cn(btn, form.entry_type === k && "border-primary bg-primary/10")}
                    >
                      {t(`entry.${k}`)}
                    </button>
                  ))}
                </div>
              </fieldset>
            )}

            {dim === "GROUP" && (
              <>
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

                <div className="space-y-3 rounded-xl border border-border bg-muted/30 p-3">
                  <p className="text-base text-muted-foreground">{t("groupOverrideHint")}</p>

                  <div className="space-y-2">
                    <p className="text-base font-semibold">{t("youthNameLabel")}</p>
                    <p className="text-base text-muted-foreground">{t("youthNameHint")}</p>
                    <div className="grid gap-2 sm:grid-cols-2">
                      <Field label={t("youthNameEn")}>
                        <input
                          className={input}
                          maxLength={120}
                          value={String(form.youth_name ?? "")}
                          onChange={(e) => set("youth_name", e.target.value)}
                        />
                      </Field>
                      <Field label={t("youthNameHi")}>
                        <input
                          className={input}
                          lang="hi"
                          maxLength={120}
                          value={String(form.youth_name_hi ?? "")}
                          onChange={(e) => set("youth_name_hi", e.target.value)}
                        />
                      </Field>
                    </div>
                  </div>

                  <div className="space-y-2">
                    <p className="text-base font-semibold">{t("doublesNameLabel")}</p>
                    <p className="text-base text-muted-foreground">{t("doublesNameHint")}</p>
                    <div className="grid gap-2 sm:grid-cols-2">
                      <Field label={t("doublesNameEn")}>
                        <input
                          className={input}
                          maxLength={120}
                          value={String(form.doubles_name ?? "")}
                          onChange={(e) => set("doubles_name", e.target.value)}
                        />
                      </Field>
                      <Field label={t("doublesNameHi")}>
                        <input
                          className={input}
                          lang="hi"
                          maxLength={120}
                          value={String(form.doubles_name_hi ?? "")}
                          onChange={(e) => set("doubles_name_hi", e.target.value)}
                        />
                      </Field>
                    </div>
                  </div>

                  {(() => {
                    const preview = groupOverrideSummary(
                      locale,
                      {
                        youth_name: String(form.youth_name ?? ""),
                        youth_name_hi: String(form.youth_name_hi ?? ""),
                        doubles_name: String(form.doubles_name ?? ""),
                        doubles_name_hi: String(form.doubles_name_hi ?? ""),
                      },
                      t,
                    );
                    return preview ? (
                      <p
                        role="status"
                        className="rounded-lg border border-border bg-background px-3 py-2 text-base font-semibold text-foreground"
                      >
                        {preview}
                      </p>
                    ) : null;
                  })()}
                </div>
              </>
            )}

            {dim === "AGE_TIER" && (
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
                <p className="text-base text-muted-foreground">{t("ageHint")}</p>
                <label className="flex min-h-12 items-center gap-3">
                  <input
                    type="checkbox"
                    className="h-5 w-5"
                    checked={Boolean(form.is_default_neutral)}
                    onChange={(e) => set("is_default_neutral", e.target.checked)}
                  />
                  <span className="text-base">{t("neutralHint")}</span>
                </label>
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

function ItemFacts({ tab, item }: { tab: TabKey; item: LibraryItem }) {
  const t = useTranslations("library");
  const locale = useLocale();
  if (tab === "activities") {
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
  const dim = tabDimension(tab);
  if (dim === "FORMAT") {
    const m = item as CategoryModuleItem;
    return <p className="text-sm">{t(`entry.${m.entry_type || "SOLO"}`)}</p>;
  }
  if (dim === "GROUP") {
    const m = item as CategoryModuleItem;
    const preview = groupOverrideSummary(locale, m, t);
    return (
      <div className="space-y-0.5">
        <p className="text-base">{t(`genderOpt.${m.gender || "ANY"}`)}</p>
        {preview && <p className="text-base text-muted-foreground">{preview}</p>}
      </div>
    );
  }
  if (dim === "AGE_TIER") {
    const m = item as CategoryModuleItem;
    const r = divisionRule({ age_min: m.age_min, age_max: m.age_max, gender: "" });
    return <p className="text-sm">{t(`ageRule.${r.age}`, { min: r.min ?? 0, max: r.max ?? 0 })}</p>;
  }
  return null;
}

function groupOverrideSummary(
  locale: string,
  m: Pick<CategoryModuleItem, "youth_name" | "youth_name_hi" | "doubles_name" | "doubles_name_hi">,
  t: (key: string, values?: Record<string, string>) => string,
): string | null {
  const youthEn = (m.youth_name ?? "").trim();
  const youthHi = (m.youth_name_hi ?? "").trim();
  const doublesEn = (m.doubles_name ?? "").trim();
  const doublesHi = (m.doubles_name_hi ?? "").trim();
  const youthDisplay = locale === "hi" ? youthHi || youthEn : youthEn || youthHi;
  const doublesDisplay = locale === "hi" ? doublesHi || doublesEn : doublesEn || doublesHi;
  const parts: string[] = [];
  if (youthDisplay) parts.push(t("groupOverridePreviewYouth", { name: youthDisplay }));
  if (doublesDisplay) parts.push(t("groupOverridePreviewDoubles", { name: doublesDisplay }));
  return parts.length > 0 ? parts.join(" · ") : null;
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1">
      <span className="text-base font-semibold">{label}</span>
      {children}
    </label>
  );
}

function Shell({ back, children }: { back: string; children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-3xl space-y-4 pb-8">
      <Link
        href="/work"
        className="inline-flex min-h-12 items-center gap-1.5 text-base font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {back}
      </Link>
      {children}
    </div>
  );
}
