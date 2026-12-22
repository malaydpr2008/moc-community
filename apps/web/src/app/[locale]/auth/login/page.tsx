"use client";

import { useSearchParams } from "next/navigation";
import { Mail } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { PAGE_TITLE } from "@/components/domain/site/plain-list";
import { Button } from "@/components/ui/button";

// Spec 007: members sign in only through the main site's shared account. Both buttons are plain links
// to the API's start address (a full page change): Google goes straight to Google, email opens the
// main site's email-code screen. Neither ever reaches this site as a password, a code or a Google key.
const ERRORS = {
  unavailable: "errorUnavailable",
  cancelled: "errorCancelled",
  failed: "errorFailed",
} as const;

function startHref(withProvider: "google" | "email", next: string, lang: string): string {
  const query = new URLSearchParams({ with: withProvider, next, lang });
  return `/api/v1/auth/start/?${query.toString()}`;
}

export default function LoginPage() {
  const t = useTranslations("auth");
  const locale = useLocale();
  const searchParams = useSearchParams();

  const rawNext = searchParams.get("next") || "/me";
  const nextPath = rawNext.startsWith("/") && !rawNext.startsWith("//") ? rawNext : "/me";
  const errorKey = ERRORS[searchParams.get("error") as keyof typeof ERRORS];

  return (
    <div className="mx-auto max-w-md space-y-5">
      <div className="space-y-2">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <p>{t("subtitle")}</p>
      </div>
      {errorKey && (
        <p role="alert" className="border-l-[3px] border-destructive pl-3 font-medium">
          {t(errorKey)}
        </p>
      )}
      <div className="space-y-3">
        <Button asChild className="min-h-13 w-full text-[17px]">
          <a href={startHref("google", nextPath, locale)}>{t("continueGoogle")}</a>
        </Button>
        <Button asChild variant="outline" className="min-h-13 w-full text-[17px]">
          <a href={startHref("email", nextPath, locale)}>
            <Mail className="h-5 w-5" aria-hidden="true" />
            {t("continueEmail")}
          </a>
        </Button>
        <p className="text-muted-foreground">{t("emailHint")}</p>
      </div>
    </div>
  );
}
