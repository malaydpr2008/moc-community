"use client";

import { Check, Layers, Plus } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useMemo, useState } from "react";

import { generateCombinations } from "@/lib/category-modules";
import { combineModuleCategories, fetchCategoryModules } from "@/lib/events/api";
import type { CategoryModuleItem } from "@/lib/library";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/**
 * Spec 022 US1: combine reusable Play format × Group × Age tier building blocks
 * into a game's participant lists in one step (plain wording, ≥ 48 px targets).
 */
export function CategoryCombiner({
  moduleId,
  gameName,
  existingSignatures,
  fallbackEntryType = "SOLO",
  onCreated,
}: {
  moduleId: string;
  gameName: string;
  existingSignatures: ReadonlySet<string>;
  fallbackEntryType?: string;
  onCreated: () => void | Promise<void>;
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

  const toCreate = useMemo(
    () => previews.filter((p) => !p.alreadyExists && !uncheckedKeys.has(p.key)),
    [previews, uncheckedKeys],
  );

  const togglePreview = (key: string) => {
    setUncheckedKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const handleCreate = async () => {
    if (toCreate.length === 0) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    const res = await combineModuleCategories(
      moduleId,
      toCreate.map((c) => ({
        format_id: c.formatId,
        group_id: c.groupId,
        age_tier_id: c.ageTierId,
        name: c.name,
        name_hi: c.nameHi,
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
    await onCreated();
  };

  if (loading) {
    return <div className="h-36 animate-pulse rounded-xl border border-border bg-card" />;
  }

  return (
    <section className="space-y-4 rounded-2xl border border-border bg-card p-4 sm:p-5">
      <div>
        <h3 className="flex items-center gap-2 font-heading text-lg font-bold">
          <Layers className="h-5 w-5 text-primary" />
          {t("title", { game: gameName })}
        </h3>
        <p className="mt-1 text-sm text-muted-foreground">{t("subtitle")}</p>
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

      {previews.length > 0 && (
        <div className="space-y-2 rounded-xl border border-border bg-muted/30 p-3">
          <p className="text-sm font-semibold">{t("previewTitle", { count: toCreate.length })}</p>
          <div className="grid gap-2 sm:grid-cols-2">
            {previews.map((p) => {
              const checked = !p.alreadyExists && !uncheckedKeys.has(p.key);
              const label = locale === "hi" ? p.nameHi || p.name : p.name || p.nameHi;
              return (
                <button
                  key={p.key}
                  type="button"
                  disabled={p.alreadyExists}
                  onClick={() => togglePreview(p.key)}
                  className={cn(
                    "flex min-h-12 items-center gap-3 rounded-lg border px-3 py-2 text-left text-base transition-colors",
                    p.alreadyExists
                      ? "cursor-default border-dashed border-border bg-muted/50 text-muted-foreground"
                      : checked
                        ? "border-primary bg-primary/5 font-semibold text-foreground"
                        : "border-border bg-card text-muted-foreground",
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
                    <span className="block text-xs text-muted-foreground">
                      {p.alreadyExists
                        ? t("alreadyAdded")
                        : tLib(`entry.${p.entryType === "DOUBLES" || p.entryType === "TEAM" ? p.entryType : "SOLO"}`)}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {error && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-sm font-semibold text-destructive">
          {error}
        </p>
      )}
      {message && (
        <p role="status" className="rounded-lg bg-emerald-100 px-3 py-2 text-sm font-semibold text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
          {message}
        </p>
      )}

      <button
        type="button"
        disabled={busy || toCreate.length === 0}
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
      <p className="text-sm font-semibold text-foreground">{label}</p>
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
