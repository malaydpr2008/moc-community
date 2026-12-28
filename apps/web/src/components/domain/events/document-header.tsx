"use client";

import { apiFetch, type FestivalList } from "@moc-community/api-client";
import * as React from "react";

import { useSite } from "@/components/domain/site-provider";
import { inLang, type DocumentLang } from "@/lib/events/document-lang";
import { organizationOf, paperTitle } from "@/lib/events/organization";
import { cn } from "@/lib/utils";

type Organizer = Pick<FestivalList, "organizer_name" | "organizer_name_hi"> & { organizer_logo_url?: string | null };

const asked = new Map<string, Promise<Organizer | null>>();
const storeKey = (slug: string) => `moc_organizer_name:${slug}`;

function readKept(slug: string): Organizer | null {
  try {
    const data = JSON.parse(window.localStorage.getItem(storeKey(slug)) ?? "null");
    if (!data || typeof data.en !== "string" || typeof data.hi !== "string") return null;
    return { organizer_name: data.en, organizer_name_hi: data.hi, organizer_logo_url: data.logo };
  } catch {
    return null;
  }
}

/** After the settings of the event were saved: the next paper asks again. */
export const organizerChanged = (slug: string) => asked.delete(slug);

/** One question per event for the whole page, however many sheets it prints. Kept for offline. */
function askOrganizer(slug: string): Promise<Organizer | null> {
  const known = asked.get(slug);
  if (known) return known;
  const question = apiFetch<FestivalList>(`/api/v1/festivals/${encodeURIComponent(slug)}/`)
    .then(({ ok, data }) => {
      if (!ok || !data) throw new Error("no answer");
      const kept = { en: data.organizer_name ?? "", hi: data.organizer_name_hi ?? "", logo: data.organizer_logo_url };
      try {
        window.localStorage.setItem(storeKey(slug), JSON.stringify(kept));
      } catch {
        // Private browsing: the name is only missing offline.
      }
      return data;
    })
    .catch(() => {
      asked.delete(slug);
      return readKept(slug);
    });
  asked.set(slug, question);
  return question;
}

/** The title on the screen, while a paper is printed. One for all sheets of the page. */
let screenTitle: string | null = null;

/** What the browser itself prints above a sheet names the organization too. */
function usePrintedTitle(name: string) {
  const { nameEn, nameHi } = useSite().site;
  React.useEffect(() => {
    const begin = () => {
      if (screenTitle !== null) return;
      screenTitle = document.title;
      document.title = paperTitle(screenTitle, [nameEn, nameHi], name);
    };
    const end = () => {
      if (screenTitle === null) return;
      document.title = screenTitle;
      screenTitle = null;
    };
    window.addEventListener("beforeprint", begin);
    window.addEventListener("afterprint", end);
    return () => {
      window.removeEventListener("beforeprint", begin);
      window.removeEventListener("afterprint", end);
    };
  }, [name, nameEn, nameHi]);
}

/** Whose name and logo stand on the papers of an event: its organization, or the site when the event names nobody. */
function useHead(slug: string, lang: DocumentLang) {
  const { site } = useSite();
  const [organizer, setOrganizer] = React.useState<Organizer | null>();
  React.useEffect(() => {
    let active = true;
    void askOrganizer(slug).then((answer) => {
      if (active) setOrganizer(answer);
    });
    return () => {
      active = false;
    };
  }, [slug]);
  const { en, hi, picture } = organizationOf(organizer, site);
  const text = inLang(lang, en, hi);
  usePrintedTitle(text);
  // Until the answer is here the head keeps its place, but it does not say a wrong name.
  return { text, picture, waiting: organizer === undefined && "invisible" };
}

/** Whether the papers know whose name stands on them. Before that nobody should print. */
export function useHeadReady(slug: string): boolean {
  const [ready, setReady] = React.useState(false);
  React.useEffect(() => {
    let active = true;
    void askOrganizer(slug).then(() => {
      if (active) setReady(true);
    });
    return () => {
      active = false;
    };
  }, [slug]);
  return ready;
}

/** Spec 032 (FR-016): the head of a paper that has none of its own, as a line above everything. */
export function DocumentHeader({ slug, lang, className }: { slug: string; lang: DocumentLang; className?: string }) {
  const { text, picture, waiting } = useHead(slug, lang);
  return (
    <div
      data-document-header
      className={cn("mb-2 flex items-center justify-center gap-3 text-center", waiting, className)}
    >
      {picture && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={picture} alt="" className="h-12 w-12 shrink-0 object-contain" />
      )}
      <p className="break-words text-lg font-extrabold leading-snug">{text}</p>
    </div>
  );
}

/**
 * The same for a sheet with a head of several lines: the logo stands beside all of them, as on a letter. So a score
 * card does not get longer by it.
 */
export function SheetHead({
  slug,
  lang,
  className,
  small = false,
  beside,
  children,
}: {
  slug: string;
  lang: DocumentLang;
  className?: string;
  /** For a card of which several stand on a page. */
  small?: boolean;
  /** Stands after the name, on the same line, where a line of its own has no room. */
  beside?: string;
  children: React.ReactNode;
}) {
  const { text, picture, waiting } = useHead(slug, lang);
  return (
    <div className={cn("flex min-w-0 grow items-start gap-2.5", className)}>
      {picture && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={picture} alt="" className={cn("shrink-0 object-contain", small ? "h-9 w-9" : "h-14 w-14", waiting)} />
      )}
      <div className="min-w-0">
        <p data-document-header className={cn("break-words font-bold", small ? "text-[10px] leading-3.5" : "text-[13px] leading-5", waiting)}>
          {text}
          {beside && <span className="font-normal"> · {beside}</span>}
        </p>
        {children}
      </div>
    </div>
  );
}
