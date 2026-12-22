"use client";

import { MessageCircle, Phone } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { Link } from "@/i18n/routing";
import { siteAbout, siteName, sitePlatformLine, siteTagline } from "@/lib/site/shared";
import { useSite } from "@/components/domain/site-provider";
import { LanguageToggle } from "@/components/domain/language-toggle";
import { ThemeToggle } from "@/components/domain/theme-toggle";

function firstSentence(text: string, max = 160): string {
  const clean = text.replace(/\s+/g, " ").trim();
  const end = clean.search(/[.!?।](\s|$)/);
  const sentence = end > 0 ? clean.slice(0, end + 1) : clean;
  return sentence.length <= max ? sentence : `${sentence.slice(0, max - 1).trimEnd()}…`;
}

function digits(phone: string): string {
  return phone.replace(/[^\d+]/g, "");
}

/** About line, contact (if set), language, dark mode and © (spec 015 US8 § 8, FR-009). */
export function SiteFooter() {
  const t = useTranslations("footer");
  const locale = useLocale();
  const { site } = useSite();
  const name = siteName(site, locale);
  const line = siteTagline(site, locale) || firstSentence(siteAbout(site, locale));
  const platformLine = sitePlatformLine(site, locale);
  const whatsapp = digits(site.whatsapp).replace(/^\+/, "");

  return (
    <footer className="border-t border-border bg-card">
      <div className="mx-auto grid max-w-7xl gap-6 px-4 py-8 sm:px-6 md:grid-cols-[2fr_1fr]">
        <div className="space-y-2">
          <p className="font-heading text-base font-extrabold">{name}</p>
          {line && <p className="max-w-xl text-sm text-muted-foreground">{line}</p>}
          {platformLine && <p className="max-w-xl text-base text-muted-foreground">{platformLine}</p>}
          <div className="flex flex-wrap gap-2 pt-1">
            {site.contactPhone && (
              <a
                href={`tel:${digits(site.contactPhone)}`}
                className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-border px-3 text-sm font-semibold hover:bg-secondary"
              >
                <Phone className="h-4 w-4" />
                {site.contactPhone}
              </a>
            )}
            {whatsapp && (
              <a
                href={`https://wa.me/${whatsapp}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-border px-3 text-sm font-semibold hover:bg-secondary"
              >
                <MessageCircle className="h-4 w-4" />
                {t("whatsapp")}
              </a>
            )}
          </div>
        </div>
        <div className="flex flex-col gap-3 md:items-end">
          <nav aria-label={t("links")} className="flex flex-wrap gap-x-4 gap-y-1 text-sm font-semibold">
            <Link href="/about" className="min-h-11 content-center hover:text-primary">
              {t("about")}
            </Link>
            <Link href="/events" className="min-h-11 content-center hover:text-primary">
              {t("events")}
            </Link>
            <Link href="/stats" className="min-h-11 content-center hover:text-primary">
              {t("stats")}
            </Link>
          </nav>
          <div className="flex items-center gap-2">
            <LanguageToggle />
            <ThemeToggle />
          </div>
          <p className="text-xs text-muted-foreground">
            © {new Date().getFullYear()} {name}
          </p>
        </div>
      </div>
    </footer>
  );
}
