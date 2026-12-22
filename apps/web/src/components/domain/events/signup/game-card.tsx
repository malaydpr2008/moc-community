"use client";

import { ChevronDown, MessageCircle, Phone, UserPlus, Users } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { IntakeExtrasFields } from "@/components/domain/events/intake-extras-fields";
import { checkCategoryEligibility, hasPassed } from "@/lib/events/intake";
import type { IntakeCategoryOption, IntakeModuleOption } from "@/lib/events/intake-api";
import {
  isTeamType,
  MAX_TEAM_PLAYERS,
  teamPlayerNames,
  type SignupChoice,
} from "@/lib/events/signup";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const INPUT = "min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base";
const BADGE = "rounded-full px-2.5 py-0.5 text-base font-semibold";

function Choice({
  active,
  onClick,
  icon,
  children,
}: {
  active: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "flex min-h-12 items-center justify-center gap-2 rounded-lg border px-3 text-base font-medium",
        active ? "border-primary bg-primary text-primary-foreground" : "border-border bg-card",
      )}
    >
      {icon}
      {children}
    </button>
  );
}

/** One game on the sign-up form: its groups, its fee, and what it asks (spec 032). */
export function GameCard({
  mod,
  isCorrection,
  requestType,
  festivalClosesAt,
  selected,
  ownName,
  age,
  gender,
  limitReached,
  expanded,
  onToggleOpen,
  onToggleGroup,
  onChange,
  answers,
  onAnswer,
  rulesAccepted,
  onRulesAccepted,
  formatTime,
}: {
  mod: IntakeModuleOption;
  isCorrection: boolean;
  requestType: "NEW" | "ADD_EVENTS" | "CORRECTION";
  festivalClosesAt: string | null;
  selected: Record<string, SignupChoice>;
  ownName: string;
  age: number | null;
  gender: string;
  limitReached: boolean;
  expanded: boolean;
  onToggleOpen: () => void;
  onToggleGroup: (cat: IntakeCategoryOption) => void;
  onChange: (categoryId: string, patch: Partial<SignupChoice>) => void;
  answers: Record<string, string>;
  onAnswer: (key: string, value: string) => void;
  rulesAccepted: boolean;
  onRulesAccepted: (accepted: boolean) => void;
  formatTime: (iso: string) => string;
}) {
  const t = useTranslations("intake");
  const tCoord = useTranslations("coordinators");
  const locale = useLocale();

  const name = pickField(locale, mod, "name");
  const fee = Number(mod.entry_fee_amount ?? 0);
  const picked = mod.categories.filter((c) => c.id in selected).length;
  const blocked = limitReached && picked === 0;
  const closed = !isCorrection && (mod.intake_state === "CLOSED" || mod.intake_state === "NOT_YET");
  const late = !isCorrection && mod.intake_state === "LATE";
  const closesAt = mod.entries_close_at ?? festivalClosesAt;
  const asksTitle = mod.is_cultural && ["JUDGE_RUBRIC", "PARTICIPATION"].includes(mod.template_type);
  const panelId = `intake-module-panel-${mod.id}`;

  return (
    <div
      className={cn(
        "overflow-hidden rounded-xl border transition-colors",
        picked > 0 ? "border-primary/50 bg-primary/[0.02]" : "border-border bg-card",
      )}
    >
      <button
        type="button"
        onClick={onToggleOpen}
        aria-expanded={expanded}
        aria-controls={panelId}
        aria-label={t(expanded ? "collapseActivity" : "expandActivity", { name })}
        className="flex min-h-14 w-full items-center justify-between gap-3 px-4 py-3 text-left hover:bg-muted/40"
      >
        <div className="min-w-0 flex-1 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-heading text-lg font-bold">{name}</span>
            <span
              className={cn(
                BADGE,
                "tabular-nums",
                fee > 0
                  ? "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
                  : "bg-secondary text-secondary-foreground",
              )}
            >
              {fee > 0 ? t("entryFeeBadge", { amount: fee }) : t("freeBadge")}
            </span>
            {picked > 0 && (
              <span className={cn(BADGE, "bg-primary text-primary-foreground")}>
                {t("selectedBadge", { count: picked })}
              </span>
            )}
            {closed && (
              <span className={cn(BADGE, "bg-rose-100 text-rose-900 dark:bg-rose-950/60 dark:text-rose-200")}>
                {t("activityClosedBadge")}
              </span>
            )}
            {late && (
              <span className={cn(BADGE, "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200")}>
                {t("lateBadge")}
              </span>
            )}
            {blocked && !closed && (
              <span className={cn(BADGE, "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200")}>
                {t("limitReached")}
              </span>
            )}
          </div>
          {closesAt && !closed && !isCorrection && (
            <p className="text-base text-muted-foreground">
              {t(hasPassed(closesAt) ? "closedOnLabel" : "closesAtLabel", {
                time: formatTime(closesAt),
              })}
            </p>
          )}
        </div>
        <ChevronDown
          className={cn("h-5 w-5 shrink-0 text-muted-foreground transition-transform", expanded && "rotate-180")}
          aria-hidden="true"
        />
      </button>

      {expanded && (
        <div id={panelId} className="space-y-2 border-t border-border p-3 sm:p-4">
          {closed && (
            <p className="rounded-lg bg-rose-50 px-3 py-2.5 text-base font-medium text-rose-900 dark:bg-rose-950/50 dark:text-rose-200">
              {t("activityClosedHint")}
            </p>
          )}
          {mod.categories.length === 0 && (
            <p className="rounded-lg bg-muted/40 px-3 py-3 text-base text-muted-foreground">
              {t("noGroupsOpenYet")}
            </p>
          )}
          {mod.categories.map((cat) => {
            const fit = checkCategoryEligibility({ age, gender, category: cat });
            const isChecked = cat.id in selected;
            const disabled =
              !isChecked &&
              ((fit.hardMismatch && requestType === "NEW") || (blocked && !isCorrection) || closed);
            const choice = selected[cat.id];
            const isFull = cat.max_participants != null && cat.active_count >= cat.max_participants;
            const notes: { text: string; bad?: boolean }[] = [];
            if (fit.hardMismatch) {
              notes.push({ text: t(isChecked ? "notEligibleChecked" : "notEligible"), bad: true });
            } else {
              if (fit.warnings.includes("missing_dob")) notes.push({ text: t("needsAgeCheck") });
              if (fit.warnings.includes("missing_gender")) notes.push({ text: t("missingGender") });
            }
            if (isFull) notes.push({ text: t("fullWaits") });
            if (cat.is_locked) notes.push({ text: t("bracketLockedHint") });
            const names = choice ? teamPlayerNames(choice.team_players, ownName) : [];

            return (
              <div key={cat.id} className="rounded-lg border border-border p-3">
                <label
                  className={cn(
                    "flex min-h-12 items-center gap-3",
                    disabled ? "cursor-not-allowed opacity-60" : "cursor-pointer",
                  )}
                >
                  <input
                    id={`intake-category-${cat.id}`}
                    name={`category_${cat.id}`}
                    type="checkbox"
                    checked={isChecked}
                    disabled={disabled}
                    onChange={() => onToggleGroup(cat)}
                    className="h-6 w-6 shrink-0"
                  />
                  <span className="min-w-0 flex-1 space-y-1">
                    <span className="block break-words text-base font-semibold">
                      {pickField(locale, cat, "name")}
                    </span>
                    {notes.map((n) => (
                      <span
                        key={n.text}
                        className={cn(
                          "mr-2 inline-block rounded px-2 py-0.5 text-base",
                          n.bad
                            ? "bg-rose-100 text-rose-900 dark:bg-rose-950/60 dark:text-rose-200"
                            : "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200",
                        )}
                      >
                        {n.text}
                      </span>
                    ))}
                  </span>
                </label>

                {choice && cat.entry_type === "DOUBLES" && (
                  <div className="mt-3 space-y-3 rounded-lg bg-muted/40 p-3">
                    <div className="grid gap-2 sm:grid-cols-2">
                      <Choice
                        active={choice.partner_mode === "NAMED"}
                        onClick={() => onChange(cat.id, { partner_mode: "NAMED" })}
                        icon={<Users className="h-5 w-5" aria-hidden="true" />}
                      >
                        {t("havePartner")}
                      </Choice>
                      <Choice
                        active={choice.partner_mode === "LOOKING"}
                        onClick={() => onChange(cat.id, { partner_mode: "LOOKING" })}
                        icon={<UserPlus className="h-5 w-5" aria-hidden="true" />}
                      >
                        {t("lookingForPartner")}
                      </Choice>
                    </div>
                    {choice.partner_mode === "NAMED" && (
                      <div className="grid gap-3 sm:grid-cols-2">
                        <label className="block space-y-1">
                          <span className="text-base font-medium">{t("partnerName")}</span>
                          <input
                            id={`intake-partner-name-${cat.id}`}
                            type="text"
                            value={choice.partner_name}
                            onChange={(e) => onChange(cat.id, { partner_name: e.target.value })}
                            className={INPUT}
                          />
                        </label>
                        <label className="block space-y-1">
                          <span className="text-base font-medium">{t("partnerPhoneOptional")}</span>
                          <input
                            id={`intake-partner-phone-${cat.id}`}
                            type="tel"
                            inputMode="tel"
                            value={choice.partner_phone}
                            onChange={(e) => onChange(cat.id, { partner_phone: e.target.value })}
                            className={INPUT}
                          />
                        </label>
                      </div>
                    )}
                  </div>
                )}

                {choice && isTeamType(cat.entry_type) && (
                  <div className="mt-3 space-y-3 rounded-lg bg-muted/40 p-3">
                    <div className="grid gap-2 sm:grid-cols-2">
                      <Choice
                        active={choice.team_mode === "HAVE_TEAM"}
                        onClick={() => onChange(cat.id, { team_mode: "HAVE_TEAM" })}
                        icon={<Users className="h-5 w-5" aria-hidden="true" />}
                      >
                        {t("team.have")}
                      </Choice>
                      <Choice
                        active={choice.team_mode === "FIND_TEAM"}
                        onClick={() => onChange(cat.id, { team_mode: "FIND_TEAM" })}
                        icon={<UserPlus className="h-5 w-5" aria-hidden="true" />}
                      >
                        {t("team.find")}
                      </Choice>
                    </div>
                    {choice.team_mode === "HAVE_TEAM" ? (
                      <>
                        <label className="block space-y-1">
                          <span className="text-base font-medium">{t("team.name")} *</span>
                          <input
                            id={`intake-team-name-${cat.id}`}
                            type="text"
                            maxLength={120}
                            value={choice.team_name}
                            onChange={(e) => onChange(cat.id, { team_name: e.target.value })}
                            className={INPUT}
                          />
                        </label>
                        <label className="block space-y-1">
                          <span className="text-base font-medium">{t("team.players")} *</span>
                          <span className="block text-base text-muted-foreground">
                            {t("team.playersHint")}
                          </span>
                          <textarea
                            id={`intake-team-players-${cat.id}`}
                            rows={6}
                            value={choice.team_players}
                            onChange={(e) => onChange(cat.id, { team_players: e.target.value })}
                            className="w-full rounded-lg border border-border bg-background p-3 text-base"
                          />
                        </label>
                        <p
                          aria-live="polite"
                          className={cn(
                            "text-base font-semibold",
                            names.length > MAX_TEAM_PLAYERS && "text-rose-700 dark:text-rose-300",
                          )}
                        >
                          {names.length > MAX_TEAM_PLAYERS
                            ? t("error.team_too_big", { limit: MAX_TEAM_PLAYERS })
                            : t("team.count", { count: names.length + 1 })}
                        </p>
                      </>
                    ) : (
                      <p className="text-base text-muted-foreground">{t("team.findHint")}</p>
                    )}
                  </div>
                )}

                {choice && asksTitle && (
                  <label className="mt-3 block space-y-1">
                    <span className="text-base font-medium">{t("performanceTitlePlaceholder")}</span>
                    <input
                      id={`intake-performance-title-${cat.id}`}
                      type="text"
                      maxLength={200}
                      value={choice.performance_title}
                      onChange={(e) => onChange(cat.id, { performance_title: e.target.value })}
                      className={INPUT}
                    />
                  </label>
                )}
              </div>
            );
          })}

          {picked > 0 && (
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

          {(mod.coordinators ?? []).length > 0 && (
            <div className="mt-3 space-y-2 rounded-xl border border-border bg-secondary/20 p-3">
              <p className="text-base font-bold">{tCoord("heading")}</p>
              {(mod.coordinators ?? []).map((c, i) => {
                const digits = c.show_phone && c.phone ? c.phone.replace(/\D/g, "") : "";
                const role = pickField(locale, c, "role");
                const village = pickField(locale, c, "village_unit");
                return (
                  <div key={`${c.name}-${i}`} className="space-y-1.5 rounded-lg border border-border bg-background p-2.5 text-base">
                    <p className="font-semibold">
                      {pickField(locale, c, "name")}
                      {role && <span className="font-normal text-muted-foreground"> · {role}</span>}
                    </p>
                    {village && <p className="text-muted-foreground">{village}</p>}
                    {c.show_phone && c.phone && (
                      <div className="flex flex-wrap gap-2">
                        <a
                          href={`tel:${c.phone}`}
                          className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border px-3 font-semibold hover:border-primary"
                        >
                          <Phone className="h-4 w-4 shrink-0" aria-hidden="true" />
                          {tCoord("callButton")}
                        </a>
                        {digits.length >= 10 && (
                          <a
                            href={`https://wa.me/${digits.length === 10 ? `91${digits}` : digits}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border px-3 font-semibold hover:border-primary"
                          >
                            <MessageCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
                            {tCoord("whatsappButton")}
                          </a>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
