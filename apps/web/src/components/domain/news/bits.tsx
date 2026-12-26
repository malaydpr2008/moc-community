"use client";

import { Lock } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { SignInButton } from "@/components/domain/events/sign-in-button";
import { useRouter } from "@/i18n/routing";
import { newsPhotoPath } from "@/lib/events/news-api";
import { cn } from "@/lib/utils";

export const BUTTON =
  "inline-flex min-h-13 items-center justify-center gap-2 rounded-[10px] px-4 text-center text-[17px] font-bold disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
export const LINE = "border border-stone-400 bg-card hover:border-primary dark:border-stone-600";
export const DARK = "bg-foreground text-background hover:opacity-90";
export const INPUT =
  "w-full rounded-[10px] border border-stone-400 bg-background px-3.5 text-[17px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring dark:border-stone-600";
export const PROBLEM =
  "rounded-xl border border-amber-300 bg-amber-50 p-3.5 font-semibold text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100";
export const DONE = "rounded-xl bg-emerald-50 p-3.5 font-bold text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-100";

/** For the pages of the workspace: true when somebody is signed in, else to the sign-in and back. */
export function useSignedIn(path: string): boolean {
  const { session, isLoading } = useAuth();
  const router = useRouter();
  React.useEffect(() => {
    if (!isLoading && !session.authenticated) router.replace(`/auth/login?next=${encodeURIComponent(path)}`);
  }, [isLoading, session.authenticated, router, path]);
  return !isLoading && session.authenticated;
}

export type Trouble = "offline" | "denied" | "failed";

export function troubleOf(status: number): Trouble {
  return status === 0 ? "offline" : status === 401 || status === 403 ? "denied" : "failed";
}

/** The photo of posted news. A photo for members is not asked for before we know who looks. */
export function NewsPhoto({
  id,
  who,
  next,
  small = false,
  ratio,
  className,
}: {
  id: string;
  who: "NONE" | "MEMBERS" | "EVERYONE";
  /** With it a visitor gets the way to become a member, and comes back to this page. */
  next?: string;
  small?: boolean;
  /** Hundred times its width over its height: its place is free before it comes, so that nothing jumps. */
  ratio?: number | null;
  className?: string;
}) {
  const t = useTranslations("news");
  const { session, isLoading } = useAuth();
  const [gone, setGone] = React.useState(false);

  if (who === "NONE") return null;
  const place = ratio ? { aspectRatio: ratio / 100 } : undefined;
  if (who === "MEMBERS" && isLoading) return <div aria-hidden="true" style={place} className={cn("bg-secondary", className)} />;
  if (who === "MEMBERS" && !session.authenticated) {
    if (!next) {
      return (
        <p className="flex items-center gap-2 text-base text-muted-foreground">
          <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
          {t("photoMembersShort")}
        </p>
      );
    }
    return (
      <div className="space-y-3 rounded-[14px] bg-secondary p-5">
        <p className="flex items-start gap-2.5 text-[17px] font-semibold">
          <Lock className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          {t("photoMembers")}
        </p>
        <SignInButton next={next}>{t("becomeMember")}</SignInButton>
      </div>
    );
  }
  if (gone) {
    return <p className="rounded-xl bg-secondary p-5 text-base text-muted-foreground">{t("photoGone")}</p>;
  }
  return (
    <picture className="contents">
      {/* A phone gets the small copy, which is as sharp as those of the front page. */}
      {!small && <source media="(max-width: 639px)" srcSet={newsPhotoPath(id, true)} />}
      {/* The answer depends on who asks, so no image service may keep a copy. */}
      <img
        src={newsPhotoPath(id, small)}
        alt={t("photoAlt")}
        loading={small ? "lazy" : undefined}
        onError={() => setGone(true)}
        style={place}
        className={cn("bg-secondary", className)}
      />
    </picture>
  );
}
