"use client";

import { Minus, Plus } from "lucide-react";
import { useTranslations } from "next-intl";

interface TouchScoreStepperProps {
  label: string;
  value: number;
  onChange: (next: number) => void;
  highlight?: boolean;
}

/** One side with its number. Two of them fit beside each other on a phone, and the plus is the largest button. */
export function TouchScoreStepper({ label, value, onChange, highlight = false }: TouchScoreStepperProps) {
  const t = useTranslations("scorer");
  return (
    <div
      className={`flex min-w-0 flex-col gap-2 rounded-xl border p-3 text-center ${
        highlight
          ? "border-emerald-400 bg-emerald-50/50 dark:border-emerald-700 dark:bg-emerald-950/30"
          : "border-border bg-card"
      }`}
    >
      <p className="flex min-h-12 items-center justify-center text-base leading-tight font-bold">
        <span className="line-clamp-2 min-w-0 break-words">{label}</span>
      </p>
      <p className="font-heading text-6xl font-extrabold tabular-nums">{value}</p>
      <button
        type="button"
        onClick={() => onChange(value + 1)}
        aria-label={t("oneMore", { name: label })}
        className="flex min-h-20 w-full items-center justify-center rounded-xl bg-primary text-primary-foreground active:scale-95"
      >
        <Plus className="h-9 w-9" strokeWidth={3} aria-hidden="true" />
      </button>
      <button
        type="button"
        disabled={!value}
        onClick={() => onChange(Math.max(0, value - 1))}
        aria-label={t("oneLess", { name: label })}
        className="flex min-h-12 w-full items-center justify-center rounded-xl border border-border bg-muted active:scale-95 disabled:opacity-40"
      >
        <Minus className="h-6 w-6" aria-hidden="true" />
      </button>
    </div>
  );
}
