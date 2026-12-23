"use client";

import type { MemberMedals } from "@moc-community/api-client";
import { Medal } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Link } from "@/i18n/routing";
import { fetchMemberMedals } from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { medalCounts } from "@/lib/winners";
import { LoadingBox } from "@/components/ui/loading-box";

const COLOUR = ["", "text-amber-500", "text-stone-400", "text-amber-800 dark:text-amber-700"];

/** Spec 011 Part C: a member's medals, newest first. */
export function MedalsList({
  memberId,
  onLoaded,
}: {
  memberId: string;
  onLoaded?: (data: MemberMedals | null) => void;
}) {
  const t = useTranslations("winnersPage");
  const locale = useLocale();
  const [data, setData] = useState<MemberMedals | null | undefined>(undefined);

  useEffect(() => {
    let live = true;
    void fetchMemberMedals(memberId).then((res) => {
      if (!live) return;
      const value = res.ok && res.data ? res.data : null;
      setData(value);
      onLoaded?.(value);
    });
    return () => {
      live = false;
    };
    // onLoaded is a callback from the parent; loading again for it is not needed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [memberId]);

  if (data === undefined) return <LoadingBox className="h-16 rounded-lg bg-muted" />;
  if (data === null) return null;
  if (!data.medals.length) return <p className="text-base text-muted-foreground">{t("noMedals")}</p>;

  const c = medalCounts(data.medals.map((m) => m.rank));
  return (
    <div className="space-y-3">
      <p className="text-base font-semibold">{t("counts", c)}</p>
      <ul className="divide-y divide-border">
        {data.medals.map((m, i) => (
          <li key={`${m.festival_slug}-${m.module_slug}-${i}`}>
            <Link
              href={`/events/${m.festival_slug}/winners`}
              className="flex min-h-12 items-center gap-3 py-2 hover:text-primary"
            >
              <Medal className={cn("h-6 w-6 shrink-0", COLOUR[m.rank])} aria-hidden="true" />
              <span className="min-w-0">
                <span className="block text-base font-semibold">
                  {t("place", { rank: m.rank })} · {m.activity_icon ? `${m.activity_icon} ` : ""}
                  {pickField(locale, m, "module_name")} · {pickField(locale, m, "category_name")}
                </span>
                <span className="block text-base text-muted-foreground">
                  {pickField(locale, m, "festival_title")}
                  {m.year ? ` · ${m.year}` : ""}
                  {m.team_name ? ` · ${m.team_name}` : ""}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
