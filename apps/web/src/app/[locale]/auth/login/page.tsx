"use client";

import { useSearchParams } from "next/navigation";
import { Mail } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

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
    <Card className="mx-auto max-w-md">
      <CardHeader>
        <CardTitle className="text-xl">{t("title")}</CardTitle>
        <CardDescription>{t("subtitle")}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {errorKey && (
          <div
            role="alert"
            className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-200"
          >
            {t(errorKey)}
          </div>
        )}

        <Button asChild className="w-full">
          <a href={startHref("google", nextPath, locale)}>{t("continueGoogle")}</a>
        </Button>

        <Button asChild variant="outline" className="w-full">
          <a href={startHref("email", nextPath, locale)}>
            <Mail className="h-4 w-4" />
            {t("continueEmail")}
          </a>
        </Button>
        <p className="text-center text-xs text-muted-foreground">{t("emailHint")}</p>
      </CardContent>
    </Card>
  );
}
