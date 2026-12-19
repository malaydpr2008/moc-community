"use client";

import { Star, UserRound } from "lucide-react";
import { useTranslations } from "next-intl";

import { cn } from "@/lib/utils";
import type { Follows } from "./use-follows";

/** ☆ next to a player or team: follow to see them in My event and get their alerts. */
export function FollowStar({
  follows,
  id,
  name,
  className,
}: {
  follows: Follows;
  id: string | null | undefined;
  name: string;
  className?: string;
}) {
  const t = useTranslations("live.follow");
  if (!id) return null;
  if (follows.isOwn(id)) {
    return (
      <span title={t("you")} className={cn("inline-flex h-8 w-8 shrink-0 items-center justify-center", className)}>
        <UserRound aria-label={t("you")} className="h-4 w-4 text-primary" />
      </span>
    );
  }
  const on = follows.isFollowed(id);
  return (
    <button
      type="button"
      onClick={(e) => {
        e.preventDefault();
        e.stopPropagation();
        follows.toggle(id);
      }}
      aria-pressed={on}
      aria-label={on ? t("unfollow", { name }) : t("follow", { name })}
      title={on ? t("unfollow", { name }) : t("follow", { name })}
      className={cn(
        "relative z-10 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full hover:bg-secondary",
        className,
      )}
    >
      <Star className={cn("h-4 w-4", on ? "fill-amber-400 text-amber-500" : "text-muted-foreground")} />
    </button>
  );
}
