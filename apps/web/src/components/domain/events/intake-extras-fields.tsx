"use client";

import { useLocale, useTranslations } from "next-intl";

import type { IntakeAnswers, IntakePromptLike } from "@/lib/events/intake";
import { pickField } from "@/lib/pick";

/** Spec 028: an activity's own questions and its rules tick box, wherever people enter it. */
export function IntakeExtrasFields({
  prompts,
  answers,
  onAnswer,
  rulesRequired,
  rulesText,
  rulesAccepted,
  onRulesAccepted,
}: {
  prompts: IntakePromptLike[];
  answers: IntakeAnswers;
  onAnswer: (key: string, value: string) => void;
  rulesRequired: boolean;
  rulesText: string;
  rulesAccepted: boolean;
  onRulesAccepted: (accepted: boolean) => void;
}) {
  const t = useTranslations("intake");
  const locale = useLocale();
  if (prompts.length === 0 && !rulesRequired) return null;

  const field =
    "min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base text-foreground";
  return (
    <div className="mt-3 space-y-3 rounded-xl border border-primary/30 bg-primary/5 p-4">
      {prompts.length > 0 && (
        <div className="space-y-3">
          <p className="text-base font-bold text-foreground">{t("customPromptsHeading")}</p>
          {prompts.map((prompt) => (
            <label key={prompt.key} className="block space-y-1">
              <span className="text-base font-medium text-foreground">
                {pickField(locale, prompt, "label") || prompt.key}
                {prompt.required ? ` ${t("requiredFieldMark")}` : ""}
              </span>
              {prompt.kind === "choice" ? (
                <select
                  value={answers[prompt.key] ?? ""}
                  required={prompt.required}
                  onChange={(e) => onAnswer(prompt.key, e.target.value)}
                  className={field}
                >
                  <option value="">{t("promptSelectPlaceholder")}</option>
                  {(prompt.choices ?? []).map((choice) => (
                    <option key={choice.value} value={choice.value}>
                      {pickField(locale, choice, "label") || choice.value}
                    </option>
                  ))}
                </select>
              ) : (
                <>
                  <input
                    type="text"
                    maxLength={200}
                    required={prompt.required}
                    value={answers[prompt.key] ?? ""}
                    onChange={(e) => onAnswer(prompt.key, e.target.value)}
                    className={field}
                  />
                  <span className="block text-base text-muted-foreground">
                    {t("promptTextMaxHint")}
                  </span>
                </>
              )}
            </label>
          ))}
        </div>
      )}
      {rulesRequired && (
        <label className="flex min-h-12 cursor-pointer items-start gap-3 rounded-lg border border-border bg-background p-3 text-base text-foreground">
          <input
            type="checkbox"
            checked={rulesAccepted}
            onChange={(e) => onRulesAccepted(e.target.checked)}
            className="mt-1 h-5 w-5 shrink-0"
          />
          <span className="font-medium">{rulesText || t("rulesDeclarationRequiredError")}</span>
        </label>
      )}
    </div>
  );
}
