"use client";

import { useLocale } from "next-intl";

import { useSite } from "@/components/domain/site-provider";
import { organizationOf } from "@/lib/events/organization";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";

/**
 * As on an invitation: first who invites, then what. Nothing when the event names nobody, because the name of the
 * website is in the bar above.
 */
export function OrganizationLine({ event, className }: { event: Parameters<typeof organizationOf>[0]; className?: string }) {
  const locale = useLocale();
  const { site } = useSite();
  const { en, hi, picture, own } = organizationOf(event, site);
  if (!own) return null;
  return (
    <div className={cn("flex items-center gap-2.5 lg:gap-4", className)}>
      {picture && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={picture}
          alt=""
          width={40}
          height={40}
          className="h-10 w-10 shrink-0 rounded-full bg-white object-contain p-1 lg:h-16 lg:w-16"
        />
      )}
      <p className="min-w-0 text-balance break-words font-semibold leading-5 lg:text-xl lg:leading-7">{pick(locale, en, hi)}</p>
    </div>
  );
}
