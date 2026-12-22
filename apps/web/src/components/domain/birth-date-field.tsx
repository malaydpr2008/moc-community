"use client";

import { ArrowLeft, CalendarDays, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useId, useRef, useState } from "react";

import {
  dateInWords,
  daysOf,
  decades,
  gridStep,
  monthName,
  monthsOf,
  readIso,
  toIso,
  yearsOf,
} from "@/lib/birth-date";
import { localTodayIso } from "@/lib/events/intake";
import { cn } from "@/lib/utils";

type Step =
  | { at: "decade" }
  | { at: "year"; decade: number }
  | { at: "month"; year: number }
  | { at: "day"; year: number; month: number };

interface Choice {
  key: number;
  label: string;
  isChosen: boolean;
  pick: () => void;
}

/**
 * Spec 037: the one calendar for every birth date. It starts with the decade, so five taps are
 * enough for anybody, and it opens in the page instead of over it, also inside a side sheet.
 */
export function BirthDateField({
  id,
  label,
  value,
  onChange,
  age,
  onAgeChange,
  ageId,
  required,
  invalid,
  hint,
  icon,
}: {
  id: string;
  label: string;
  /** "YYYY-MM-DD", or empty. */
  value: string;
  onChange: (iso: string) => void;
  /** With these, "I don't know the date" asks for the age in years. */
  age?: string;
  onAgeChange?: (age: string) => void;
  ageId?: string;
  required?: boolean;
  invalid?: boolean;
  hint?: string;
  icon?: React.ReactNode;
}) {
  const t = useTranslations("birthDate");
  const locale = useLocale();
  const labelId = useId();
  const today = localTodayIso();
  const chosen = readIso(value);
  const [step, setStep] = useState<Step | null>(null);
  const [wantsAge, setWantsAge] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const ageBox = useRef<HTMLInputElement>(null);
  const grid = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const showsAge = Boolean(onAgeChange) && !chosen && (wantsAge || Boolean(age?.trim()));

  // Each new grid takes the keyboard with it; the first chosen value, or the first button.
  useEffect(() => {
    if (!step) return;
    const target =
      grid.current?.querySelector<HTMLButtonElement>('[aria-pressed="true"]') ??
      grid.current?.querySelector<HTMLButtonElement>("button");
    target?.focus({ preventScroll: true });
    // The margin of the panel keeps it clear of the menu at the bottom of a phone.
    panel.current?.scrollIntoView({ block: "nearest" });
  }, [step]);

  const close = () => {
    setStep(null);
    button.current?.focus();
  };

  const choose = (iso: string) => {
    onChange(iso);
    onAgeChange?.("");
    setWantsAge(false);
    close();
  };

  const view = (): { title: string; columns: number; back: Step | null; choices: Choice[] } => {
    if (!step || step.at === "decade") {
      return {
        title: t("pickDecade"),
        columns: 3,
        back: null,
        choices: decades(today).map((d) => ({
          key: d,
          label: t("decade", { from: String(d), to: String(d + 9).slice(2) }),
          isChosen: chosen !== null && Math.floor(chosen.year / 10) * 10 === d,
          pick: () => setStep({ at: "year", decade: d }),
        })),
      };
    }
    if (step.at === "year") {
      return {
        title: t("pickYear"),
        columns: 3,
        back: { at: "decade" },
        choices: yearsOf(step.decade, today).map((y) => ({
          key: y,
          label: String(y),
          isChosen: chosen?.year === y,
          pick: () => setStep({ at: "month", year: y }),
        })),
      };
    }
    if (step.at === "month") {
      const { year } = step;
      return {
        title: `${year}: ${t("pickMonth")}`,
        columns: 3,
        back: { at: "year", decade: Math.floor(year / 10) * 10 },
        choices: monthsOf(year, today).map((m) => ({
          key: m,
          label: monthName(m, locale),
          isChosen: chosen?.year === year && chosen.month === m,
          pick: () => setStep({ at: "day", year, month: m }),
        })),
      };
    }
    const { year, month } = step;
    return {
      title: `${monthName(month, locale)} ${year}: ${t("pickDay")}`,
      columns: 5,
      back: { at: "month", year },
      choices: daysOf(year, month, today).map((day) => ({
        key: day,
        label: String(day),
        isChosen: chosen?.year === year && chosen.month === month && chosen.day === day,
        pick: () => choose(toIso({ year, month, day })),
      })),
    };
  };
  const { title, columns, back, choices } = view();

  const onKey = (event: React.KeyboardEvent) => {
    if (event.key === "Escape") {
      // Only the calendar closes, not the side sheet around it.
      event.stopPropagation();
      return close();
    }
    const buttons = [...(grid.current?.querySelectorAll<HTMLButtonElement>("button") ?? [])];
    const at = buttons.indexOf(event.target as HTMLButtonElement);
    const next = at < 0 ? null : gridStep(event.key, at, buttons.length, columns);
    if (next === null) return;
    event.preventDefault();
    buttons[next]?.focus();
  };

  return (
    <div className="space-y-1.5" role="group" aria-labelledby={labelId}>
      <span id={labelId} className="flex items-center gap-1.5 text-base font-medium">
        {icon}
        {label}
        {required ? " *" : ""}
      </span>
      <div className="flex gap-2">
        <button
          ref={button}
          id={id}
          type="button"
          aria-expanded={step !== null}
          aria-describedby={hint ? `${id}-hint` : undefined}
          onClick={() =>
            step
              ? close()
              : setStep(
                  chosen ? { at: "day", year: chosen.year, month: chosen.month } : { at: "decade" },
                )
          }
          className={cn(
            "flex min-h-12 min-w-0 flex-1 items-center gap-2 rounded-lg border bg-background px-3 text-left text-base focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
            invalid ? "border-rose-500" : "border-input",
          )}
        >
          <CalendarDays className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
          <span className={cn("break-words", !chosen && "text-muted-foreground")}>
            {chosen ? dateInWords(value, locale) : t("choose")}
          </span>
        </button>
        {chosen && (
          <button
            type="button"
            aria-label={t("clear")}
            onClick={() => {
              onChange("");
              setStep(null);
              button.current?.focus();
            }}
            className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-input"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        )}
      </div>

      {step && (
        <div
          ref={panel}
          data-own-escape
          onKeyDown={onKey}
          className="scroll-mb-24 scroll-mt-20 space-y-3 rounded-xl border border-border bg-card p-3 shadow-sm"
        >
          <div className="flex min-h-12 items-center gap-2">
            {back && (
              <button
                type="button"
                aria-label={t("back")}
                onClick={() => setStep(back)}
                className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border"
              >
                <ArrowLeft className="h-5 w-5" aria-hidden="true" />
              </button>
            )}
            <p aria-live="polite" className="min-w-0 flex-1 text-base font-bold">
              {title}
            </p>
          </div>
          <div
            ref={grid}
            className={cn("grid gap-1.5", columns === 5 ? "grid-cols-5" : "grid-cols-3")}
          >
            {choices.map((c) => (
              <button
                key={c.key}
                type="button"
                aria-pressed={c.isChosen}
                onClick={c.pick}
                className={cn(
                  "min-h-12 rounded-lg border px-1 text-base font-semibold tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  c.isChosen
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-border bg-background hover:border-primary",
                )}
              >
                {c.label}
              </button>
            ))}
          </div>
        </div>
      )}

      {hint && (
        <p id={`${id}-hint`} className="text-base text-muted-foreground">
          {hint}
        </p>
      )}

      {onAgeChange && !chosen && !showsAge && (
        <button
          type="button"
          onClick={() => {
            setStep(null);
            setWantsAge(true);
            window.setTimeout(() => ageBox.current?.focus(), 0);
          }}
          className="min-h-12 text-base font-semibold text-primary underline"
        >
          {t("dontKnow")}
        </button>
      )}
      {showsAge && (
        <label className="block space-y-1">
          <span className="text-base font-medium">{t("age")}</span>
          <input
            ref={ageBox}
            id={ageId}
            type="number"
            inputMode="numeric"
            min={1}
            max={120}
            value={age ?? ""}
            onChange={(e) => onAgeChange?.(e.target.value)}
            className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base"
          />
        </label>
      )}
    </div>
  );
}
