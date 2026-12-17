"use client";

import * as React from "react";
import { Home, Trophy, Gamepad2, Users, User, Briefcase, LogIn } from "lucide-react";
import { useTranslations } from "next-intl";

import { Link, usePathname } from "@/i18n/routing";
import { cn } from "@/lib/utils";
import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { SyncStatusPill } from "@/components/domain/sync-status-pill";
import { SyncDrawer } from "@/components/domain/sync-drawer";
import { LanguageToggle } from "@/components/domain/language-toggle";
import { ThemeToggle } from "@/components/domain/theme-toggle";
import { Button } from "@/components/ui/button";

const BASE_NAV_ITEMS = [
  { key: "home", href: "/", icon: Home },
  { key: "events", href: "/events", icon: Trophy },
  { key: "casual", href: "/casual", icon: Gamepad2 },
  { key: "directory", href: "/directory", icon: Users },
  { key: "profile", href: "/me", icon: User },
] as const;

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const tBrand = useTranslations("brand");
  const tNav = useTranslations("nav");
  const tSync = useTranslations("sync");
  const { session } = useAuth();
  const { isOnline, authExpired, pendingCount } = useSync();
  const [drawerOpen, setDrawerOpen] = React.useState(false);

  const isActive = (href: string) =>
    href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);

  const desktopNav = session.has_workspace_access
    ? [...BASE_NAV_ITEMS, { key: "workspace" as const, href: "/work", icon: Briefcase }]
    : [...BASE_NAV_ITEMS];

  const mobileNav = session.has_workspace_access
    ? [
        BASE_NAV_ITEMS[0],
        BASE_NAV_ITEMS[1],
        { key: "workspace" as const, href: "/work", icon: Briefcase },
        BASE_NAV_ITEMS[3],
        BASE_NAV_ITEMS[4],
      ]
    : [...BASE_NAV_ITEMS];

  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      {/* Sticky Top Bar */}
      <header className="sticky top-0 z-40 border-b border-border bg-card/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-2 px-3 sm:px-6 lg:h-16">
          <div className="flex min-w-0 items-center gap-3">
            <Link
              href="/"
              className="flex min-h-11 items-center gap-2.5 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary text-xs font-extrabold tracking-tight text-primary-foreground shadow-xs">
                PB
              </span>
              <div className="min-w-0">
                <span className="block truncate text-sm font-extrabold leading-tight sm:text-base">
                  {tBrand("name")}
                </span>
                <span className="hidden text-[11px] text-muted-foreground sm:block">
                  {tBrand("subtitle")}
                </span>
              </div>
            </Link>

            <nav aria-label="Primary" className="ml-4 hidden items-center gap-1 lg:flex">
              {desktopNav.map(({ key, href }) => {
                const active = isActive(href);
                return (
                  <Link
                    key={key}
                    href={href}
                    className={cn(
                      "inline-flex h-10 items-center rounded-lg px-3.5 text-sm font-semibold transition-colors",
                      active
                        ? "bg-accent text-accent-foreground"
                        : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                    )}
                  >
                    {tNav(key)}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
            <SyncStatusPill onClick={() => setDrawerOpen(true)} />
            <LanguageToggle />
            <ThemeToggle />
            {!session.authenticated && (
              <Button asChild size="sm" className="hidden h-11 px-3.5 sm:inline-flex">
                <Link href="/auth/login">
                  <LogIn className="h-4 w-4" />
                  {tNav("signIn")}
                </Link>
              </Button>
            )}
          </div>
        </div>

        {/* Single Non-Blocking Offline Reassurance Banner */}
        {!isOnline && (
          <div
            role="status"
            className="border-t border-stone-700 bg-stone-800 px-4 py-1.5 text-center text-xs font-medium text-stone-100"
          >
            {tSync("offlineBanner")}
          </div>
        )}

        {/* Auth Session Expired While Offline Banner (preserves outbox) */}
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

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-5 pb-24 sm:px-6 lg:py-6 lg:pb-8">
        {children}
      </main>

      <nav
        aria-label="Mobile Navigation"
        className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-card/95 backdrop-blur lg:hidden"
        style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
      >
        <div className="grid grid-cols-5 gap-1 px-1 py-1.5">
          {mobileNav.map(({ key, href, icon: Icon }) => {
            const active = isActive(href);
            return (
              <Link
                key={key}
                href={href}
                className={cn(
                  "flex min-h-11 flex-col items-center justify-center gap-0.5 rounded-lg px-1 py-1 text-[11px] font-semibold transition-colors",
                  active
                    ? "text-primary"
                    : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                )}
              >
                <Icon className="h-5 w-5 shrink-0" />
                <span className="max-w-full truncate leading-snug">{tNav(key)}</span>
              </Link>
            );
          })}
        </div>
      </nav>

      <SyncDrawer open={drawerOpen} onOpenChange={setDrawerOpen} />
    </div>
  );
}
