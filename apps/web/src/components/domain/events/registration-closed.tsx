"use client";

import { CalendarX } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { hasPassed } from "@/lib/events/intake";

/** Spec 028 (US3): says that registration is closed, and since when. Nothing while it is open. */
export function RegistrationClosed({ closesAt }: { closesAt: string | null | undefined }) {
  const t = useTranslations("intake");
  const locale = useLocale();
  if (!closesAt || !hasPassed(closesAt)) return null;
  const time = new Date(closesAt).toLocaleString(locale === "hi" ? "hi-IN" : "en-IN", {
    day: "numeric",
    month: "long",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
  return (
    <p className="mt-3 flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-base text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
      <CalendarX className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
      <span>
        <strong className="block font-bold">{t("registrationClosed")}</strong>
        {t("closedOnLabel", { time })}
      </span>
    </p>
  );
}
