"use client";

import { Check, Layers, Plus, RotateCcw, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useMemo, useState } from "react";

import { generateCombinations } from "@/lib/category-modules";
import { combineModuleCategories, fetchCategoryModules } from "@/lib/events/api";
import type { CategoryModuleItem } from "@/lib/library";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const EMPTY_NAMES: ReadonlySet<string> = new Set();

export interface ExistingCategorySummary {
  id: string;
  name: string;
  name_hi?: string;
  registrations_count: number;
}

const EMPTY_EXISTING_MAP: ReadonlyMap<string, ExistingCategorySummary> = new Map();

/**
 * Spec 022 US1 & Spec 025: combine reusable Play format × Group × Age tier building blocks
 * into a game's participant lists in one step (plain wording, inline rename, ≥ 48 px targets).
 */
export function CategoryCombiner({
  moduleId,
  gameName,
  existingSignatures,
  existingBySignature = EMPTY_EXISTING_MAP,
  existingNames = EMPTY_NAMES,
  existingNamesHi = EMPTY_NAMES,
  fallbackEntryType = "SOLO",
  onCreated,
  onRequestRemoveExisting,
}: {
  moduleId: string;
  gameName: string;
  existingSignatures: ReadonlySet<string>;
  existingBySignature?: ReadonlyMap<string, ExistingCategorySummary>;
  existingNames?: ReadonlySet<string>;
  existingNamesHi?: ReadonlySet<string>;
  fallbackEntryType?: string;
  onCreated: () => void | Promise<void>;
  onRequestRemoveExisting?: (cat: ExistingCategorySummary) => void;
}) {
  const t = useTranslations("listBuilder");
  const tLib = useTranslations("library");
  const locale = useLocale();

  const [modules, setModules] = useState<CategoryModuleItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedFormats, setSelectedFormats] = useState<Set<string>>(new Set());
  const [selectedGroups, setSelectedGroups] = useState<Set<string>>(new Set());
  const [selectedAges, setSelectedAges] = useState<Set<string>>(new Set());
  const [uncheckedKeys, setUncheckedKeys] = useState<Set<string>>(new Set());
  const [nameOverrides, setNameOverrides] = useState<Record<string, { name?: string; nameHi?: string }>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void fetchCategoryModules().then((res) => {
      if (!active) return;
      if (res.ok && res.data) {
        setModules(res.data);
        const neutralAge = res.data.find((m) => m.dimension === "AGE_TIER" && m.is_default_neutral);
        if (neutralAge) setSelectedAges(new Set([neutralAge.id]));
      }
      setLoading(false);
    });
    return () => {
      active = false;
    };
  }, []);

  const formats = useMemo(() => modules.filter((m) => m.dimension === "FORMAT"), [modules]);
  const groups = useMemo(() => modules.filter((m) => m.dimension === "GROUP"), [modules]);
  const ageTiers = useMemo(() => modules.filter((m) => m.dimension === "AGE_TIER"), [modules]);

  const normalizedExistingNames = useMemo(() => {
    const out = new Set<string>();
    for (const raw of existingNames) {
      const clean = raw.trim().toLowerCase();
      if (clean) out.add(clean);
    }
    return out;
  }, [existingNames]);

  const normalizedExistingNamesHi = useMemo(() => {
    const out = new Set<string>();
    for (const raw of existingNamesHi) {
      const clean = raw.trim().toLowerCase();
      if (clean) out.add(clean);
    }
    return out;
  }, [existingNamesHi]);

  const toggle = (setter: React.Dispatch<React.SetStateAction<Set<string>>>, id: string) => {
    setError(null);
    setMessage(null);
    setter((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const previews = useMemo(
    () =>
      generateCombinations({
        formats: formats.filter((m) => selectedFormats.has(m.id)),
        groups: groups.filter((m) => selectedGroups.has(m.id)),
        ageTiers: ageTiers.filter((m) => selectedAges.has(m.id)),
        existingSignatures,
        fallbackEntryType,
      }),
    [formats, groups, ageTiers, selectedFormats, selectedGroups, selectedAges, existingSignatures, fallbackEntryType],
  );

  const enrichedPreviews = useMemo(
    () =>
      previews.map((p) => {
        const override = nameOverrides[p.key];
        const rawName = override?.name ?? "";
        const rawNameHi = override?.nameHi ?? "";
        const effectiveName = (rawName.trim() || p.name).slice(0, 120);
        const effectiveNameHi = (rawNameHi.trim() || p.nameHi).slice(0, 120);
        return {
          ...p,
          rawName,
          rawNameHi,
          effectiveName,
          effectiveNameHi,
          isOverridden: rawName.length > 0 || rawNameHi.length > 0,
        };
      }),
    [previews, nameOverrides],
  );

  const toCreate = useMemo(
    () => enrichedPreviews.filter((p) => !p.alreadyExists && !uncheckedKeys.has(p.key)),
    [enrichedPreviews, uncheckedKeys],
  );

  const duplicateByKey = useMemo(() => {
    const enCounts = new Map<string, number>();
    const hiCounts = new Map<string, number>();
    for (const item of toCreate) {
      const enKey = item.effectiveName.trim().toLowerCase();
      if (enKey) enCounts.set(enKey, (enCounts.get(enKey) ?? 0) + 1);
      const hiKey = item.effectiveNameHi.trim().toLowerCase();
      if (hiKey) hiCounts.set(hiKey, (hiCounts.get(hiKey) ?? 0) + 1);
    }
    const map = new Map<
      string,
      {
        en?: { kind: "existing" | "preview"; name: string };
        hi?: { kind: "existing" | "preview"; name: string };
      }
    >();
    for (const item of toCreate) {
      const enTrimmed = item.effectiveName.trim();
      const enKey = enTrimmed.toLowerCase();
      const hiTrimmed = item.effectiveNameHi.trim();
      const hiKey = hiTrimmed.toLowerCase();
      const entry: {
        en?: { kind: "existing" | "preview"; name: string };
        hi?: { kind: "existing" | "preview"; name: string };
      } = {};
      if (enKey && normalizedExistingNames.has(enKey)) {
        entry.en = { kind: "existing", name: enTrimmed };
      } else if (enKey && (enCounts.get(enKey) ?? 0) > 1) {
        entry.en = { kind: "preview", name: enTrimmed };
      }
      if (hiKey && normalizedExistingNamesHi.has(hiKey)) {
        entry.hi = { kind: "existing", name: hiTrimmed };
      } else if (hiKey && (hiCounts.get(hiKey) ?? 0) > 1) {
        entry.hi = { kind: "preview", name: hiTrimmed };
      }
      if (entry.en || entry.hi) map.set(item.key, entry);
    }
    return map;
  }, [toCreate, normalizedExistingNames, normalizedExistingNamesHi]);

  const hasDuplicateError = duplicateByKey.size > 0;

  const togglePreview = (key: string) => {
    setError(null);
    setMessage(null);
    setUncheckedKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const updateNameOverride = (key: string, field: "name" | "nameHi", value: string) => {
    setError(null);
    setMessage(null);
    setNameOverrides((prev) => {
      const nextEntry = { ...(prev[key] ?? {}), [field]: value };
      if (!nextEntry.name && !nextEntry.nameHi) {
        const rest = { ...prev };
        delete rest[key];
        return rest;
      }
      return { ...prev, [key]: nextEntry };
    });
  };

  const resetNameOverride = (key: string) => {
    setError(null);
    setMessage(null);
    setNameOverrides((prev) => {
      if (!(key in prev)) return prev;
      const rest = { ...prev };
      delete rest[key];
      return rest;
    });
  };

  const handleCreate = async () => {
    if (toCreate.length === 0 || hasDuplicateError) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    const res = await combineModuleCategories(
      moduleId,
      toCreate.map((c) => ({
        format_id: c.formatId,
        group_id: c.groupId,
        age_tier_id: c.ageTierId,
        name: c.effectiveName,
        name_hi: c.effectiveNameHi,
      })),
    );
    setBusy(false);
    if (!res.ok || !res.data) {
      setError(res.error || t("saveError"));
      return;
    }
    setMessage(t("createdNote", { created: res.data.created.length, skipped: res.data.skipped }));
    setSelectedFormats(new Set());
    setSelectedGroups(new Set());
    setUncheckedKeys(new Set());
    setNameOverrides({});
    await onCreated();
  };

  if (loading) {
    return <div className="h-36 animate-pulse rounded-xl border border-border bg-card" />;
  }

  const isHi = locale === "hi";

  return (
    <section className="space-y-4 rounded-2xl border border-border bg-card p-4 sm:p-5">
      <div>
        <h3 className="flex items-center gap-2 font-heading text-lg font-bold">
          <Layers className="h-5 w-5 text-primary" />
          {t("title", { game: gameName })}
        </h3>
        <p className="mt-1 text-base text-muted-foreground">{t("subtitle")}</p>
      </div>

      <DimensionRow
        label={t("playFormat")}
        items={formats}
        selected={selectedFormats}
        locale={locale}
        onToggle={(id) => toggle(setSelectedFormats, id)}
      />
      <DimensionRow
        label={t("group")}
        items={groups}
        selected={selectedGroups}
        locale={locale}
        onToggle={(id) => toggle(setSelectedGroups, id)}
      />
      <DimensionRow
        label={t("age")}
        items={ageTiers}
        selected={selectedAges}
        locale={locale}
        onToggle={(id) => toggle(setSelectedAges, id)}
      />

      {enrichedPreviews.length > 0 && (
        <div className="space-y-2 rounded-xl border border-border bg-muted/30 p-3">
          <div>
            <p className="text-base font-semibold">{t("previewTitle", { count: toCreate.length })}</p>
            <p className="text-base text-muted-foreground">{t("renameHint")}</p>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            {enrichedPreviews.map((p) => {
              const checked = !p.alreadyExists && !uncheckedKeys.has(p.key);
              const dup = duplicateByKey.get(p.key) ?? null;
              const label = isHi ? p.effectiveNameHi || p.effectiveName : p.effectiveName || p.effectiveNameHi;
              const primaryField = isHi ? "nameHi" : "name";
              const secondaryField = isHi ? "name" : "nameHi";
              const primaryRaw = isHi ? p.rawNameHi : p.rawName;
              const secondaryRaw = isHi ? p.rawName : p.rawNameHi;
              const primaryAuto = isHi ? p.nameHi || p.name : p.name || p.nameHi;
              const secondaryAuto = isHi ? p.name : p.nameHi;
              const primaryLabel = isHi ? tLib("nameHi") : tLib("name");
              const secondaryLabel = isHi ? tLib("name") : tLib("nameHi");
              const primaryDup = isHi ? dup?.hi : dup?.en;
              const secondaryDup = isHi ? dup?.en : dup?.hi;

              return (
                <div
                  key={p.key}
                  className={cn(
                    "rounded-lg border transition-colors",
                    p.alreadyExists
                      ? "border-dashed border-border bg-muted/50 text-muted-foreground"
                      : dup
                        ? "border-destructive bg-destructive/5 text-foreground"
                        : checked
                          ? "border-primary bg-primary/5 text-foreground"
                          : "border-border bg-card text-muted-foreground",
                  )}
                >
                  <div className="flex items-center">
                    <button
                      type="button"
                      disabled={p.alreadyExists}
                      onClick={() => togglePreview(p.key)}
                      className={cn(
                        "flex min-h-12 min-w-0 flex-1 items-center gap-3 px-3 py-2 text-left text-base",
                        p.alreadyExists && "cursor-default",
                        checked && !p.alreadyExists && "font-semibold",
                      )}
                    >
                      <span
                        className={cn(
                          "flex h-6 w-6 shrink-0 items-center justify-center rounded border",
                          checked ? "border-primary bg-primary text-primary-foreground" : "border-border bg-background",
                        )}
                      >
                        {(checked || p.alreadyExists) && <Check className="h-4 w-4" />}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate">{label}</span>
                        <span className="block text-base font-normal text-muted-foreground">
                          {p.alreadyExists
                            ? (() => {
                                const ex = existingBySignature.get(p.signature);
                                return ex && ex.registrations_count > 0
                                  ? t("alreadyAddedCount", { count: ex.registrations_count })
                                  : t("alreadyAdded");
                              })()
                            : tLib(`entry.${p.entryType === "DOUBLES" || p.entryType === "TEAM" ? p.entryType : "SOLO"}`)}
                        </span>
                      </span>
                    </button>
                    {p.alreadyExists &&
                      onRequestRemoveExisting &&
                      (() => {
                        const ex = existingBySignature.get(p.signature);
                        if (!ex || ex.registrations_count > 0) return null;
                        return (
                          <button
                            type="button"
                            onClick={() => onRequestRemoveExisting(ex)}
                            aria-label={t("removeExistingAria", { name: label })}
                            className="mr-2 inline-flex min-h-12 shrink-0 items-center gap-1.5 rounded-lg border border-border bg-background px-3 text-base font-semibold text-muted-foreground hover:border-destructive hover:text-destructive"
                          >
                            <Trash2 className="h-4 w-4" aria-hidden="true" />
                            <span>{t("removeExisting")}</span>
                          </button>
                        );
                      })()}
                  </div>

                  {checked && !p.alreadyExists && (
                    <div className="space-y-2 border-t border-border/60 px-3 pb-3 pt-2">
                      <div className="flex items-center gap-2">
                        <input
                          type="text"
                          maxLength={120}
                          lang={isHi ? "hi" : undefined}
                          aria-label={`${primaryLabel}: ${primaryAuto}`}
                          value={primaryRaw}
                          placeholder={primaryAuto || t("renamePlaceholder")}
                          onChange={(e) => updateNameOverride(p.key, primaryField, e.target.value)}
                          className={cn(
                            "min-h-12 min-w-0 flex-1 rounded-lg border bg-background px-3 text-base font-normal text-foreground",
                            primaryDup ? "border-destructive" : "border-border",
                          )}
                        />
                        {p.isOverridden && (
                          <button
                            type="button"
                            onClick={() => resetNameOverride(p.key)}
                            aria-label={t("resetAutoName")}
                            title={t("resetAutoName")}
                            className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-lg border border-border bg-background text-muted-foreground hover:border-primary hover:text-foreground"
                          >
                            <RotateCcw className="h-4 w-4" />
                          </button>
                        )}
                      </div>
                      <input
                        type="text"
                        maxLength={120}
                        lang={isHi ? undefined : "hi"}
                        aria-label={`${secondaryLabel}: ${secondaryAuto}`}
                        value={secondaryRaw}
                        placeholder={secondaryAuto ? `${secondaryLabel}: ${secondaryAuto}` : secondaryLabel}
                        onChange={(e) => updateNameOverride(p.key, secondaryField, e.target.value)}
                        className={cn(
                          "min-h-12 w-full rounded-lg border bg-background px-3 text-base font-normal text-foreground",
                          secondaryDup ? "border-destructive" : "border-border",
                        )}
                      />
                      {primaryDup && (
                        <p role="alert" className="text-base font-semibold text-destructive">
                          {primaryDup.kind === "existing"
                            ? t("duplicateNameError", { name: primaryDup.name })
                            : t("duplicatePreviewError", { name: primaryDup.name })}
                        </p>
                      )}
                      {secondaryDup && (
                        <p role="alert" className="text-base font-semibold text-destructive">
                          {secondaryDup.kind === "existing"
                            ? t("duplicateNameError", { name: secondaryDup.name })
                            : t("duplicatePreviewError", { name: secondaryDup.name })}
                        </p>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {error && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive">
          {error}
        </p>
      )}
      {message && (
        <p role="status" className="rounded-lg bg-emerald-100 px-3 py-2 text-base font-semibold text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
          {message}
        </p>
      )}

      <button
        type="button"
        disabled={busy || toCreate.length === 0 || hasDuplicateError}
        onClick={() => void handleCreate()}
        className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-lg bg-primary px-5 text-base font-semibold text-primary-foreground disabled:opacity-50 sm:w-auto"
      >
        <Plus className="h-5 w-5" />
        {t("createButton", { count: toCreate.length })}
      </button>
    </section>
  );
}

function DimensionRow({
  label,
  items,
  selected,
  locale,
  onToggle,
}: {
  label: string;
  items: CategoryModuleItem[];
  selected: Set<string>;
  locale: string;
  onToggle: (id: string) => void;
}) {
  if (items.length === 0) return null;
  return (
    <div className="space-y-2">
      <p className="text-base font-semibold text-foreground">{label}</p>
      <div className="flex flex-wrap gap-2">
        {items.map((item) => {
          const on = selected.has(item.id);
          return (
            <button
              key={item.id}
              type="button"
              aria-pressed={on}
              onClick={() => onToggle(item.id)}
              className={cn(
                "inline-flex min-h-12 items-center gap-2 rounded-full border px-4 text-base font-semibold transition-colors",
                on
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-background text-foreground hover:border-primary/60",
              )}
            >
              {on && <Check className="h-4 w-4" />}
              {pickField(locale, item, "name")}
            </button>
          );
        })}
      </div>
    </div>
  );
}
