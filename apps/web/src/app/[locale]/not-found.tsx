import { getTranslations } from "next-intl/server";

import { HERO_BUTTON, PAGE_TITLE, TextLink } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";
import { cn } from "@/lib/utils";

export default async function NotFoundPage() {
  const t = await getTranslations("notFound");
  return (
    <div className="max-w-xl space-y-4">
      <h1 className={PAGE_TITLE}>{t("title")}</h1>
      <p>{t("body")}</p>
      <div className="flex flex-col items-start gap-2">
        <Link href="/" className={cn(HERO_BUTTON, "bg-primary text-primary-foreground hover:bg-primary-strong")}>
          {t("home")}
        </Link>
        <TextLink href="/events">{t("events")}</TextLink>
      </div>
    </div>
  );
}
