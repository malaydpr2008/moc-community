"use client";

import { useTranslations } from "next-intl";
import type { FestivalSections } from "@moc-community/api-client";

import { Link, usePathname } from "@/i18n/routing";
import { cn } from "@/lib/utils";

/** Spec 026 / 022: public event menu with Participants first (Participants, Games & Lists, Winners, Info). */
export const EVENT_SECTIONS = ["winners", "info"] as const;
export type EventSection = (typeof EVENT_SECTIONS)[number];

export function EventMenu({ slug, sections }: { slug: string; sections: FestivalSections | null }) {
  const t = useTranslations("site.sections");
  const pathname = usePathname();
  const base = `/events/${slug}`;
  const items = [
    { key: "participants", href: `${base}/participants` },
    { key: "games", href: base },
    ...EVENT_SECTIONS.filter((s) => sections?.[s]).map((s) => ({ key: s, href: `${base}/${s}` })),
  ];
  if (items.length < 2) return null;

  return (
    <nav aria-label={t("menu")} className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
      <ul className="flex min-w-max gap-1 border-b border-border">
        {items.map((item) => {
          const active =
            item.key === "games"
              ? pathname === base ||
                pathname.startsWith(`${base}/activities/`) ||
                pathname.startsWith(`${base}/bracket/`)
              : pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <li key={item.key}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "inline-flex min-h-12 items-center border-b-2 px-4 text-base font-semibold transition-colors",
                  active
                    ? "border-primary text-primary"
                    : "border-transparent text-muted-foreground hover:text-foreground",
                )}
              >
                {t(item.key)}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
