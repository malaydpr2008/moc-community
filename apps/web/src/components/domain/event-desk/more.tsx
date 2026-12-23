"use client";

import { Award, CalendarDays, Clock, Eye, LayoutGrid, Library, Monitor, Settings, ShieldCheck, UserRound, Users, type LucideIcon } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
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
  const { session } = useAuth();
  const { slug, may } = desk;
  const roles = session.profile?.roles ?? [];
  const event: Line[] = [
    ...deskLinks(desk).filter((l) => l.part !== "main" || l.key === "paperwork"),
    { key: "screen", href: `/events/${slug}/tv`, icon: Monitor },
  ];
  // The settings are asked for most often, so they stand on top here.
  event.sort((a, b) => Number(b.key === "settings") - Number(a.key === "settings"));
  const members = may.own || roles.some((r) => r.role === "ADMIN" || r.role === "MEMBER_MANAGER" || (r.role === "ORGANIZER" && !r.scope_festival_id));
  const site: (Line & { show: boolean })[] = [
    { key: "members", href: "/work/members", icon: Users, show: members },
    { key: "teams", href: "/work/teams", icon: UserRound, show: true },
    { key: "roles", href: "/work/people", icon: ShieldCheck, show: may.own },
    { key: "conflicts", href: "/work/conflicts", icon: Clock, show: may.own },
    { key: "library", href: "/work/library", icon: Library, show: may.manage },
    { key: "shapes", href: "/work/brackets", icon: LayoutGrid, show: may.manage },
    { key: "record", href: "/work/settings/volunteer-record", icon: Award, show: may.own },
    { key: "events", href: "/work/events", icon: CalendarDays, show: true },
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
