"use client";

import {
  apiFetch,
  type ActivityModule,
  type IntakePromptChoiceOption,
  type IntakePromptOption,
} from "@moc-community/api-client";
import { ChevronDown, Plus, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { lastDay } from "@/lib/events/games-setup";
const PROMPT_KEY_RX = /^[a-z0-9][a-z0-9_-]{0,39}$/;

function parsePromptsFromModule(raw: unknown): IntakePromptOption[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === "object")
    .map((item) => ({
      key: String(item.key ?? ""),
      label: String(item.label ?? ""),
      label_hi: String(item.label_hi ?? ""),
      kind: item.kind === "choice" ? "choice" : "text",
      choices: Array.isArray(item.choices)
        ? item.choices
            .filter((c): c is Record<string, unknown> => Boolean(c) && typeof c === "object")
            .map((c) => ({
              value: String(c.value ?? ""),
              label: String(c.label ?? ""),
              label_hi: String(c.label_hi ?? ""),
            }))
        : [],
      required: Boolean(item.required),
      is_public: Boolean(item.is_public),
    }));
}

/**
 * Spec 028 (US3 / T021): Collapsible per-activity deadline, cap-exemption toggle,
 * bilingual custom intake prompts builder (is_public default off), and rules declaration.
 */
export function GameQuestions({
  mod,
  onSaved,
}: {
  mod: ActivityModule;
  onSaved: () => Promise<void>;
}) {
  const tAct = useTranslations("eventManager.activitySettings");

  const [closesAt, setClosesAt] = useState(lastDay(mod.entries_close_at));
  const [countsTowardCap, setCountsTowardCap] = useState(mod.counts_toward_cap !== false);
  const [prompts, setPrompts] = useState<IntakePromptOption[]>(() =>
    parsePromptsFromModule(mod.intake_prompts),
  );
  const [rulesRequired, setRulesRequired] = useState(Boolean(mod.rules_declaration_required));
  const [rulesTextEn, setRulesTextEn] = useState(mod.rules_declaration_text ?? "");
  const [rulesTextHi, setRulesTextHi] = useState(mod.rules_declaration_text_hi ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setClosesAt(lastDay(mod.entries_close_at));
    setCountsTowardCap(mod.counts_toward_cap !== false);
    setPrompts(parsePromptsFromModule(mod.intake_prompts));
    setRulesRequired(Boolean(mod.rules_declaration_required));
    setRulesTextEn(mod.rules_declaration_text ?? "");
    setRulesTextHi(mod.rules_declaration_text_hi ?? "");
  }, [
    mod.id,
    mod.entries_close_at,
    mod.counts_toward_cap,
    mod.intake_prompts,
    mod.rules_declaration_required,
    mod.rules_declaration_text,
    mod.rules_declaration_text_hi,
  ]);

  const updatePrompt = (idx: number, patch: Partial<IntakePromptOption>) => {
    setPrompts((prev) => prev.map((p, i) => (i === idx ? { ...p, ...patch } : p)));
    setError(null);
    setNotice(null);
  };

  const addPrompt = () => {
    if (prompts.length >= 10) {
      setError(tAct("maxPromptsError"));
      return;
    }
    setPrompts((prev) => [
      ...prev,
      { key: "", label: "", label_hi: "", kind: "text", choices: [], required: false, is_public: false },
    ]);
    setError(null);
    setNotice(null);
  };

  const removePrompt = (idx: number) => {
    setPrompts((prev) => prev.filter((_, i) => i !== idx));
    setError(null);
  };

  const updateChoice = (
    pIdx: number,
    cIdx: number,
    patch: Partial<IntakePromptChoiceOption>,
  ) => {
    setPrompts((prev) =>
      prev.map((p, i) => {
        if (i !== pIdx) return p;
        const choices = (p.choices ?? []).map((c, j) => (j === cIdx ? { ...c, ...patch } : c));
        return { ...p, choices };
      }),
    );
    setError(null);
  };

  const addChoice = (pIdx: number) => {
    setPrompts((prev) =>
      prev.map((p, i) => {
        if (i !== pIdx) return p;
        const choices = [...(p.choices ?? []), { value: "", label: "", label_hi: "" }];
        return { ...p, choices };
      }),
    );
  };

  const removeChoice = (pIdx: number, cIdx: number) => {
    setPrompts((prev) =>
      prev.map((p, i) => {
        if (i !== pIdx) return p;
        return { ...p, choices: (p.choices ?? []).filter((_, j) => j !== cIdx) };
      }),
    );
  };

  const handleSave = async () => {
    if (saving) return;
    setError(null);
    setNotice(null);

    if (prompts.length > 10) {
      setError(tAct("maxPromptsError"));
      return;
    }

    const seenKeys = new Set<string>();
    const cleanedPrompts: IntakePromptOption[] = [];
    for (const p of prompts) {
      const key = p.key.trim().toLowerCase();
      const label = p.label.trim();
      const labelHi = p.label_hi.trim();
      if (!PROMPT_KEY_RX.test(key) || (!label && !labelHi)) {
        setError(tAct("invalidPromptError"));
        return;
      }
      if (seenKeys.has(key)) {
        setError(tAct("duplicatePromptKeyError"));
        return;
      }
      seenKeys.add(key);

      let choices: IntakePromptChoiceOption[] = [];
      if (p.kind === "choice") {
        choices = (p.choices ?? []).map((c) => ({
          value: c.value.trim(),
          label: c.label.trim(),
          label_hi: c.label_hi.trim(),
        }));
        if (
          choices.length === 0 ||
          choices.some((c) => !c.value || (!c.label && !c.label_hi))
        ) {
          setError(tAct("invalidPromptError"));
          return;
        }
        if (choices.length > 20) {
          setError(tAct("maxChoicesError"));
          return;
        }
        if (new Set(choices.map((c) => c.value)).size < choices.length) {
          setError(tAct("duplicateChoiceError"));
          return;
        }
      }

      cleanedPrompts.push({
        key,
        label,
        label_hi: labelHi,
        kind: p.kind,
        ...(p.kind === "choice" ? { choices } : {}),
        required: Boolean(p.required),
        is_public: Boolean(p.is_public),
      });
    }

    setSaving(true);
    try {
      const res = await apiFetch<ActivityModule>(
        `/api/v1/modules/${encodeURIComponent(mod.id)}/`,
        {
          method: "PATCH",
          body: JSON.stringify({
            entries_close_at: closesAt || null,
            counts_toward_cap: countsTowardCap,
            intake_prompts: cleanedPrompts,
            rules_declaration_required: rulesRequired,
            rules_declaration_text: rulesTextEn.trim(),
            rules_declaration_text_hi: rulesTextHi.trim(),
          }),
        },
      );
      if (!res.ok) {
        setError(tAct("activitySettingsError"));
        return;
      }
      setNotice(tAct("activitySettingsSaved"));
      await onSaved();
    } catch {
      setError(tAct("activitySettingsError"));
    } finally {
      setSaving(false);
    }
  };

  return (
    <details className="group rounded-xl border border-border bg-muted/20">
      <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-2 px-3.5 py-2 text-base font-semibold text-foreground [&::-webkit-details-marker]:hidden">
        <span className="flex flex-wrap items-center gap-2">
          <span>{tAct("heading")}</span>
          {mod.counts_toward_cap === false ? (
            <span className="rounded-full bg-secondary px-2.5 py-0.5 text-base font-medium text-secondary-foreground">
              {tAct("capExemptBadge")}
            </span>
          ) : null}
        </span>
        <ChevronDown
          className="h-5 w-5 shrink-0 text-muted-foreground transition-transform group-open:rotate-180"
          aria-hidden="true"
        />
      </summary>
      <div className="space-y-4 border-t border-border p-3.5">
        <p className="text-base text-muted-foreground">{tAct("description")}</p>

        {/* Per-activity deadline & cap toggle */}
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block space-y-1">
            <span className="text-base font-semibold text-foreground">
              {tAct("entriesCloseAtLabel")}
            </span>
            <input
              type="date"
              value={closesAt}
              onChange={(e) => setClosesAt(e.target.value)}
              className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base text-foreground"
            />
            <span className="block text-base text-muted-foreground">
              {tAct("entriesCloseAtHint")}
            </span>
          </label>

          <label className="flex min-h-12 cursor-pointer items-start gap-3 rounded-xl border border-border bg-background p-3">
            <input
              type="checkbox"
              checked={countsTowardCap}
              onChange={(e) => setCountsTowardCap(e.target.checked)}
              className="mt-1 h-5 w-5 shrink-0"
            />
            <span className="space-y-0.5">
              <span className="block text-base font-semibold text-foreground">
                {tAct("countsTowardCapLabel")}
              </span>
              <span className="block text-base text-muted-foreground">
                {tAct("countsTowardCapHint")}
              </span>
            </span>
          </label>
        </div>

        {/* Custom intake prompts builder */}
        <div className="space-y-3 border-t border-border pt-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0 space-y-0.5">
              <p className="text-base font-semibold text-foreground">
                {tAct("promptsHeading")}
              </p>
              <p className="text-base text-muted-foreground">{tAct("promptsHint")}</p>
            </div>
            <button
              type="button"
              disabled={prompts.length >= 10}
              onClick={addPrompt}
              className="inline-flex min-h-12 items-center gap-1.5 rounded-xl border border-border bg-background px-4 text-base font-semibold hover:border-primary disabled:opacity-50"
            >
              <Plus className="h-4 w-4 shrink-0" aria-hidden="true" />
              {tAct("addPrompt")}
            </button>
          </div>

          {prompts.map((p, pIdx) => (
            <div
              key={pIdx}
              className="space-y-3 rounded-xl border border-border bg-background p-3.5"
            >
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block space-y-1">
                  <span className="text-base font-medium text-foreground">
                    {tAct("promptKeyLabel")}
                  </span>
                  <input
                    type="text"
                    value={p.key}
                    onChange={(e) => updatePrompt(pIdx, { key: e.target.value })}
                    placeholder={tAct("promptKeyPlaceholder")}
                    className="min-h-12 w-full rounded-xl border border-border bg-card px-3 text-base"
                  />
                </label>
                <label className="block space-y-1">
                  <span className="text-base font-medium text-foreground">
                    {tAct("promptKindLabel")}
                  </span>
                  <select
                    value={p.kind}
                    onChange={(e) =>
                      updatePrompt(pIdx, {
                        kind: e.target.value === "choice" ? "choice" : "text",
                      })
                    }
                    className="min-h-12 w-full rounded-xl border border-border bg-card px-3 text-base"
                  >
                    <option value="text">{tAct("promptKindText")}</option>
                    <option value="choice">{tAct("promptKindChoice")}</option>
                  </select>
                </label>
                <label className="block space-y-1">
                  <span className="text-base font-medium text-foreground">
                    {tAct("promptLabelEn")}
                  </span>
                  <input
                    type="text"
                    maxLength={160}
                    value={p.label}
                    onChange={(e) => updatePrompt(pIdx, { label: e.target.value })}
                    className="min-h-12 w-full rounded-xl border border-border bg-card px-3 text-base"
                  />
                </label>
                <label className="block space-y-1">
                  <span className="text-base font-medium text-foreground">
                    {tAct("promptLabelHi")}
                  </span>
                  <input
                    type="text"
                    maxLength={160}
                    value={p.label_hi}
                    onChange={(e) => updatePrompt(pIdx, { label_hi: e.target.value })}
                    className="min-h-12 w-full rounded-xl border border-border bg-card px-3 text-base"
                  />
                </label>
              </div>

              <div className="flex flex-wrap gap-4">
                <label className="flex min-h-12 cursor-pointer items-center gap-2 text-base font-medium text-foreground">
                  <input
                    type="checkbox"
                    checked={Boolean(p.required)}
                    onChange={(e) => updatePrompt(pIdx, { required: e.target.checked })}
                    className="h-5 w-5"
                  />
                  <span>{tAct("promptRequired")}</span>
                </label>
                <label className="flex min-h-12 cursor-pointer items-start gap-2 text-base font-medium text-foreground">
                  <input
                    type="checkbox"
                    checked={Boolean(p.is_public)}
                    onChange={(e) => updatePrompt(pIdx, { is_public: e.target.checked })}
                    className="mt-1 h-5 w-5"
                  />
                  <span>
                    <span className="block">{tAct("promptIsPublic")}</span>
                    <span className="block text-base font-normal text-muted-foreground">
                      {tAct("promptIsPublicHint")}
                    </span>
                  </span>
                </label>
              </div>

              {p.kind === "choice" ? (
                <div className="space-y-2 rounded-lg border border-border bg-muted/20 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-base font-semibold text-foreground">
                      {tAct("promptChoicesLabel")}
                    </span>
                    <button
                      type="button"
                      onClick={() => addChoice(pIdx)}
                      className="min-h-12 rounded-lg border border-border bg-background px-3 text-base font-semibold hover:border-primary"
                    >
                      {tAct("addChoice")}
                    </button>
                  </div>
                  {(p.choices ?? []).map((c, cIdx) => (
                    <div key={cIdx} className="grid gap-2 sm:grid-cols-[1fr_1fr_1fr_auto]">
                      <input
                        type="text"
                        placeholder={tAct("promptChoiceValue")}
                        value={c.value}
                        maxLength={60}
                        onChange={(e) => updateChoice(pIdx, cIdx, { value: e.target.value })}
                        className="min-h-12 rounded-lg border border-border bg-background px-3 text-base"
                      />
                      <input
                        type="text"
                        placeholder={tAct("promptChoiceLabelEn")}
                        value={c.label}
                        maxLength={120}
                        onChange={(e) => updateChoice(pIdx, cIdx, { label: e.target.value })}
                        className="min-h-12 rounded-lg border border-border bg-background px-3 text-base"
                      />
                      <input
                        type="text"
                        placeholder={tAct("promptChoiceLabelHi")}
                        value={c.label_hi}
                        maxLength={120}
                        onChange={(e) => updateChoice(pIdx, cIdx, { label_hi: e.target.value })}
                        className="min-h-12 rounded-lg border border-border bg-background px-3 text-base"
                      />
                      <button
                        type="button"
                        aria-label={tAct("removeChoice")}
                        onClick={() => removeChoice(pIdx, cIdx)}
                        className="inline-flex min-h-12 items-center justify-center rounded-lg border border-border px-3 text-base text-muted-foreground hover:border-destructive hover:text-destructive"
                      >
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </button>
                    </div>
                  ))}
                </div>
              ) : null}

              <button
                type="button"
                onClick={() => removePrompt(pIdx)}
                className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border px-3 text-base font-semibold text-muted-foreground hover:border-destructive hover:text-destructive"
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
                {tAct("removePrompt")}
              </button>
            </div>
          ))}
        </div>

        {/* Rules declaration controls */}
        <div className="space-y-3 border-t border-border pt-3">
          <p className="text-base font-semibold text-foreground">
            {tAct("rulesDeclarationHeading")}
          </p>
          <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border border-border bg-background p-3 text-base font-medium text-foreground">
            <input
              type="checkbox"
              checked={rulesRequired}
              onChange={(e) => setRulesRequired(e.target.checked)}
              className="h-5 w-5 shrink-0"
            />
            <span>{tAct("rulesDeclarationRequired")}</span>
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="text-base font-medium text-foreground">
                {tAct("rulesDeclarationTextEn")}
              </span>
              <input
                type="text"
                maxLength={300}
                value={rulesTextEn}
                onChange={(e) => setRulesTextEn(e.target.value)}
                className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-base font-medium text-foreground">
                {tAct("rulesDeclarationTextHi")}
              </span>
              <input
                type="text"
                maxLength={300}
                value={rulesTextHi}
                onChange={(e) => setRulesTextHi(e.target.value)}
                className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base"
              />
            </label>
          </div>
        </div>

        {error ? (
          <p
            role="alert"
            className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-base font-medium text-destructive"
          >
            {error}
          </p>
        ) : null}
        {notice ? (
          <p
            role="status"
            className="rounded-lg bg-emerald-100 px-3 py-2 text-base font-medium text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
          >
            {notice}
          </p>
        ) : null}

        <button
          type="button"
          disabled={saving}
          onClick={() => void handleSave()}
          className="min-h-12 w-full rounded-xl bg-foreground px-5 text-base font-bold text-background disabled:opacity-60 sm:w-auto"
        >
          {saving ? tAct("savingActivitySettings") : tAct("saveActivitySettings")}
        </button>
      </div>
    </details>
  );
}
