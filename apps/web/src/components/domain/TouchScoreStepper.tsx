"use client";

import { Minus, Plus } from "lucide-react";

interface TouchScoreStepperProps {
  label: string;
  value: number;
  onChange: (next: number) => void;
  highlight?: boolean;
}

export function TouchScoreStepper({
  label,
  value,
  onChange,
  highlight = false,
}: TouchScoreStepperProps) {
  return (
    <div
      className={`flex flex-col items-center justify-between rounded-xl border p-4 shadow-xs ${
        highlight
          ? "border-emerald-400 bg-emerald-50/50 dark:border-emerald-700 dark:bg-emerald-950/30"
          : "border-border bg-card"
      }`}
    >
      <div className="mb-3 line-clamp-1 text-center text-sm font-bold text-foreground">
        {label}
      </div>

      <div className="my-2 font-heading text-5xl font-extrabold text-foreground tabular-nums">
        {value}
      </div>

      <div className="mt-3 flex items-center gap-3">
        <button
          type="button"
          onClick={() => onChange(Math.max(0, value - 1))}
          aria-label={`Decrease ${label}`}
          className="flex h-14 w-14 items-center justify-center rounded-xl border border-border bg-muted text-foreground active:scale-95"
        >
          <Minus className="h-6 w-6" />
        </button>
        <button
          type="button"
          onClick={() => onChange(value + 1)}
          aria-label={`Increase ${label}`}
          className="flex h-14 w-14 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-xs active:scale-95"
        >
          <Plus className="h-6 w-6" />
        </button>
      </div>
    </div>
  );
}
