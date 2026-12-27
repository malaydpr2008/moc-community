"use client";

import * as React from "react";
import {
  BarChart3,
  Briefcase,
  CalendarDays,
  ChevronDown,
  ChevronLeft,
  Clock,
  Home,
  Info,
  LayoutList,
  ListChecks,
  LogOut,
  Menu,
  Newspaper,
  Search,
  Trophy,
  User,
  Users,
  type LucideIcon,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { Link, usePathname, useRouter } from "@/i18n/routing";
import { cn } from "@/lib/utils";
import {
  activeNavKey,
  backHref,
  buildNavigation,
  eventSlugOf,
  isActivePath,
  showSyncBadge,
  type NavEvent,
  type NavItem,
  type NavKey,
} from "@/lib/nav";
import { siteInitials, siteName } from "@/lib/site/shared";
import { BellButton } from "@/components/domain/alerts/bell";
import { LiveStrip } from "@/components/domain/alerts/live-strip";
import { useMyAlerts } from "@/components/domain/alerts/use-my-alerts";
import { useAuth } from "@/components/domain/auth-provider";
import { ControlButton } from "@/components/domain/control/control-button";
import { BackLink, useTrail } from "@/components/domain/way-back";
import { cameFromMany } from "@/lib/way-back";
import { useSite } from "@/components/domain/site-provider";
import { useSync } from "@/components/domain/sync-provider";
import { SyncStatusPill } from "@/components/domain/sync-status-pill";
import { SyncDrawer } from "@/components/domain/sync-drawer";
import { LanguageToggle } from "@/components/domain/language-toggle";
import { ThemeToggle } from "@/components/domain/theme-toggle";
import { SiteFooter } from "@/components/domain/site-footer";
import { GREEN, WhatsAppPageLink } from "@/components/domain/site/whatsapp";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { deskSlug } from "@/lib/event-desk";
import { pickField } from "@/lib/pick";

const ICONS: Record<NavKey, LucideIcon> = {
  home: Home,
  event: Home,
  participants: Users,
  schedule: Clock,
  news: Newspaper,
  results: Trophy,
  info: LayoutList,
  events: CalendarDays,
  allEvents: CalendarDays,
  stats: BarChart3,
  about: Info,
  members: Search,
  me: User,
  myEntries: ListChecks,
  winners: Trophy,
  workspace: Briefcase,
};

function SiteLogo({ className }: { className?: string }) {
  const { site } = useSite();
  const locale = useLocale();
  if (site.logoUrl) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={site.logoUrl}
        alt=""
        width={44}
        height={44}
        className={cn("h-11 w-11 shrink-0 object-contain", className)}
      />
    );
  }
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary text-xs font-extrabold tracking-tight text-primary-foreground shadow-xs",
        className,
      )}
    >
      {siteInitials(site, locale)}
    </span>
  );
}

function ProfileMenu({ items }: { items: NavItem[] }) {
  const t = useTranslations("nav");
  const { session, logout } = useAuth();
  const router = useRouter();
  const [open, setOpen] = React.useState(false);
  const ref = React.useRef<HTMLDivElement>(null);
  const pathname = usePathname();

  React.useEffect(() => setOpen(false), [pathname]);

  React.useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const profile = session.profile;
  const name = profile?.full_name || t("me");
  const avatar = profile?.avatar_url ?? null;

  const handleSignOut = async () => {
    setOpen(false);
    const redirect = await logout();
    if (redirect) window.location.assign(redirect);
    else router.replace("/");
  };

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={t("profileMenu")}
        className="flex h-12 items-center gap-2 rounded-lg px-2 text-base font-semibold hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {avatar ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={avatar} alt="" className="h-8 w-8 rounded-full object-cover" />
        ) : (
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-secondary text-xs font-bold">
            {Array.from(name)[0]?.toUpperCase()}
          </span>
        )}
        <span className="max-w-40 truncate">{name}</span>
        <ChevronDown className="h-4 w-4 text-muted-foreground" />
      </button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 top-13 z-50 w-64 rounded-xl border border-border bg-card p-1.5 shadow-lg"
        >
          <p className="truncate px-3 py-2 text-base font-bold">{name}</p>
          {items.map((item) => {
            const Icon = ICONS[item.key];
            return (
              <Link
                key={item.key}
                href={item.href}
                role="menuitem"
                className="flex min-h-12 items-center gap-2.5 rounded-lg px-3 text-base font-medium hover:bg-secondary"
              >
                <Icon className="h-4 w-4 text-muted-foreground" />
                {t(item.key)}
              </Link>
            );
          })}
          <div className="flex min-h-12 items-center justify-between gap-2 px-3 text-base font-medium">
            {t("darkMode")}
            <ThemeToggle />
          </div>
          <button
            type="button"
            role="menuitem"
            onClick={() => void handleSignOut()}
            className="flex min-h-12 w-full items-center gap-2.5 rounded-lg px-3 text-base font-medium text-destructive hover:bg-secondary"
          >
            <LogOut className="h-4 w-4" />
            {t("signOut")}
          </button>
        </div>
      )}
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  useTrail();
  const locale = useLocale();
  const tNav = useTranslations("nav");
  const tSync = useTranslations("sync");
  const { session } = useAuth();
  const { site, current, viewed } = useSite();
  const { isOnline, authExpired, pendingCount, leftHere } = useSync();
  const alerts = useMyAlerts();
  const [drawerOpen, setDrawerOpen] = React.useState(false);
  const [moreOpen, setMoreOpen] = React.useState(false);

  React.useEffect(() => setMoreOpen(false), [pathname]);

  // The event on the screen, else the current one (spec 038, FR-001 and FR-004).
  const slugHere = eventSlugOf(pathname);
  const currentSlug = current?.festival?.slug ?? null;
  const shown =
    slugHere && viewed?.slug === slugHere && slugHere !== currentSlug
      ? { slug: slugHere, title: pickField(locale, viewed, "title"), sections: viewed.sections }
      : currentSlug
        ? {
            slug: currentSlug,
            title: pickField(locale, current?.festival, "title"),
            sections: current?.sections ?? null,
          }
        : null;
  const event: NavEvent | null = shown
    ? { slug: shown.slug, isCurrent: shown.slug === currentSlug, sections: shown.sections }
    : null;

  const nav = buildNavigation({
    event,
    signedIn: session.authenticated,
    isStaff: session.has_workspace_access,
  });
  const active = activeNavKey(pathname, event);
  const back = backHref(pathname, event);
  const Back = cameFromMany(pathname) ? BackLink : Link;
  const syncVisible = showSyncBadge({
    isOnline,
    // A save on its way is not "left": the badge must not flash with every tap.
    leftCount: leftHere,
  });
  const inWork = isActivePath(pathname, "/work");
  // One event in the workspace has its own bar, menu and phone bar, from edge to edge (spec 039).
  const desk = deskSlug(pathname) !== null;
  // The steps of the registration have their own buttons there.
  const registering = pathname.endsWith("/digitize");
  // The name of the site comes first. Only an event that is not the current one is named under it.
  const otherEvent = !inWork && event && !event.isCurrent ? shown?.title : "";
  const width = desk ? "max-w-none" : inWork || pathname.includes("/bracket/") ? "max-w-7xl" : "max-w-6xl";
  const label = (item: NavItem) =>
    item.key === "me" && !session.authenticated ? tNav("signIn") : tNav(item.key);
  const more = [
    ...nav.more,
    ...nav.profile.filter((i) => i.key !== "me" && !nav.more.some((m) => m.key === i.key)),
  ];

  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <header className="sticky top-0 z-40 border-b border-border bg-background print:hidden">
        <div className={cn("mx-auto flex min-h-14 items-center gap-2 pl-4 pr-1 sm:px-6 lg:min-h-17", width)}>
          {back && (
            <Back
              href={back}
              aria-label={tNav("back")}
              className="-ml-3 inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-lg hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:hidden"
            >
              <ChevronLeft className="h-6 w-6" aria-hidden="true" />
            </Back>
          )}
          <Link
            href="/"
            className="flex min-h-12 min-w-0 flex-1 items-center gap-2.5 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:max-w-sm lg:flex-none"
          >
            <SiteLogo className={back ? "hidden lg:flex" : undefined} />
            <span className="min-w-0 leading-tight">
              <span className={cn("text-base font-bold lg:text-lg", otherEvent ? "block truncate" : "line-clamp-2")}>
                {siteName(site, locale)}
              </span>
              {otherEvent && <span className="block truncate text-base text-muted-foreground">{otherEvent}</span>}
            </span>
          </Link>

          <nav aria-label={tNav("mainMenu")} className="ml-4 hidden flex-1 items-stretch lg:flex">
            {nav.main.map((item) => (
              <Link
                key={item.key}
                href={item.href}
                aria-current={active === item.key ? "page" : undefined}
                className={cn(
                  "inline-flex min-h-12 items-center border-b-[3px] border-t-[3px] border-t-transparent px-3.5 text-[17px]",
                  active === item.key
                    ? "border-b-primary font-bold text-primary"
                    : "border-b-transparent font-medium hover:text-primary",
                )}
              >
                {tNav(item.key)}
              </Link>
            ))}
          </nav>

          <div className="flex shrink-0 items-center gap-1">
            {syncVisible && <SyncStatusPill onClick={() => setDrawerOpen(true)} />}
            {/* With the bell and the sync dot there is no room on a phone: it is in the menu then. */}
            <div className={syncVisible && session.authenticated ? "hidden lg:block" : undefined}>
              <LanguageToggle />
            </div>
            <BellButton alerts={alerts} />
            {session.authenticated ? (
              <div className="hidden lg:block">
                <ProfileMenu items={nav.profile} />
              </div>
            ) : (
              <Link
                href="/auth/login"
                className="hidden min-h-12 items-center gap-2 rounded-lg px-3 text-base font-semibold hover:bg-secondary lg:inline-flex"
              >
                <User className="h-5 w-5" aria-hidden="true" />
                {tNav("signIn")}
              </Link>
            )}
            <button
              type="button"
              className="inline-flex h-12 w-12 items-center justify-center rounded-lg hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              aria-label={tNav("moreMenu")}
              onClick={() => setMoreOpen(true)}
            >
              <Menu className="h-6 w-6" aria-hidden="true" />
            </button>
          </div>
        </div>

        <LiveStrip items={alerts.items} width={width} />

        {!isOnline && (
          <div
            role="status"
            className="border-t border-stone-700 bg-stone-800 px-4 py-2 text-center text-base font-medium text-stone-100"
          >
            {tSync("offlineBanner")}
          </div>
        )}

        {isOnline && authExpired && pendingCount > 0 && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-center gap-2 border-t border-amber-300 bg-amber-50 px-4 text-base font-semibold text-amber-950"
          >
            <span>{tSync("authExpiredBanner", { count: pendingCount })}</span>
            <Link href="/auth/login" className="inline-flex min-h-12 items-center underline">
              {tSync("signInToSync")}
            </Link>
          </div>
        )}
      </header>

      <main
        className={cn(
          "mx-auto w-full flex-1 print:max-w-none print:px-0 print:py-0",
          desk ? "flex flex-col" : "px-4 py-5 sm:px-6 lg:py-8",
          width,
        )}
      >
        {children}
      </main>

      <div className={cn("print:hidden", registering && "hidden lg:block")}>
        <SiteFooter width={width} />
      </div>

      {/* Space so the phone bottom bar never covers the footer */}
      {!registering && <div aria-hidden="true" className="h-20 bg-secondary lg:hidden print:hidden" />}

      {!desk && <ControlButton />}

      <nav
        aria-label={tNav("phoneMenu")}
        hidden={registering || desk}
        className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-background lg:hidden print:hidden"
        style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
      >
        {/* Each place is as wide as its word needs, so five fit on a small phone. */}
        <div className="flex">
          {nav.bottom.map((item) => {
            const on = active === item.key;
            const Icon = ICONS[item.key];
            return (
              <Link
                key={item.key}
                href={item.href}
                aria-current={on ? "page" : undefined}
                className={cn(
                  "flex min-h-16 min-w-12 flex-auto flex-col items-center justify-center gap-0.5 border-t-[3px] text-sm",
                  on ? "border-primary font-bold text-primary" : "border-transparent font-medium text-muted-foreground",
                )}
              >
                <Icon className="h-6 w-6 shrink-0" aria-hidden="true" />
                <span className="whitespace-nowrap leading-tight">{label(item)}</span>
              </Link>
            );
          })}
        </div>
      </nav>

      <Sheet open={moreOpen} onOpenChange={setMoreOpen}>
        <SheetContent className="max-w-xs">
          <SheetHeader>
            <SheetTitle>{siteName(site, locale)}</SheetTitle>
          </SheetHeader>
          <nav aria-label={tNav("moreMenu")} className="flex flex-col gap-1">
            {!inWork && (
              <WhatsAppPageLink className={cn("mb-1 flex min-h-12 items-center gap-3 rounded-lg px-3 text-base font-bold", GREEN)} />
            )}
            {more.map((item) => {
              const Icon = ICONS[item.key];
              return (
                <Link
                  key={item.key}
                  href={item.href}
                  onClick={() => setMoreOpen(false)}
                  className="flex min-h-12 items-center gap-3 rounded-lg px-3 text-base font-semibold hover:bg-secondary"
                >
                  <Icon className="h-5 w-5 text-muted-foreground" aria-hidden="true" />
                  {tNav(item.key)}
                </Link>
              );
            })}
          </nav>
          <div className="mt-auto border-t border-border pt-2 text-base font-medium">
            <div className="flex min-h-12 items-center justify-between gap-2 lg:hidden">
              {tNav("language")}
              <LanguageToggle />
            </div>
            <div className="flex min-h-12 items-center justify-between gap-2">
              {tNav("darkMode")}
              <ThemeToggle />
            </div>
          </div>
        </SheetContent>
      </Sheet>

      <SyncDrawer open={drawerOpen} onOpenChange={setDrawerOpen} />
    </div>
  );
}
