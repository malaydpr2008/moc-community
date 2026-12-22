"use client";

import * as React from "react";
import { AlertTriangle } from "lucide-react";
import { useTranslations } from "next-intl";

import { cn } from "@/lib/utils";

/** The shared look of the registration steps (spec 038). */
export const INPUT =
  "min-h-13 w-full rounded-[10px] border border-input bg-background px-3.5 text-[17px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60 aria-[invalid=true]:border-2 aria-[invalid=true]:border-destructive";
export const MAIN_BUTTON =
  "inline-flex min-h-13 w-full items-center justify-center gap-2 rounded-[10px] bg-primary px-4 text-[17px] font-bold text-primary-foreground hover:bg-primary-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-60";
export const LINE_BUTTON =
  "inline-flex min-h-13 w-full items-center justify-center gap-2 rounded-[10px] border border-input bg-background px-4 text-[17px] font-bold hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60";
export const QUIET_BUTTON =
  "inline-flex min-h-12 items-center gap-2 text-left text-base font-semibold text-primary underline underline-offset-4 hover:text-primary-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
export const STEP_TITLE = "font-heading text-[25px] font-extrabold leading-tight tracking-tight focus:outline-none lg:text-[34px]";

export const STEPS = ["person", "events", "review", "done"] as const;
export type StepName = (typeof STEPS)[number];

export function Steps({ at }: { at: StepName }) {
  const t = useTranslations("signup");
  const now = STEPS.indexOf(at);
  return (
    <ol aria-label={t("steps")} className="grid max-w-2xl grid-cols-[1.35fr_1fr_1fr_1fr] gap-2">
      {STEPS.map((step, i) => (
        <li
          key={step}
          aria-current={i === now ? "step" : undefined}
          className={cn(
            "flex flex-col gap-1.5 text-base leading-5",
            i === now ? "font-bold text-primary" : i < now ? "font-medium" : "font-medium text-muted-foreground",
          )}
        >
          <span aria-hidden="true" className={cn("h-1.5 rounded-full", i <= now ? "bg-primary" : "bg-border")} />
          {t(`step.${step}`)}
        </li>
      ))}
    </ol>
  );
}

/** The heading of a step takes the focus, so that a screen reader says where one is now. */
export function StepTitle({ children }: { children: React.ReactNode }) {
  const ref = React.useRef<HTMLHeadingElement>(null);
  React.useEffect(() => {
    ref.current?.focus({ preventScroll: true });
  }, []);
  return (
    <h1 ref={ref} tabIndex={-1} className={STEP_TITLE}>
      {children}
    </h1>
  );
}

export function Field({
  label,
  hint,
  optional,
  children,
}: {
  label: string;
  hint?: string;
  optional?: boolean;
  children: React.ReactNode;
}) {
  const t = useTranslations("signup");
  return (
    <label className="block space-y-1.5">
      <span className="block text-base font-semibold">
        {label}
        {optional && <span className="font-normal text-muted-foreground"> ({t("optional")})</span>}
      </span>
      {children}
      {hint && <span className="block text-base text-muted-foreground">{hint}</span>}
    </label>
  );
}

/** A few answers beside each other. */
export function Segments({
  id,
  label,
  hint,
  options,
  isOn,
  onPick,
  invalid,
  columns,
}: {
  id?: string;
  label: string;
  hint?: string;
  options: { value: string; label: string }[];
  isOn: (value: string) => boolean;
  onPick: (value: string) => void;
  invalid?: boolean;
  columns?: string;
}) {
  return (
    <fieldset id={id} tabIndex={id ? -1 : undefined} className="space-y-1.5 focus:outline-none">
      <legend className="pb-1.5 text-base font-semibold">{label}</legend>
      <div className={cn("grid gap-2", columns ?? "grid-cols-3")}>
        {options.map((o) => {
          const on = isOn(o.value);
          return (
            <button
              key={o.value}
              type="button"
              aria-pressed={on}
              onClick={() => onPick(o.value)}
              className={cn(
                "min-h-13 break-words rounded-[10px] px-2 text-base font-semibold leading-5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                on
                  ? "border-2 border-primary bg-accent"
                  : invalid
                    ? "border-2 border-destructive bg-background"
                    : "border border-input bg-background hover:border-primary",
              )}
            >
              {o.label}
            </button>
          );
        })}
      </div>
      {hint && <p className="text-base text-muted-foreground">{hint}</p>}
    </fieldset>
  );
}

/** Two answers of which one is chosen at once, with its meaning below. */
export function BigChoice({
  title,
  text,
  on,
  onPick,
}: {
  title: string;
  text?: string;
  on: boolean;
  onPick: () => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onPick}
      className={cn(
        "flex min-h-19 w-full items-center gap-3.5 rounded-xl border-2 px-4 py-3 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        on ? "border-primary bg-accent" : "border-input bg-background hover:border-primary",
      )}
    >
      <span
        aria-hidden="true"
        className={cn("h-6.5 w-6.5 shrink-0 rounded-full bg-white", on ? "border-8 border-primary" : "border-2 border-[#78716c]")}
      />
      <span className="min-w-0">
        <span className="block break-words text-lg font-bold leading-6">{title}</span>
        {text && <span className="block break-words text-base text-muted-foreground">{text}</span>}
      </span>
    </button>
  );
}

export function Problem({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <p
      role="alert"
      className="flex items-start gap-2.5 rounded-[10px] border-2 border-destructive bg-background p-3 text-base font-semibold"
    >
      <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-destructive" aria-hidden="true" />
      <span className="min-w-0 break-words">{text}</span>
    </p>
  );
}

/** "Back" and the next step, always in reach at the bottom of a phone. */
export function StepButtons({
  next,
  onNext,
  onBack,
  busy,
  problem,
  className,
}: {
  next: string;
  onNext: () => void;
  onBack?: () => void;
  busy?: boolean;
  problem: string | null;
  className?: string;
}) {
  const t = useTranslations("signup");
  return (
    <div
      className={cn(
        "sticky bottom-0 z-10 -mx-4 space-y-3 border-t border-border bg-background px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 sm:-mx-6 sm:px-6 lg:static lg:mx-0 lg:border-0 lg:px-0",
        className,
      )}
    >
      <Problem text={problem} />
      <div className={cn("grid gap-2.5", onBack ? "grid-cols-[6rem_minmax(0,1fr)]" : "grid-cols-1")}>
        {onBack && (
          <button type="button" onClick={onBack} disabled={busy} className={cn(LINE_BUTTON, "px-2")}>
            {t("back")}
          </button>
        )}
        <button type="button" onClick={onNext} disabled={busy} className={MAIN_BUTTON}>
          {next}
        </button>
      </div>
    </div>
  );
}

export function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-border py-2.5">
      <dt className="shrink-0 text-muted-foreground">{label}</dt>
      <dd className="min-w-0 break-words text-right text-[17px] font-bold">{children}</dd>
    </div>
  );
}
