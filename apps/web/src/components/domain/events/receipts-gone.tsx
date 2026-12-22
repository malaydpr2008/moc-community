import { useTranslations } from "next-intl";

import { Link } from "@/i18n/routing";

/** Spec 034 (US4): what an old receipt or paid-list address shows. It names no person. */
export function ReceiptsGone({ staffSlug }: { staffSlug?: string }) {
  const t = useTranslations("receiptsGone");
  return (
    <div className="mx-auto max-w-xl space-y-4 rounded-2xl border border-border bg-card p-6 text-base">
      <h1 className="font-heading text-2xl font-bold">{t("title")}</h1>
      <p>{t(staffSlug ? "staffBody" : "body")}</p>
      <Link
        href={staffSlug ? `/work/events/${staffSlug}/paperwork` : "/me"}
        className="inline-flex min-h-12 items-center rounded-lg bg-primary px-5 text-base font-bold text-primary-foreground"
      >
        {t(staffSlug ? "openPapers" : "openProfile")}
      </Link>
    </div>
  );
}
