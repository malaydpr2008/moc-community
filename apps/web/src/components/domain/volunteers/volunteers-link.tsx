"use client";

import { HandHeart } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchVolunteers } from "@/lib/events/volunteer-api";

/** For organizers: the way to the request list, with the number of people who wait. */
export function VolunteersLink({ slug }: { slug: string }) {
  const t = useTranslations("volunteers");
  const [waiting, setWaiting] = React.useState(0);

  React.useEffect(() => {
    let active = true;
    void orOffline(fetchVolunteers(slug)).then((res) => {
      if (active && res.ok && res.data) setWaiting(res.data.waiting);
    });
    return () => {
      active = false;
    };
  }, [slug]);

  return (
    <Link
      href={`/work/events/${slug}/volunteers`}
      className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary"
    >
      <HandHeart className="h-5 w-5 shrink-0" aria-hidden="true" />
      {t("title")}
      {waiting > 0 && (
        <span className="ml-auto rounded-full bg-primary px-2.5 py-0.5 text-base font-bold text-primary-foreground">
          {t("waitingShort", { count: waiting })}
        </span>
      )}
    </Link>
  );
}
