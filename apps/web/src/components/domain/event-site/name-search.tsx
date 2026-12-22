"use client";

import * as React from "react";
import { Search } from "lucide-react";
import { useTranslations } from "next-intl";

import { useRouter } from "@/i18n/routing";

/** "Is your name on the list?": opens the participants with what was typed. */
export function NameSearch({ slug }: { slug: string }) {
  const t = useTranslations("eventHome");
  const router = useRouter();
  const [typed, setTyped] = React.useState("");
  const base = `/events/${encodeURIComponent(slug)}/participants`;
  return (
    <form
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        const q = typed.trim();
        router.push(q ? `${base}?q=${encodeURIComponent(q)}` : base);
      }}
      className="flex min-h-13 items-center rounded-[10px] border border-input bg-background focus-within:ring-2 focus-within:ring-ring"
    >
      <input
        type="search"
        name="q"
        value={typed}
        onChange={(e) => setTyped(e.target.value)}
        aria-label={t("findName")}
        placeholder={t("findName")}
        autoComplete="off"
        enterKeyHint="search"
        className="min-h-12 min-w-0 flex-1 bg-transparent pl-4 text-[17px] outline-none placeholder:text-muted-foreground"
      />
      <button
        type="submit"
        aria-label={t("search")}
        className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-[10px] text-primary hover:bg-accent"
      >
        <Search className="h-6 w-6" aria-hidden="true" />
      </button>
    </form>
  );
}
