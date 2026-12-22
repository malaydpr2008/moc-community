"use client";

import { MessageCircle, Phone } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { ChannelLink } from "@/components/domain/site/channel";
import { useSite } from "@/components/domain/site-provider";
import { Link } from "@/i18n/routing";
import { siteName, sitePlatformLine } from "@/lib/site/shared";
import { cn } from "@/lib/utils";

const digits = (phone: string) => phone.replace(/[^\d+]/g, "");

const LINK = "inline-flex min-h-12 items-center gap-2 text-base font-semibold hover:text-primary";

/** What this website is, who decides, and how to reach them (spec 015 FR-009, spec 036 FR-008). */
export function SiteFooter({ width }: { width?: string }) {
  const t = useTranslations("footer");
  const locale = useLocale();
  const { site } = useSite();
  const whatsapp = digits(site.whatsapp).replace(/^\+/, "");
  const platform = sitePlatformLine(site, locale);

  return (
    <footer className="bg-secondary">
      <div className={cn("mx-auto space-y-2 px-4 py-6 text-base sm:px-6", width)}>
        {platform && <p className="font-bold">{platform}</p>}
        <p className="text-muted-foreground">{t("organizerDecides")}</p>
        <nav aria-label={t("links")} className="flex flex-wrap items-center gap-x-6">
          <Link href="/about" className={LINK}>
            {t("about")}
          </Link>
          <Link href="/events" className={LINK}>
            {t("events")}
          </Link>
          <Link href="/stats" className={LINK}>
            {t("stats")}
          </Link>
          <ChannelLink className={LINK}>
            <MessageCircle className="h-5 w-5" aria-hidden="true" />
            {t("channel")}
          </ChannelLink>
          {site.contactPhone && (
            <a href={`tel:${digits(site.contactPhone)}`} className={LINK}>
              <Phone className="h-5 w-5" aria-hidden="true" />
              {site.contactPhone}
            </a>
          )}
          {whatsapp && (
            <a
              href={`https://wa.me/${whatsapp}`}
              target="_blank"
              rel="noopener noreferrer"
              className={LINK}
            >
              <MessageCircle className="h-5 w-5" aria-hidden="true" />
              {t("whatsapp")}
            </a>
          )}
        </nav>
        <p className="text-muted-foreground">
          © {new Date().getFullYear()} {siteName(site, locale)}
        </p>
      </div>
    </footer>
  );
}
