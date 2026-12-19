"use client";

import type { BracketTemplate } from "@moc-community/api-client";
import { ArrowLeft, Copy, Eye, EyeOff, Pencil, Plus, Trash2, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Link } from "@/i18n/routing";
import {
  copyBracketTemplate,
  deleteBracketTemplate,
  fetchBracketTemplates,
  updateBracketTemplate,
  type BracketTemplateChange,
} from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const btn =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-background px-3 text-sm font-semibold hover:border-primary disabled:opacity-50";
const input =
  "min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base";

type Form = {
  name: string;
  name_hi: string;
  places: string;
  min_entries: string;
  max_entries: string;
  third_place: boolean;
  groups: string;
  advance: string;
  round_names: Array<{ en: string; hi: string }>;
};

const toForm = (tpl: BracketTemplate): Form => ({
  name: tpl.name,
  name_hi: tpl.name_hi,
  places: tpl.places ? String(tpl.places) : "",
  min_entries: String(tpl.min_entries),
  max_entries: String(tpl.max_entries),
  third_place: tpl.third_place,
  groups: String(tpl.groups || 2),
  advance: String(tpl.advance || 2),
  round_names: tpl.round_names.map((r) => ({ en: r.en, hi: r.hi })),
});

/** Spec 012 Part D: Admins copy a bracket shape and change their copy. */
export default function BracketTemplatesPage() {
  const t = useTranslations("brackets");
  const tDraw = useTranslations("draw");
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const [rows, setRows] = useState<BracketTemplate[] | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [editing, setEditing] = useState<BracketTemplate | null>(null);
  const [form, setForm] = useState<Form | null>(null);
  const [deleting, setDeleting] = useState<BracketTemplate | null>(null);

  const problem = useCallback(
    (code: string | null) => {
      const key = `problem.${(code ?? "").trim()}`;
      return t.has(key) ? t(key) : t("problem.other");
    },
    [t],
  );

  const load = useCallback(async () => {
    const res = await fetchBracketTemplates();
    if (res.status === 403) {
      setForbidden(true);
      return;
    }
    if (res.ok && res.data) setRows(res.data);
  }, []);

  useEffect(() => {
    if (!isLoading) void load();
  }, [isLoading, load]);

  const replace = (tpl: BracketTemplate) =>
    setRows((r) => {
      const list = r ?? [];
      return list.some((x) => x.id === tpl.id)
        ? list.map((x) => (x.id === tpl.id ? tpl : x))
        : [...list, tpl];
    });

  const copy = async (tpl: BracketTemplate) => {
    setBusy(true);
    setError(null);
    const res = await copyBracketTemplate(tpl.id);
    setBusy(false);
    if (res.ok && res.data) {
      replace(res.data);
      setNotice(t("copied"));
      setEditing(res.data);
      setForm(toForm(res.data));
    } else setError(problem(res.error));
  };

  const change = async (tpl: BracketTemplate, body: BracketTemplateChange) => {
    setBusy(true);
    setError(null);
    const res = await updateBracketTemplate(tpl.id, body);
    setBusy(false);
    if (res.ok && res.data) {
      replace(res.data);
      return res.data;
    }
    setError(problem(res.error));
    return null;
  };

  const save = async () => {
    if (!editing || !form) return;
    const body: BracketTemplateChange = {
      name: form.name,
      name_hi: form.name_hi,
      min_entries: Number(form.min_entries) || 2,
      max_entries: Number(form.max_entries) || 64,
      third_place: form.third_place,
      round_names: form.round_names,
    };
    if (editing.kind === "KNOCKOUT")
      body.places = form.places ? Number(form.places) : null;
    if (editing.kind === "GROUPS_KNOCKOUT") {
      body.groups = Number(form.groups);
      body.advance = Number(form.advance);
    }
    const done = await change(editing, body);
    if (done) {
      setEditing(null);
      setNotice(t("saved"));
    }
  };

  const remove = async () => {
    const tpl = deleting;
    setDeleting(null);
    if (!tpl) return;
    setBusy(true);
    const res = await deleteBracketTemplate(tpl.id);
    setBusy(false);
    if (!res.ok) {
      setError(problem(res.error));
      return;
    }
    if (res.data) {
      replace(res.data);
      setNotice(t("hiddenInstead"));
    } else {
      setRows((r) => (r ?? []).filter((x) => x.id !== tpl.id));
      setNotice(t("deleted"));
    }
  };

  const facts = (tpl: BracketTemplate) => {
    const parts = [t("entriesRange", { low: tpl.min_entries, high: tpl.max_entries })];
    if (tpl.kind === "KNOCKOUT")
      parts.push(tpl.places ? t("placesN", { n: tpl.places }) : t("placesAny"));
    if (tpl.kind === "GROUPS_KNOCKOUT")
      parts.push(t("groupsShape", { groups: tpl.groups, advance: tpl.advance }));
    if (tpl.third_place) parts.push(tDraw("withThird"));
    return parts.join(" · ");
  };

  const setF = (patch: Partial<Form>) => setForm((f) => (f ? { ...f, ...patch } : f));

  if (forbidden || (!isLoading && !session.is_global_admin)) {
    return (
      <Shell back={t("back")}>
        <p className="rounded-xl border border-border bg-card p-5 text-base">{t("forbidden")}</p>
      </Shell>
    );
  }

  return (
    <Shell back={t("back")}>
      <div>
        <h1 className="font-heading text-2xl font-bold">{t("title")}</h1>
        <p className="text-base text-muted-foreground">{t("hint")}</p>
      </div>
      {error && (
        <p
          role="alert"
          className="rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive"
        >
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

      <div className="grid gap-3 sm:grid-cols-2">
        {(rows ?? []).map((tpl) => (
          <section
            key={tpl.id}
            className={cn(
              "space-y-2 rounded-xl border border-border bg-card p-4",
              !tpl.active && "border-dashed opacity-70",
            )}
          >
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="flex-1 text-base font-bold">{pickField(locale, tpl, "name")}</h2>
              {tpl.is_starter && (
                <span className="rounded-full bg-muted px-2.5 py-0.5 text-xs font-semibold">
                  {t("starter")}
                </span>
              )}
              {!tpl.active && (
                <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                  {t("hidden")}
                </span>
              )}
            </div>
            <p className="text-sm text-muted-foreground">{t(`kind.${tpl.kind}`)}</p>
            <p className="text-sm">{facts(tpl)}</p>
            {tpl.kind !== "LEAGUE" && tpl.round_names.length > 0 && (
              <p className="text-sm text-muted-foreground">
                {tpl.round_names
                  .map((r) => (locale === "hi" && r.hi ? r.hi : r.en || r.hi))
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            )}
            {tpl.in_use > 0 && (
              <p className="text-xs text-muted-foreground">{t("inUse", { count: tpl.in_use })}</p>
            )}
            <div className="flex flex-wrap gap-2 pt-1">
              <button type="button" className={btn} disabled={busy} onClick={() => void copy(tpl)}>
                <Copy className="h-4 w-4" />
                {t("copy")}
              </button>
              {!tpl.is_starter && (
                <>
                  <button
                    type="button"
                    className={btn}
                    disabled={busy}
                    onClick={() => {
                      setEditing(tpl);
                      setForm(toForm(tpl));
                    }}
                  >
                    <Pencil className="h-4 w-4" />
                    {t("change")}
                  </button>
                  <button
                    type="button"
                    className={btn}
                    disabled={busy}
                    onClick={() => void change(tpl, { active: !tpl.active })}
                  >
                    {tpl.active ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    {tpl.active ? t("hide") : t("show")}
                  </button>
                  <button
                    type="button"
                    className={cn(btn, "text-destructive")}
                    disabled={busy}
                    onClick={() => setDeleting(tpl)}
                  >
                    <Trash2 className="h-4 w-4" />
                    {t("delete")}
                  </button>
                </>
              )}
            </div>
          </section>
        ))}
      </div>

      <Sheet open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <SheetContent className="gap-3 overflow-y-auto" onOpenAutoFocus={(e) => e.preventDefault()}>
          <SheetHeader>
            <SheetTitle>{t("editTitle")}</SheetTitle>
            <SheetDescription>{editing ? t(`kind.${editing.kind}`) : ""}</SheetDescription>
          </SheetHeader>
          {editing && form && (
            <div className="space-y-3 px-1 pb-4">
              <Field label={t("nameEn")}>
                <input className={input} value={form.name} onChange={(e) => setF({ name: e.target.value })} />
              </Field>
              <Field label={t("nameHi")}>
                <input
                  className={input}
                  lang="hi"
                  value={form.name_hi}
                  onChange={(e) => setF({ name_hi: e.target.value })}
                />
              </Field>
              {editing.kind === "KNOCKOUT" && (
                <Field label={t("places")}>
                  <select className={input} value={form.places} onChange={(e) => setF({ places: e.target.value })}>
                    <option value="">{t("placesAny")}</option>
                    {[4, 8, 16, 32, 64].map((n) => (
                      <option key={n} value={String(n)}>
                        {t("placesN", { n })}
                      </option>
                    ))}
                  </select>
                </Field>
              )}
              {editing.kind === "GROUPS_KNOCKOUT" && (
                <div className="grid grid-cols-2 gap-2">
                  <Field label={t("groups")}>
                    <select className={input} value={form.groups} onChange={(e) => setF({ groups: e.target.value })}>
                      {[2, 4, 8].map((n) => (
                        <option key={n} value={String(n)}>
                          {n}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label={t("advance")}>
                    <select className={input} value={form.advance} onChange={(e) => setF({ advance: e.target.value })}>
                      {[1, 2, 4].map((n) => (
                        <option key={n} value={String(n)}>
                          {n}
                        </option>
                      ))}
                    </select>
                  </Field>
                </div>
              )}
              <div className="grid grid-cols-2 gap-2">
                <Field label={t("minEntries")}>
                  <input
                    className={input}
                    type="number"
                    inputMode="numeric"
                    min={2}
                    max={64}
                    value={form.min_entries}
                    onChange={(e) => setF({ min_entries: e.target.value })}
                  />
                </Field>
                <Field label={t("maxEntries")}>
                  <input
                    className={input}
                    type="number"
                    inputMode="numeric"
                    min={2}
                    max={64}
                    value={form.max_entries}
                    onChange={(e) => setF({ max_entries: e.target.value })}
                  />
                </Field>
              </div>
              <p className="text-xs text-muted-foreground">{t("rangeHint")}</p>
              {editing.kind !== "LEAGUE" && (
                <label className="flex min-h-12 items-center gap-3 rounded-lg border border-border px-3">
                  <input
                    type="checkbox"
                    className="h-5 w-5"
                    checked={form.third_place}
                    onChange={(e) => setF({ third_place: e.target.checked })}
                  />
                  <span className="text-base">{t("thirdPlace")}</span>
                </label>
              )}
              {editing.kind !== "LEAGUE" && (
                <div className="space-y-2">
                  <p className="text-sm font-bold">{t("roundNames")}</p>
                  <p className="text-xs text-muted-foreground">{t("roundNamesHint")}</p>
                  {form.round_names.map((r, i) => (
                    <div key={i} className="space-y-1.5 rounded-lg border border-border p-2">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold uppercase text-muted-foreground">
                          {i === 0 ? t("roundFinal") : t("roundBefore", { n: i })}
                        </span>
                        <button
                          type="button"
                          aria-label={t("removeRound")}
                          className="inline-flex h-10 w-10 items-center justify-center rounded-lg hover:bg-muted"
                          onClick={() =>
                            setF({ round_names: form.round_names.filter((_, j) => j !== i) })
                          }
                        >
                          <X className="h-4 w-4" />
                        </button>
                      </div>
                      <div className="grid grid-cols-2 gap-2">
                        <input
                          className={input}
                          placeholder="English"
                          aria-label={`${t("roundEn")} ${i + 1}`}
                          value={r.en}
                          onChange={(e) =>
                            setF({
                              round_names: form.round_names.map((x, j) =>
                                j === i ? { ...x, en: e.target.value } : x,
                              ),
                            })
                          }
                        />
                        <input
                          className={input}
                          lang="hi"
                          placeholder="हिन्दी"
                          aria-label={`${t("roundHi")} ${i + 1}`}
                          value={r.hi}
                          onChange={(e) =>
                            setF({
                              round_names: form.round_names.map((x, j) =>
                                j === i ? { ...x, hi: e.target.value } : x,
                              ),
                            })
                          }
                        />
                      </div>
                    </div>
                  ))}
                  {form.round_names.length < 6 && (
                    <button
                      type="button"
                      className={btn}
                      onClick={() => setF({ round_names: [...form.round_names, { en: "", hi: "" }] })}
                    >
                      <Plus className="h-4 w-4" />
                      {t("addRound")}
                    </button>
                  )}
                </div>
              )}
              {error && (
                <p role="alert" className="text-sm font-semibold text-destructive">
                  {error}
                </p>
              )}
              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void save()}
                  className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-primary px-4 font-bold text-primary-foreground disabled:opacity-50"
                >
                  {t("save")}
                </button>
                <button type="button" className={cn(btn, "flex-1")} onClick={() => setEditing(null)}>
                  {t("cancel")}
                </button>
              </div>
            </div>
          )}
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
              {deleting.in_use > 0
                ? t("confirmHide", { name: pickField(locale, deleting, "name") })
                : t("confirmDelete", { name: pickField(locale, deleting, "name") })}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void remove()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-destructive px-4 font-bold text-white"
              >
                {deleting.in_use > 0 ? t("hide") : t("delete")}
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
