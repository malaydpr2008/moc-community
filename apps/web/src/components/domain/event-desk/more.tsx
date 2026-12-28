"use client";

import { Award, CalendarDays, Clock, Eye, LayoutGrid, LayoutTemplate, Library, Monitor, Settings, ShieldCheck, UserRound, Users, type LucideIcon } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { Go, OpenRow, PageHead, PART, Rows } from "@/components/domain/event-desk/bits";
import { Badge, deskLinks } from "@/components/domain/event-desk/frame";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";

interface Line {
  key: string;
  href: string;
  icon: LucideIcon;
  count?: number;
}

function Lines({ title, lines }: { title: string; lines: readonly Line[] }) {
  const t = useTranslations("desk.more");
  if (!lines.length) return null;
  return (
    <section>
      <h2 className={PART}>{title}</h2>
      <Rows>
        {lines.map((l) => (
          <OpenRow
            key={l.key}
            href={l.href}
            title={t(`line.${l.key}`)}
            before={<l.icon className="h-6 w-6 shrink-0" aria-hidden="true" />}
            after={<Badge n={l.count} />}
          >
            {t(`sub.${l.key}`)}
          </OpenRow>
        ))}
      </Rows>
    </section>
  );
}

/** On a phone: everything that does not fit in the bar below, for this event and for the website. */
export function MorePage() {
  const t = useTranslations("desk.more");
  const desk = useEventDesk();
  const { slug, may } = desk;
  const event: Line[] = [
    ...deskLinks(desk).filter((l) => l.part !== "main" || ["winners", "paperwork", "files"].includes(l.key)),
    { key: "screen", href: `/events/${slug}/monitor`, icon: Monitor },
  ];
  // The settings are asked for most often, so they stand on top here.
  event.sort((a, b) => Number(b.key === "settings") - Number(a.key === "settings"));
  const site: (Line & { show: boolean })[] = [
    { key: "members", href: "/work/members", icon: Users, show: may.own },
    { key: "teams", href: "/work/teams", icon: UserRound, show: true },
    { key: "roles", href: "/work/people", icon: ShieldCheck, show: may.own },
    { key: "conflicts", href: "/work/conflicts", icon: Clock, show: may.own },
    { key: "library", href: "/work/library", icon: Library, show: may.manage },
    { key: "shapes", href: "/work/brackets", icon: LayoutGrid, show: may.manage },
    { key: "record", href: "/work/settings/volunteer-record", icon: Award, show: may.own },
    { key: "events", href: "/work/events", icon: CalendarDays, show: true },
    { key: "front", href: "/work/settings/front-page", icon: LayoutTemplate, show: may.own },
    { key: "site", href: "/work/settings/site", icon: Settings, show: may.own },
  ];
  return (
    <div className="space-y-5">
      <PageHead title={t("title")} />
      <Go href={`/events/${slug}`} icon={Eye} className="w-full sm:w-auto">
        {t("asVisitor")}
      </Go>
      <Lines title={t("event")} lines={event} />
      <Lines title={t("site")} lines={site.filter((l) => l.show)} />
    </div>
  );
}
