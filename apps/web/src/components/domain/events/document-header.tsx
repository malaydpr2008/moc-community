"use client";

import { apiFetch, type FestivalList } from "@moc-community/api-client";
import * as React from "react";

import { useSite } from "@/components/domain/site-provider";
import { inLang, type DocumentLang } from "@/lib/events/invoice-labels";
import { cn } from "@/lib/utils";

export interface OrganizerName {
  en: string;
  hi: string;
}

const asked = new Map<string, Promise<OrganizerName | null>>();
const storeKey = (slug: string) => `moc_organizer_name:${slug}`;

function readKept(slug: string): OrganizerName | null {
  try {
    const data = JSON.parse(window.localStorage.getItem(storeKey(slug)) ?? "null");
    return data && typeof data.en === "string" && typeof data.hi === "string" ? data : null;
  } catch {
    return null;
  }
}

/** One question per event for the whole page, however many sheets it prints. Kept for offline. */
function askOrganizer(slug: string): Promise<OrganizerName | null> {
  const known = asked.get(slug);
  if (known) return known;
  const question = apiFetch<FestivalList>(`/api/v1/festivals/${encodeURIComponent(slug)}/`)
    .then((res) => {
      if (!res.ok || !res.data) throw new Error("no answer");
      const name = { en: res.data.organizer_name ?? "", hi: res.data.organizer_name_hi ?? "" };
      try {
        window.localStorage.setItem(storeKey(slug), JSON.stringify(name));
      } catch {
        // Private browsing: the name is only missing offline.
      }
      return name;
    })
    .catch(() => {
      asked.delete(slug);
      return readKept(slug);
    });
  asked.set(slug, question);
  return question;
}

/** The event's organizer name (FR-016), or the site's own name when the event has none. */
export function useOrganizerName(slug: string | undefined, given?: OrganizerName): OrganizerName {
  const { site } = useSite();
  const [found, setFound] = React.useState<OrganizerName | null>(null);
  const isGiven = given !== undefined;

  React.useEffect(() => {
    if (!slug || isGiven) return;
    let active = true;
    void askOrganizer(slug).then((name) => {
      if (active) setFound(name);
    });
    return () => {
      active = false;
    };
  }, [slug, isGiven]);

  const name = given ?? found;
  if (name && (name.en.trim() || name.hi.trim())) return name;
  return { en: site.nameEn, hi: site.nameHi };
}

/**
 * Spec 032 (FR-016): the organizer's name at the top of every printed or saved document.
 * `line` is one line of text for small cards; the default shows the logo too.
 */
export function DocumentHeader({
  slug,
  organizer,
  lang,
  variant = "full",
  className,
}: {
  slug?: string;
  organizer?: OrganizerName;
  lang: DocumentLang;
  variant?: "full" | "line";
  className?: string;
}) {
  const { site } = useSite();
  const name = useOrganizerName(slug, organizer);
  const text = inLang(lang, name.en, name.hi);

  if (variant === "line") {
    return (
      <p data-document-header className={cn("break-words text-sm font-bold", className)}>
        {text}
      </p>
    );
  }
  return (
    <div
      data-document-header
      className={cn("mb-2 flex items-center justify-center gap-3 text-center", className)}
    >
      {site.logoUrl && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={site.logoUrl} alt="" className="h-12 w-12 shrink-0 object-contain" />
      )}
      <p className="break-words text-lg font-extrabold leading-snug">{text}</p>
    </div>
  );
}
