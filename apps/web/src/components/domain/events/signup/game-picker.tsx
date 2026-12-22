"use client";

import * as React from "react";
import { Check, ChevronDown } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { IntakeExtrasFields } from "@/components/domain/events/intake-extras-fields";
import { Field, INPUT, Segments } from "@/components/domain/events/signup/parts";
import type { IntakeCategoryOption, IntakeModuleOption } from "@/lib/events/intake-api";
import { rupees } from "@/lib/events/invoice-labels";
import {
  isTeamType,
  MAX_TEAM_PLAYERS,
  newChoice,
  teamPlayerNames,
  type NoFit,
  type SignupChoice,
} from "@/lib/events/signup";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

export interface PickableGame {
  mod: IntakeModuleOption;
  groups: IntakeCategoryOption[];
}

/** What a chosen group still asks: partner, team, title of the performance. */
function ChoiceDetails({
  mod,
  cat,
  choice,
  ownName,
  onChange,
  showName,
}: {
  mod: IntakeModuleOption;
  cat: IntakeCategoryOption;
  choice: SignupChoice;
  ownName: string;
  onChange: (patch: Partial<SignupChoice>) => void;
  showName: boolean;
}) {
  const t = useTranslations("intake");
  const locale = useLocale();
  const asksTitle = mod.is_cultural && ["JUDGE_RUBRIC", "PARTICIPATION"].includes(mod.template_type);
  const isPair = cat.entry_type === "DOUBLES";
  const isTeam = isTeamType(cat.entry_type);
  if (!isPair && !isTeam && !asksTitle) return null;
  const others = teamPlayerNames(choice.team_players, ownName).length;
  return (
    <div className="space-y-4 border-l-4 border-accent pl-4">
      {showName && <p className="font-bold">{pickField(locale, cat, "name")}</p>}
      {isPair && (
        <Segments
          label={t("partnerQuestion")}
          columns="grid-cols-2"
          options={[
            { value: "NAMED", label: t("havePartner") },
            { value: "LOOKING", label: t("lookingForPartner") },
          ]}
          isOn={(v) => choice.partner_mode === v}
          onPick={(v) => onChange({ partner_mode: v as SignupChoice["partner_mode"] })}
        />
      )}
      {isPair && choice.partner_mode === "NAMED" && (
        <>
          <Field label={t("partnerNameLabel")}>
            <input
              id={`intake-partner-name-${cat.id}`}
              type="text"
              autoComplete="off"
              value={choice.partner_name}
              onChange={(e) => onChange({ partner_name: e.target.value })}
              className={INPUT}
            />
          </Field>
          <Field label={t("partnerPhoneLabel")} hint={t("phonePrivateHint")} optional>
            <input
              id={`intake-partner-phone-${cat.id}`}
              type="tel"
              inputMode="tel"
              autoComplete="off"
              value={choice.partner_phone}
              onChange={(e) => onChange({ partner_phone: e.target.value })}
              className={INPUT}
            />
          </Field>
        </>
      )}
      {isTeam && (
        <Segments
          label={t("team.question")}
          hint={choice.team_mode === "FIND_TEAM" ? t("team.findHint") : undefined}
          columns="grid-cols-2"
          options={[
            { value: "HAVE_TEAM", label: t("team.have") },
            { value: "FIND_TEAM", label: t("team.find") },
          ]}
          isOn={(v) => choice.team_mode === v}
          onPick={(v) => onChange({ team_mode: v as SignupChoice["team_mode"] })}
        />
      )}
      {isTeam && choice.team_mode === "HAVE_TEAM" && (
        <>
          <Field label={t("team.name")}>
            <input
              id={`intake-team-name-${cat.id}`}
              type="text"
              maxLength={120}
              value={choice.team_name}
              onChange={(e) => onChange({ team_name: e.target.value })}
              className={INPUT}
            />
          </Field>
          <Field label={t("team.players")} hint={t("team.playersHint")}>
            <textarea
              id={`intake-team-players-${cat.id}`}
              rows={6}
              value={choice.team_players}
              onChange={(e) => onChange({ team_players: e.target.value })}
              className={cn(INPUT, "py-3")}
            />
          </Field>
          <p aria-live="polite" className={cn("font-semibold", others > MAX_TEAM_PLAYERS && "text-destructive")}>
            {others > MAX_TEAM_PLAYERS
              ? t("error.team_too_big", { limit: MAX_TEAM_PLAYERS })
              : t("team.count", { count: others + 1 })}
          </p>
        </>
      )}
      {asksTitle && (
        <Field label={t("performanceTitleLabel")} optional>
          <input
            id={`intake-performance-title-${cat.id}`}
            type="text"
            maxLength={200}
            value={choice.performance_title}
            onChange={(e) => onChange({ performance_title: e.target.value })}
            className={INPUT}
          />
        </Field>
      )}
    </div>
  );
}

/** One game as one line to tick. A second question comes only when several groups fit. */
export function GameRow({
  game: { mod, groups },
  selected,
  isOpen,
  onOpen,
  onSelected,
  full,
  saidFee,
  extraClosing,
  ownName,
  answers,
  onAnswer,
  rulesAccepted,
  onRulesAccepted,
  invalid,
}: {
  game: PickableGame;
  selected: Record<string, SignupChoice>;
  /** Ticked, but the group is not chosen yet. */
  isOpen: boolean;
  onOpen: (open: boolean) => void;
  /** The chosen groups of this game, changed. */
  onSelected: (change: (prev: Record<string, SignupChoice>) => Record<string, SignupChoice>) => void;
  /** The limit is reached, so no further game can be added. */
  full: boolean;
  /** The fee said once above the list; other fees are said on the row. */
  saidFee: number | null;
  extraClosing: string;
  ownName: string;
  answers: Record<string, string>;
  onAnswer: (key: string, value: string) => void;
  rulesAccepted: boolean;
  onRulesAccepted: (accepted: boolean) => void;
  invalid: boolean;
}) {
  const t = useTranslations("signup");
  const ti = useTranslations("intake");
  const locale = useLocale();
  const chosen = groups.filter((c) => c.id in selected);
  const on = chosen.length > 0 || isOpen;
  const only = groups.length === 1 ? groups[0] : undefined;
  const fee = Number(mod.entry_fee_amount ?? 0);
  const blocked = full && !on;

  const toggle = () => {
    if (on) {
      onOpen(false);
      onSelected((prev) => Object.fromEntries(Object.entries(prev).filter(([id]) => !groups.some((c) => c.id === id))));
    } else if (only) {
      onSelected((prev) => ({ ...prev, [only.id]: newChoice(only.entry_type) }));
    } else {
      onOpen(true);
    }
  };
  const toggleGroup = (id: string) => {
    const cat = groups.find((c) => c.id === id);
    if (!cat) return;
    onOpen(true);
    onSelected((prev) => {
      if (!(id in prev)) return { ...prev, [id]: newChoice(cat.entry_type) };
      return Object.fromEntries(Object.entries(prev).filter(([key]) => key !== id));
    });
  };

  const isFull = (c: IntakeCategoryOption) => c.max_participants != null && c.active_count >= c.max_participants;
  const line = [
    groups.length > 3
      ? t("groupsToChoose", { count: groups.length })
      : new Intl.ListFormat(locale === "hi" ? "hi" : "en-GB", { type: "disjunction" }).format(
          groups.map((c) => pickField(locale, c, "name")),
        ),
    fee === 0 ? t("free") : fee === saidFee ? "" : rupees(fee),
    mod.intake_state === "LATE" ? ti("lateBadge") : extraClosing,
    only && isFull(only) ? ti("fullWaits") : "",
    blocked ? ti("limitReached") : "",
  ]
    .filter(Boolean)
    .join(" · ");
  const waiting = !only && chosen.some(isFull);

  return (
    <li id={`game-${mod.id}`} tabIndex={-1} className="py-1 focus:outline-none">
      <button
        type="button"
        role="checkbox"
        aria-checked={on}
        disabled={blocked}
        onClick={toggle}
        className="flex min-h-14 w-full items-center gap-3.5 rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60"
      >
        <span
          aria-hidden="true"
          className={cn(
            "flex h-7 w-7 shrink-0 items-center justify-center rounded-[7px] border-2",
            on ? "border-primary bg-primary text-primary-foreground" : "border-[#78716c] bg-background",
          )}
        >
          {on && <Check className="h-5 w-5" strokeWidth={3} />}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block break-words text-[17px] font-semibold leading-6">{pickField(locale, mod, "name")}</span>
          <span className="block break-words text-base text-muted-foreground">{line}</span>
        </span>
      </button>
      {on && (
        <div className="space-y-4 pb-3 pl-10.5 pt-1 empty:hidden">
          {!only && (
            <Segments
              label={t("howTakePart")}
              hint={t("moreThanOne")}
              columns="grid-cols-2"
              options={groups.map((c) => ({ value: c.id, label: pickField(locale, c, "name") }))}
              isOn={(id) => id in selected}
              onPick={toggleGroup}
              invalid={invalid && chosen.length === 0}
            />
          )}
          {waiting && <p className="font-medium">{ti("fullWaits")}</p>}
          {chosen.some((c) => c.is_locked) && <p className="font-medium">{ti("bracketLockedHint")}</p>}
          {chosen.map((cat) => {
            const choice = selected[cat.id];
            return choice ? (
              <ChoiceDetails
                key={cat.id}
                mod={mod}
                cat={cat}
                choice={choice}
                ownName={ownName}
                showName={chosen.length > 1}
                onChange={(patch) =>
                  onSelected((prev) => {
                    const now = prev[cat.id];
                    return now ? { ...prev, [cat.id]: { ...now, ...patch } } : prev;
                  })
                }
              />
            ) : null;
          })}
          {chosen.length > 0 && (
            <IntakeExtrasFields
              prompts={mod.intake_prompts ?? []}
              answers={answers}
              onAnswer={onAnswer}
              rulesRequired={mod.rules_declaration_required}
              rulesText={pickField(locale, mod, "rules_declaration_text")}
              rulesAccepted={rulesAccepted}
              onRulesAccepted={onRulesAccepted}
            />
          )}
        </div>
      )}
    </li>
  );
}

/** What does not fit this person, and why: never hidden without a word. */
export function NotFitting({
  others,
}: {
  others: { mod: IntakeModuleOption; group: IntakeCategoryOption; reason: NoFit }[];
}) {
  const t = useTranslations("signup");
  const locale = useLocale();
  if (others.length === 0) return null;
  return (
    <details className="group">
      <summary className="flex min-h-12 cursor-pointer list-none items-center gap-2 font-semibold text-primary underline underline-offset-4 [&::-webkit-details-marker]:hidden">
        {t("showNotFitting", { count: others.length })}
        <ChevronDown className="h-5 w-5 shrink-0 transition-transform group-open:rotate-180" aria-hidden="true" />
      </summary>
      <ul className="divide-y divide-border">
        {others.map(({ mod, group, reason }) => (
          <li key={group.id} className="py-2">
            <span className="block font-semibold">
              {pickField(locale, mod, "name")}, {pickField(locale, group, "name")}
            </span>
            <span className="block text-muted-foreground">{t(`noFit.${reason}`)}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}
