"use client";

import { Search } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { INPUT } from "@/components/domain/news/bits";
import { useRouter } from "@/i18n/routing";
import { deskHref, gameHref } from "@/lib/event-desk";
import { fetchPeople } from "@/lib/events/people-api";
import { hasWords, searchText, wordsOf } from "@/lib/find-words";
import { orOffline } from "@/lib/connection";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const MOST = 6;
interface Person {
  id: string;
  name: string;
  name_hi: string;
  village: string;
  text: string;
}

/** One box for games and, for those who check entries, for people. */
export function FindBox({ focus = false, onDone }: { focus?: boolean; onDone?: () => void }) {
  const t = useTranslations("desk.find");
  const locale = useLocale();
  const router = useRouter();
  const { slug, festival, may, setFind } = useEventDesk();
  const [text, setText] = React.useState("");
  const [open, setOpen] = React.useState(false);
  const [people, setPeople] = React.useState<Person[] | null>(null);
  const box = React.useRef<HTMLDivElement>(null);
  const asked = React.useRef(false);

  // The list of people is only asked for when somebody looks for one, and never kept on the phone.
  const load = () => {
    if (asked.current || !may.manage) return;
    asked.current = true;
    void orOffline(fetchPeople(slug)).then((res) => {
      if (!res.ok || !res.data) {
        asked.current = false;
        return;
      }
      setPeople(
        res.data.people.map((p) => ({
          id: p.member_id,
          name: p.name,
          name_hi: p.name_hi,
          village: pickField(locale, p, "village_unit"),
          text: searchText([p.name, p.name_hi, p.village_unit, p.village_unit_hi, p.phone, p.person_number]),
        })),
      );
    });
  };

  React.useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", away);
    return () => document.removeEventListener("mousedown", away);
  }, [open]);

  const words = wordsOf(text);
  const games = words.length
    ? (festival?.modules ?? []).filter((m) => hasWords(searchText([m.name, m.name_hi]), words)).slice(0, MOST)
    : [];
  const found = words.length ? (people ?? []).filter((p) => hasWords(p.text, words)).slice(0, MOST) : [];

  const go = (href: string) => {
    setOpen(false);
    setText("");
    router.push(href);
    onDone?.();
  };
  const toPerson = (name: string) => {
    setFind(name);
    go(deskHref(slug, "entries", { part: "people" }));
  };
  const line = "flex min-h-12 w-full flex-col justify-center px-3.5 py-1.5 text-left hover:bg-secondary focus-visible:bg-secondary focus-visible:outline-none";

  return (
    <div ref={box} className="relative" onKeyDown={(e) => e.key === "Escape" && setOpen(false)}>
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          if (games[0]?.slug) go(gameHref(slug, games[0].slug));
          else if (may.manage && text.trim()) toPerson(text.trim());
        }}
      >
        <Search className="pointer-events-none absolute left-3.5 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
        <input
          type="search"
          value={text}
          autoFocus={focus}
          onFocus={() => {
            load();
            setOpen(true);
          }}
          onChange={(e) => {
            setText(e.target.value);
            setOpen(true);
          }}
          aria-label={t(may.manage ? "label" : "gameLabel")}
          placeholder={t(may.manage ? "label" : "gameLabel")}
          className={cn(INPUT, "min-h-12 pl-11")}
        />
      </form>
      {open && words.length > 0 && (
        <div className="absolute inset-x-0 top-full z-50 mt-1 max-h-[60vh] overflow-y-auto rounded-xl border border-border bg-card py-1 shadow-lg">
          {games.map((m) => (
            <button key={m.id} type="button" className={line} onClick={() => go(gameHref(slug, m.slug ?? ""))}>
              <span className="break-words font-bold">{pickField(locale, m, "name")}</span>
              <span className="text-muted-foreground">{t("game")}</span>
            </button>
          ))}
          {found.map((p) => (
            <button key={p.id} type="button" className={line} onClick={() => toPerson(p.name)}>
              <span className="break-words font-bold">{pickField(locale, p, "name")}</span>
              {p.village && <span className="break-words text-muted-foreground">{p.village}</span>}
            </button>
          ))}
          {games.length === 0 && found.length === 0 && (
            <p role="status" className="px-3.5 py-3 text-muted-foreground">
              {t(may.manage && people === null ? "looking" : "none")}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
