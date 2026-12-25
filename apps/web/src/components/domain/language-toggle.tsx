"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";

import { usePathname, useRouter } from "@/i18n/routing";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function LanguageToggle() {
  const locale = useLocale();
  const router = useRouter();
  const pathname = usePathname();
  const t = useTranslations("language");

  const nextLocale = locale === "en" ? "hi" : "en";

  const handleToggle = () => {
    // Keep what is after `#` (a section) and `?` (a tab): the page is the same one.
    const { search, hash } = window.location;
    router.replace(`${pathname}${search}${hash}`, { locale: nextLocale });
  };

  return (
    <Button
      type="button"
      variant="ghost"
      onClick={handleToggle}
      aria-label={t("toggleLabel")}
      // The Hindi letters of the phone itself: for this one word an English page would load a font of 120 kB.
      className={cn("h-12 min-w-12 shrink-0 px-2 text-base font-semibold", nextLocale === "hi" && "[font-family:system-ui,sans-serif]")}
    >
      {t("switchTo")}
    </Button>
  );
}
