"use client";

import { Search } from "lucide-react";
import * as React from "react";

import { INPUT } from "@/components/domain/news/bits";
import { cn } from "@/lib/utils";

export function SearchBox({ label, value, onChange }: { label: string; value: string; onChange: (text: string) => void }) {
  return (
    <label className="relative block">
      <Search className="pointer-events-none absolute left-3.5 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-label={label}
        placeholder={label}
        className={cn(INPUT, "min-h-13 pl-11")}
      />
    </label>
  );
}
