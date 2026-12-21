"use client";

import * as React from "react";
import {
  BarChart3,
  Briefcase,
  CalendarDays,
  ChevronDown,
  Home,
  Info,
  ListChecks,
  LogIn,
  LogOut,
  Menu,
  Search,
  Star,
  Trophy,
  User,
  type LucideIcon,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { Link, usePathname, useRouter } from "@/i18n/routing";
import { cn } from "@/lib/utils";
import { buildNavigation, isActivePath, showSyncBadge, type NavItem, type NavKey } from "@/lib/nav";
import { siteInitials, siteName, siteShortName } from "@/lib/site/shared";
import { useAuth } from "@/components/domain/auth-provider";
import { useSite } from "@/components/domain/site-provider";
import { useSync } from "@/components/domain/sync-provider";
import { SyncStatusPill } from "@/components/domain/sync-status-pill";
import { SyncDrawer } from "@/components/domain/sync-drawer";
import { LanguageToggle } from "@/components/domain/language-toggle";
import { ThemeToggle } from "@/components/domain/theme-toggle";
import { SiteFooter } from "@/components/domain/site-footer";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { pickField, pickShortName } from "@/lib/pick";

const ICONS: Record<NavKey, LucideIcon> = {
  home: Home,
  currentEvent: Star,
  events: CalendarDays,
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
        width={36}
        height={36}
        className={cn("h-9 w-9 shrink-0 rounded-lg object-cover", className)}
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
        className="flex h-11 items-center gap-1.5 rounded-lg border border-border px-1.5 hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {avatar ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={avatar} alt="" className="h-8 w-8 rounded-full object-cover" />
        ) : (
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-secondary text-xs font-bold">
            {Array.from(name)[0]?.toUpperCase()}
          </span>
        )}
        <ChevronDown className="h-4 w-4 text-muted-foreground" />
      </button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 top-12 z-50 w-60 rounded-xl border border-border bg-card p-1.5 shadow-lg"
        >
          <p className="truncate px-3 py-2 text-sm font-bold">{name}</p>
          {items.map((item) => {
            const Icon = ICONS[item.key];
            return (
              <Link
                key={item.key}
                href={item.href}
                role="menuitem"
                className="flex min-h-11 items-center gap-2.5 rounded-lg px-3 text-sm font-medium hover:bg-secondary"
              >
                <Icon className="h-4 w-4 text-muted-foreground" />
                {t(item.key)}
              </Link>
            );
          })}
          <div className="flex min-h-11 items-center justify-between gap-2 px-3 text-sm font-medium">
            {t("darkMode")}
            <ThemeToggle />
          </div>
          <button
            type="button"
            role="menuitem"
            onClick={() => void handleSignOut()}
            className="flex min-h-11 w-full items-center gap-2.5 rounded-lg px-3 text-sm font-medium text-destructive hover:bg-secondary"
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
  const locale = useLocale();
  const tNav = useTranslations("nav");
  const tSync = useTranslations("sync");
  const { session } = useAuth();
  const { site, current } = useSite();
  const { isOnline, authExpired, pendingCount } = useSync();
  const [drawerOpen, setDrawerOpen] = React.useState(false);
  const [moreOpen, setMoreOpen] = React.useState(false);

  React.useEffect(() => setMoreOpen(false), [pathname]);

  const event = current?.festival ?? null;
  const nav = buildNavigation({
    currentEvent: event
      ? {
          slug: event.slug ?? "",
          title: pickField(locale, event, "title"),
          shortName: pickShortName(locale, event),
        }
      : null,
    signedIn: session.authenticated,
    isStaff: session.has_workspace_access,
  });
  const syncVisible = showSyncBadge({
    isStaff: session.has_workspace_access,
    isOnline,
    pendingCount,
  });
  const label = (item: NavItem) => item.label ?? tNav(item.key);

  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <header className="sticky top-0 z-40 border-b border-border bg-card/95 backdrop-blur print:hidden">
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-2 px-3 sm:px-6 lg:h-16">
          <div className="flex min-w-0 items-center gap-3">
            <Link
              href="/"
              className="flex min-h-11 min-w-0 items-center gap-2.5 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <SiteLogo />
              <span className="block truncate text-sm font-extrabold leading-tight sm:text-base">
                <span className="lg:hidden">{siteShortName(site, locale)}</span>
                <span className="hidden lg:inline">{siteName(site, locale)}</span>
              </span>
            </Link>

            <nav aria-label={tNav("mainMenu")} className="ml-4 hidden items-center gap-1 lg:flex">
              {nav.main.map((item) => {
                const active = isActivePath(pathname, item.href);
                return (
                  <Link
                    key={item.key}
                    href={item.href}
                    title={item.key === "currentEvent" ? event?.title : undefined}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "inline-flex h-10 items-center gap-1.5 rounded-lg px-3.5 text-sm font-semibold transition-colors",
                      active
                        ? "bg-accent text-accent-foreground"
                        : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                      item.key === "currentEvent" && !active && "text-primary",
                    )}
                  >
                    {item.key === "currentEvent" && <Trophy className="h-4 w-4" />}
                    {label(item)}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
            {syncVisible && <SyncStatusPill onClick={() => setDrawerOpen(true)} />}
            <LanguageToggle />
            {session.authenticated ? (
              <div className="hidden lg:block">
                <ProfileMenu items={nav.profile} />
              </div>
            ) : (
              <Button asChild size="sm" className="hidden h-11 px-3.5 lg:inline-flex">
                <Link href="/auth/login">
                  <LogIn className="h-4 w-4" />
                  {tNav("signIn")}
                </Link>
              </Button>
            )}
            <Button
              type="button"
              variant="outline"
              size="icon"
              className="h-11 w-11 lg:hidden"
              aria-label={tNav("moreMenu")}
              onClick={() => setMoreOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </Button>
          </div>
        </div>

        {!isOnline && (
          <div
            role="status"
            className="border-t border-stone-700 bg-stone-800 px-4 py-1.5 text-center text-xs font-medium text-stone-100"
          >
            {tSync("offlineBanner")}
          </div>
        )}

        {isOnline && authExpired && pendingCount > 0 && (
          <div
            role="alert"
            className="flex items-center justify-center gap-2 border-t border-amber-300 bg-amber-50 px-4 py-1.5 text-xs font-semibold text-amber-950"
          >
            <span>{tSync("authExpiredBanner", { count: pendingCount })}</span>
            <Link href="/auth/login" className="underline">
              {tSync("signInToSync")}
            </Link>
          </div>
        )}
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-5 sm:px-6 lg:py-6 print:max-w-none print:px-0 print:py-0">{children}</main>

      <div className="print:hidden">
        <SiteFooter />
      </div>

      {/* Space so the phone bottom bar never covers the footer */}
      <div aria-hidden="true" className="h-20 lg:hidden print:hidden" />

      <nav
        aria-label={tNav("phoneMenu")}
        className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-card/95 backdrop-blur lg:hidden print:hidden"
        style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
      >
        <div
          className="grid gap-1 px-1 py-1.5"
          style={{ gridTemplateColumns: `repeat(${nav.bottom.length}, minmax(0, 1fr))` }}
        >
          {nav.bottom.map((item) => {
            const active = isActivePath(pathname, item.href);
            const Icon = ICONS[item.key];
            return (
              <Link
                key={item.key}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex min-h-11 flex-col items-center justify-center gap-0.5 rounded-lg px-1 py-1 text-[11px] font-semibold transition-colors",
                  active
                    ? "text-primary"
                    : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                )}
              >
                <Icon className="h-5 w-5 shrink-0" />
                <span className="max-w-full truncate leading-snug">
                  {item.key === "me" && !session.authenticated ? tNav("signIn") : label(item)}
                </span>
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
            {[...nav.more, ...nav.profile.filter((i) => !nav.more.some((m) => m.key === i.key))].map(
              (item) => {
                const Icon = ICONS[item.key];
                return (
                  <Link
                    key={item.key}
                    href={item.href}
                    className="flex min-h-12 items-center gap-3 rounded-lg px-3 text-base font-semibold hover:bg-secondary"
                  >
                    <Icon className="h-5 w-5 text-muted-foreground" />
                    {tNav(item.key)}
                  </Link>
                );
              },
            )}
          </nav>
          <div className="mt-auto flex items-center justify-between gap-2 border-t border-border pt-4 text-sm font-medium">
            {tNav("darkMode")}
            <ThemeToggle />
          </div>
        </SheetContent>
      </Sheet>

      <SyncDrawer open={drawerOpen} onOpenChange={setDrawerOpen} />
    </div>
  );
}
