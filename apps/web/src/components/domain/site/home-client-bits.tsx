"use client";

import { ListChecks, Search, Settings } from "lucide-react";
import { useTranslations } from "next-intl";

import { Link } from "@/i18n/routing";
import { useAuth } from "@/components/domain/auth-provider";
import { useSite } from "@/components/domain/site-provider";

const QUICK =
  "inline-flex min-h-11 items-center gap-2 rounded-full border border-border bg-card px-4 text-sm font-semibold hover:border-orange-300 hover:text-primary";

/** "Find samaj people" and "My entries" for signed-in members (spec 015 US8 § 2). */
export function MemberQuickButtons() {
  const t = useTranslations("site.home");
  const { session } = useAuth();
  if (!session.authenticated) return null;
  return (
    <>
      <Link href="/members" className={QUICK}>
        <Search className="h-4 w-4" />
        {t("findPeople")}
      </Link>
      <Link href="/me#my-entries" className={QUICK}>
        <ListChecks className="h-4 w-4" />
        {t("myEntries")}
      </Link>
    </>
  );
}

/** For Admins on an empty or unnamed site: where to start (spec 015 US8 independent test). */
export function AdminStartHint({ hasEvents }: { hasEvents: boolean }) {
  const t = useTranslations("site.home");
  const { session } = useAuth();
  const { site } = useSite();
  if (!session.authenticated || !session.has_workspace_access) return null;
  if (!site.isDefault && hasEvents) return null;
  return (
    <div className="rounded-xl border border-dashed border-orange-300 bg-orange-50/60 p-4 text-sm dark:border-orange-900 dark:bg-orange-950/20">
      <p className="font-bold">{t("adminHintTitle")}</p>
      <ul className="mt-2 space-y-1.5">
        {site.isDefault && session.is_global_admin && (
          <li>
            <Link href="/work/settings/site" className="inline-flex items-center gap-1.5 font-semibold text-primary hover:underline">
              <Settings className="h-4 w-4" />
              {t("adminHintSettings")}
            </Link>
          </li>
        )}
        {!hasEvents && (
          <li>
            <Link href="/work/festivals" className="font-semibold text-primary hover:underline">
              {t("adminHintEvent")}
            </Link>
          </li>
        )}
      </ul>
    </div>
  );
}
