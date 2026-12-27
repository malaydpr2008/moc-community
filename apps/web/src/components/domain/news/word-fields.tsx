"use client";

import type { NewsWord } from "@moc-community/api-client";
import { useTranslations } from "next-intl";
import * as React from "react";

import { INPUT } from "@/components/domain/news/bits";
import { BODY_MAX, emptyLanguages, HEADING_MAX, intoPlace, type Language, type Words } from "@/lib/events/news";
import { cn } from "@/lib/utils";

const LANGUAGES = [
  { lang: "en", name: "english" },
  { lang: "hi", name: "hindi" },
] as const;

export function LanguageSwitch({ lang, onLang }: { lang: Language; onLang: (lang: Language) => void }) {
  const t = useTranslations("bilingual");
  const tNews = useTranslations("news");
  return (
    <div role="group" aria-label={tNews("language")} className="grid grid-cols-2 gap-1 rounded-xl border border-border bg-card p-1">
      {LANGUAGES.map((one) => (
        <button
          key={one.lang}
          type="button"
          aria-pressed={one.lang === lang}
          onClick={() => onLang(one.lang)}
          className={cn(
            "min-h-12 rounded-lg px-2 text-base font-bold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
            one.lang === lang ? "bg-foreground text-background" : "hover:text-primary",
          )}
        >
          {t(one.name)}
        </button>
      ))}
    </div>
  );
}

/**
 * Heading and text in one language. `own` holds only what a person wrote; the rest is `base`. With `hint` those words
 * stand grey in the empty box, and are taken when nobody writes anything.
 */
export function WordFields({
  base,
  hint = false,
  own,
  onOwn,
  lang,
  onLang,
}: {
  base: Words;
  hint?: boolean;
  own: Partial<Words>;
  onOwn: (own: Partial<Words>) => void;
  lang: Language;
  onLang: (lang: Language) => void;
}) {
  const t = useTranslations("news");
  const field = (name: "heading" | "body"): NewsWord => (lang === "hi" ? `${name}_hi` : name);
  const value = (name: "heading" | "body") => own[field(name)] ?? (hint ? "" : base[field(name)]);
  const grey = (name: "heading" | "body") => (hint ? base[field(name)] : undefined);
  const write = (name: "heading" | "body", text: string) => {
    const next = { ...own, [field(name)]: text };
    if (hint && !text) delete next[field(name)];
    onOwn(next);
  };
  /** Hindi in the English box: it goes to its place, and the boxes go with it. */
  const leave = () => {
    const next = intoPlace(own);
    if (next.heading_hi === own.heading_hi && next.body_hi === own.body_hi) return;
    onOwn(next);
    onLang("hi");
  };
  return (
    <div className="space-y-3">
      <label className="block space-y-1.5">
        <span className="font-semibold">{t("heading")}</span>
        <textarea
          lang={lang}
          value={value("heading")}
          placeholder={grey("heading")}
          maxLength={HEADING_MAX}
          rows={2}
          onChange={(e) => write("heading", e.target.value.replace(/\n/g, " "))}
          onBlur={leave}
          className={cn(INPUT, "py-3 font-bold leading-6")}
        />
      </label>
      <label className="block space-y-1.5">
        <span className="font-semibold">{t("body")}</span>
        <textarea
          lang={lang}
          value={value("body")}
          placeholder={grey("body")}
          maxLength={BODY_MAX}
          rows={4}
          onChange={(e) => write("body", e.target.value)}
          onBlur={leave}
          className={cn(INPUT, "py-3 leading-6")}
        />
      </label>
    </div>
  );
}

/** A reminder, never a refusal: readers get the other language. */
export function EmptyLanguage({ words }: { words: Words }) {
  const t = useTranslations("news");
  return emptyLanguages(words).map((lang) => (
    <p key={lang} className="text-muted-foreground">
      {t(`empty.${lang}`)}
    </p>
  ));
}
