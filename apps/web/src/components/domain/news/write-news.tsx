"use client";

import { Newspaper } from "lucide-react";
import { useTranslations } from "next-intl";

import { useAuth } from "@/components/domain/auth-provider";
import { STAFF_BAR } from "@/components/domain/control/staff-bar";
import { Link } from "@/i18n/routing";
import type { NewsAbout } from "@/lib/events/news-api";
import { choosesPhotos, isJournalist, leadsEvent } from "@/lib/leads";
import { cn } from "@/lib/utils";

/**
 * The way to write news, for those who may. `about` a match or the winners of a group: this story is chosen and written
 * when the next page opens. `journalists`: only for them, where admins have their own bar already.
 */
export function WriteNews({ slug, festivalId, about, journalists = false }: { slug: string; festivalId: string; about?: NewsAbout; journalists?: boolean }) {
  const t = useTranslations("news");
  const { session } = useAuth();
  if (!session.authenticated) return null;
  const may = journalists ? isJournalist(session, festivalId) && !leadsEvent(session, festivalId) : choosesPhotos(session, festivalId);
  if (!may) return null;
  const query = new URLSearchParams(about).toString();
  return (
    <Link href={`/work/events/${slug}/news/new${query && `?${query}`}`} className={cn(STAFF_BAR, "justify-center")}>
      <Newspaper className="h-5 w-5 shrink-0" aria-hidden="true" />
      {t("write")}
    </Link>
  );
}
