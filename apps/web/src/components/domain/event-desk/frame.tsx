"use client";

import {
  Award,
  Bell,
  CalendarDays,
  ChevronLeft,
  Eye,
  FileSpreadsheet,
  HandHeart,
  House,
  Medal,
  Menu,
  Newspaper,
  Printer,
  Search,
  Settings,
  SlidersHorizontal,
  Trophy,
  UserCog,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { Go, Mark } from "@/components/domain/event-desk/bits";
import { FindBox } from "@/components/domain/event-desk/find-box";
import { EventDeskProvider, useEventDesk, type EventDesk } from "@/components/domain/event-desk/use-event-desk";
import { BUTTON, DARK, DONE, PROBLEM } from "@/components/domain/news/bits";
import { Link, usePathname } from "@/i18n/routing";
import { deskHref, deskPlace, deskSlug, readDesk } from "@/lib/event-desk";
import { formatDateRange } from "@/lib/events/dates";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const FOCUS = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

export interface DeskLink {
  key: string;
  href: string;
  icon: LucideIcon;
  count?: number;
  part: "main" | "team" | "once";
}

/** The menu of this event, for this person. Hiding is a courtesy; the server refuses by itself. */
export function deskLinks(desk: EventDesk): DeskLink[] {
  const { slug, may } = desk;
  const page = (name: string) => `/work/events/${slug}/${name}`;
  const all: (DeskLink & { show?: boolean })[] = [
    { key: "today", href: deskHref(slug), icon: House, part: "main" },
    { key: "entries", href: deskHref(slug, "entries"), icon: Users, count: desk.waiting.all, part: "main", show: may.manage },
    { key: "games", href: deskHref(slug, "games"), icon: Trophy, part: "main" },
    { key: "winners", href: deskHref(slug, "winners"), icon: Award, part: "main", show: may.results },
    { key: "files", href: deskHref(slug, "files"), icon: FileSpreadsheet, part: "main", show: may.manage },
    { key: "schedule", href: deskHref(slug, "schedule"), icon: CalendarDays, part: "main" },
    { key: "paperwork", href: page("paperwork"), icon: Printer, part: "main", show: may.manage },
    { key: "volunteers", href: page("volunteers"), icon: HandHeart, count: desk.volunteers ?? 0, part: "team", show: may.manage },
    { key: "admins", href: page("admins"), icon: UserCog, part: "team", show: may.own },
    { key: "news", href: page("news"), icon: Newspaper, count: desk.news ?? 0, part: "team", show: desk.news !== null },
    { key: "notices", href: `/events/${slug}/info`, icon: Bell, part: "team", show: may.manage },
    { key: "awards", href: page("awards"), icon: Medal, part: "team", show: may.manage },
    { key: "settings", href: deskHref(slug, "settings"), icon: Settings, part: "once", show: may.manage },
  ];
  return all.filter((x) => x.show !== false);
}

export function Badge({ n }: { n?: number }) {
  if (!n) return null;
  return (
    <span className="inline-flex h-7 min-w-7 shrink-0 items-center justify-center rounded-md bg-primary px-1.5 text-base font-bold tabular-nums text-primary-foreground">
      {n > 99 ? "99+" : n}
    </span>
  );
}

function SideMenu({ links, place }: { links: DeskLink[]; place: string }) {
  const t = useTranslations("desk");
  const desk = useEventDesk();
  const row = (link: DeskLink) => (
    <Link
      key={link.key}
      href={link.href}
      aria-current={place === link.key ? "page" : undefined}
      className={cn(
        "flex min-h-12 items-center gap-3 rounded-[10px] px-3 hover:bg-border/60",
        FOCUS,
        place === link.key ? "bg-border font-bold" : "font-medium",
      )}
    >
      <link.icon className="h-[22px] w-[22px] shrink-0" aria-hidden="true" />
      <span className="min-w-0 flex-1 break-words leading-5">{t(`menu.${link.key}`)}</span>
      <Badge n={link.count} />
    </Link>
  );
  const part = (name: DeskLink["part"]) => links.filter((l) => l.part === name);
  return (
    <nav
      aria-label={t("menu.label")}
      className="hidden w-[232px] shrink-0 flex-col gap-0.5 bg-secondary px-3 py-5 lg:flex print:hidden"
    >
      {desk.may.control && (
        <Link href={`/work/events/${desk.slug}/control`} className={cn(BUTTON, DARK, "mb-2.5")}>
          <SlidersHorizontal className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("control")}
        </Link>
      )}
      {part("main").map(row)}
      {(["team", "once"] as const).map(
        (name) =>
          part(name).length > 0 && (
            <React.Fragment key={name}>
              <span className="mx-3 mb-0.5 mt-3.5 text-muted-foreground">{t(`menu.${name}`)}</span>
              {part(name).map(row)}
            </React.Fragment>
          ),
      )}
    </nav>
  );
}

function PhoneBar({ links, place }: { links: DeskLink[]; place: string }) {
  const t = useTranslations("desk");
  const desk = useEventDesk();
  const main = links.filter((l) => ["today", "entries", "games", "schedule"].includes(l.key));
  const rest = links.filter((l) => !main.includes(l));
  const more: DeskLink = {
    key: "more",
    href: deskHref(desk.slug, "more"),
    icon: Menu,
    part: "main",
    count: rest.reduce((n, l) => n + (l.count ?? 0), 0),
  };
  const lit = main.some((l) => l.key === place) ? place : "more";
  return (
    <nav
      aria-label={t("menu.label")}
      className="fixed inset-x-0 bottom-0 z-40 flex border-t border-border bg-background lg:hidden print:hidden"
      style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
    >
      {[...main, more].map((link) => (
        <Link
          key={link.key}
          href={link.href}
          aria-current={lit === link.key ? "page" : undefined}
          className={cn(
            "relative flex min-h-16 min-w-12 flex-auto flex-col items-center justify-center gap-0.5 border-t-[3px] text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
            lit === link.key ? "border-primary font-bold text-primary" : "border-transparent font-medium text-muted-foreground",
          )}
        >
          <span className="relative">
            <link.icon className="h-6 w-6" aria-hidden="true" />
            {Boolean(link.count) && (
              <span className="absolute -right-3.5 -top-1.5 min-w-5 rounded-full bg-primary px-1 text-center text-sm font-bold leading-5 text-primary-foreground">
                {link.count}
              </span>
            )}
          </span>
          <span className="whitespace-nowrap leading-tight">{t(`menu.${link.key}`)}</span>
        </Link>
      ))}
    </nav>
  );
}

function EventBar() {
  const t = useTranslations("desk");
  const locale = useLocale();
  const desk = useEventDesk();
  const [finding, setFinding] = React.useState(false);
  const { festival, slug } = desk;
  const pathname = usePathname();
  React.useEffect(() => setFinding(false), [pathname]);
  if (!festival) return null;
  const icon = cn("inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-[10px]", FOCUS);
  return (
    <div className="border-b border-border px-4 py-1.5 sm:px-6 lg:px-8 lg:py-3 print:hidden">
      <div className="flex items-center gap-2 lg:gap-3">
        <Link href="/work" aria-label={t("backToWork")} className={cn(icon, "-ml-3.5 hover:bg-secondary")}>
          <ChevronLeft className="h-6 w-6" aria-hidden="true" />
        </Link>
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3">
          <Link
            href={deskHref(slug)}
            className={cn("flex min-h-12 min-w-0 items-center rounded font-heading text-[17px] font-bold leading-6 lg:text-[22px] lg:leading-7", FOCUS)}
          >
            <span className="line-clamp-2 min-w-0 break-words">{pickField(locale, festival, "title")}</span>
          </Link>
          <span className="hidden text-muted-foreground lg:inline">
            {formatDateRange(locale, festival.start_date, festival.end_date)}
          </span>
          <span className="hidden lg:inline">
            <Mark mood={festival.is_published ? "ok" : "warn"}>{t(festival.is_published ? "seen" : "hidden")}</Mark>
          </span>
        </div>
        <div className="hidden w-[300px] shrink lg:block">
          <FindBox />
        </div>
        <Go href={`/events/${slug}`} icon={Eye} className="hidden shrink-0 lg:inline-flex">
          {t("public")}
        </Go>
        <button
          type="button"
          aria-expanded={finding}
          aria-label={t(finding ? "find.close" : "find.label")}
          onClick={() => setFinding((v) => !v)}
          className={cn(icon, "hover:bg-secondary lg:hidden")}
        >
          {finding ? <X className="h-6 w-6" aria-hidden="true" /> : <Search className="h-6 w-6" aria-hidden="true" />}
        </button>
        {desk.may.control && (
          <Link href={`/work/events/${slug}/control`} aria-label={t("control")} className={cn(icon, "bg-foreground text-background lg:hidden")}>
            <SlidersHorizontal className="h-6 w-6" aria-hidden="true" />
          </Link>
        )}
      </div>
      {finding && (
        <div className="pb-2 pt-1 lg:hidden">
          <FindBox focus onDone={() => setFinding(false)} />
        </div>
      )}
    </div>
  );
}

function Said() {
  const { said, say } = useEventDesk();
  const t = useTranslations("desk");
  const box = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    if (said) box.current?.scrollIntoView({ block: "nearest" });
  }, [said]);
  if (!said) return null;
  return (
    <div ref={box} role={said.bad ? "alert" : "status"} className={cn(said.bad ? PROBLEM : DONE, "mb-4 flex scroll-mt-20 items-center gap-2 py-1.5 print:hidden")}>
      <span className="min-w-0 flex-1 break-words py-1.5">{said.text}</span>
      <button type="button" onClick={() => say(null)} aria-label={t("close")} className={cn("inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-lg", FOCUS)}>
        <X className="h-5 w-5" aria-hidden="true" />
      </button>
    </div>
  );
}

function Around({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const search = useSearchParams();
  const desk = useEventDesk();
  const links = deskLinks(desk);
  const view = readDesk(search);
  const place = deskPlace(pathname, view.page);
  const { say } = desk;
  // What was said belongs to the page where it was done.
  const here = `${pathname}?${view.page}/${view.game}/${view.part}/${view.entries}`;
  React.useEffect(() => say(null), [here, say]);
  return (
    <>
      <EventBar />
      <div className="flex flex-1">
        <SideMenu links={links} place={place} />
        <div className="min-w-0 flex-1 px-4 py-5 sm:px-6 lg:px-10 lg:py-6 print:p-0 [&_.desk-back]:hidden">
          <div className="mx-auto max-w-[1160px] print:max-w-none">
            <Said />
            {children}
          </div>
        </div>
      </div>
      <PhoneBar links={links} place={place} />
    </>
  );
}

/** Spec 039: the bar and the menu around every page of one event in the workspace. */
export function EventDeskFrame({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { session, isLoading } = useAuth();
  const slug = deskSlug(pathname);
  if (!slug) return children;
  // Whoever may not be here gets the answer of the page itself.
  if (isLoading || !session.authenticated || !session.has_workspace_access) {
    return <div className="mx-auto w-full max-w-7xl px-4 py-5 sm:px-6 lg:py-8">{children}</div>;
  }
  return (
    <EventDeskProvider key={slug} slug={slug}>
      <Around>{children}</Around>
    </EventDeskProvider>
  );
}
