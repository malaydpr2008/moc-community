"use client";

import { HandHeart } from "lucide-react";
import { useTranslations } from "next-intl";

import { SECTION_TITLE } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";

/** The way to the Volunteer page, on the event page and in "Me". */
export function VolunteerBox({ slug }: { slug: string }) {
  const t = useTranslations("volunteer");
  return (
    <section className="space-y-3 rounded-[14px] border border-border p-4.5 print:hidden">
      <div>
        <h2 className={SECTION_TITLE}>{t("boxTitle")}</h2>
        <p>{t("boxText")}</p>
      </div>
      <Link
        href={`/events/${slug}/volunteer`}
        className="inline-flex min-h-13 w-full items-center justify-center gap-2.5 rounded-[10px] border-2 border-primary px-5 text-[17px] font-bold text-primary hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:w-auto"
      >
        <HandHeart className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t("boxButton")}
      </Link>
    </section>
  );
}
