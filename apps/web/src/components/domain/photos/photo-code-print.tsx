"use client";

import { ArrowLeft, Printer } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { QrCode } from "@/components/domain/control/match-code";
import { useFestivalBundle } from "@/components/domain/event-site/use-festival-bundle";
import { DocumentHeader } from "@/components/domain/events/document-header";
import { BUTTON, DARK, LINE } from "@/components/domain/news/bits";
import { PAGE_TITLE } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";
import { photosPath } from "@/lib/events/entry-photos";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** One sheet for the whole event, to hang up in many places. The code is only the address of a public page. */
export function PhotoCodePrint({ slug }: { slug: string }) {
  const t = useTranslations("photos.poster");
  const locale = useLocale();
  const { bundle } = useFestivalBundle(slug);
  const title = bundle ? pickField(locale, bundle.festival, "title") : "";

  return (
    <div className="mx-auto max-w-xl space-y-5 pb-10 print:max-w-none print:p-0">
      <header className="space-y-3 print:hidden">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <p className="text-muted-foreground">{t("hint")}</p>
        <div className="grid gap-2 sm:grid-cols-2">
          <button type="button" onClick={() => window.print()} className={cn(BUTTON, DARK)}>
            <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("print")}
          </button>
          <Link href={`/work/events/${slug}/photos`} className={cn(BUTTON, LINE)}>
            <ArrowLeft className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("back")}
          </Link>
        </div>
      </header>
      <section className="flex flex-col items-center gap-4 rounded-xl border border-border bg-white p-5 text-center text-black print:gap-[8mm] print:border-0">
        <DocumentHeader slug={slug} lang={locale === "hi" ? "hi" : "en"} className="mb-0" />
        {title && <p className="break-words font-heading text-2xl font-extrabold leading-tight print:text-[34pt]">{title}</p>}
        <QrCode path={photosPath(locale, slug)} label={t("scan")} className="w-full max-w-80 print:w-[130mm] print:max-w-none" />
        <p className="font-heading text-xl font-bold leading-tight print:text-[26pt]">{t("scan")}</p>
        <ol className="space-y-1 text-left text-[17px] print:text-[18pt] print:leading-snug">
          {(["one", "two", "three"] as const).map((step, i) => (
            <li key={step}>
              {i + 1}. {t(step)}
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
