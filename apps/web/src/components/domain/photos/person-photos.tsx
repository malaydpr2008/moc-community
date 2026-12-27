"use client";

import type { EntryPhotos, PersonPhotos } from "@moc-community/api-client";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { GoogleMark } from "@/components/domain/google-mark";
import { BUTTON, LINE, PROBLEM } from "@/components/domain/news/bits";
import { AddPhotos } from "@/components/domain/photos/add-photos";
import { PhotoView } from "@/components/domain/photos/photo-view";
import { orOffline } from "@/lib/connection";
import { linkHref } from "@/lib/events/coverage-api";
import { chosenFirst, personPath, photoProblem } from "@/lib/events/entry-photos";
import { entryPhotoPath, fetchPersonPhotos, stopPhotos } from "@/lib/events/entry-photos-api";
import { signInHref, welcomePath } from "@/lib/join";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** The photos of what this person does on a stage. Asked again after signing in: more is allowed then. */
export function usePersonPhotos(slug: string, number: string) {
  const { session } = useAuth();
  const signedIn = session.authenticated;
  const [data, setData] = React.useState<PersonPhotos | null>(null);
  const [failed, setFailed] = React.useState(false);
  const load = React.useCallback(async () => {
    const res = await orOffline(fetchPersonPhotos(slug, number));
    if (res.ok && res.data) setData(res.data);
    // Nobody with this number: the page says so itself.
    setFailed(!res.ok && res.status !== 404);
  }, [slug, number]);
  React.useEffect(() => void load(), [load, signedIn]);
  return { data, failed, load };
}

export function PersonPhotosPart({
  slug,
  name,
  photos,
}: {
  slug: string;
  name: string;
  photos: ReturnType<typeof usePersonPhotos>;
}) {
  const t = useTranslations("photos");
  const { data, failed, load } = photos;
  const entries = chosenFirst(data?.entries ?? [], useSearchParams().get("entry"));
  const firstOpen = entries.find((e) => !e.why_not);
  if (failed && !data) {
    return (
      <div role="alert" className={cn(PROBLEM, "space-y-2")}>
        <p>{t("loadError")}</p>
        <button type="button" onClick={() => void load()} className={cn(BUTTON, LINE)}>
          {t("tryAgain")}
        </button>
      </div>
    );
  }
  return (
    <>
      {entries.map((entry) => (
        <EntryPart key={entry.entry_id} first={entry === firstOpen} slug={slug} name={name} number={data?.number ?? ""} entry={entry} isAdmin={data?.is_admin ?? false} load={load} />
      ))}
    </>
  );
}

function EntryPart({
  slug,
  name,
  number,
  entry,
  first,
  isAdmin,
  load,
}: {
  slug: string;
  name: string;
  number: string;
  entry: EntryPhotos;
  /** What is the same for all programmes of the person is said once. */
  first: boolean;
  isAdmin: boolean;
  load: () => Promise<void>;
}) {
  const t = useTranslations("photos");
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const [open, setOpen] = React.useState<string | null>(null);
  const [problem, setProblem] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const here = `${personPath(locale, slug, number)}?entry=${entry.entry_id}`;
  const title = [pickField(locale, entry, "game"), pickField(locale, entry, "group")].filter(Boolean).join(", ");

  const setStop = async (on: boolean) => {
    if (on && !window.confirm(t("confirmStopEntry"))) return;
    setBusy(true);
    const res = await orOffline(stopPhotos(slug, "ENTRY", on, entry.entry_id));
    setBusy(false);
    setProblem(res.ok ? "" : photoProblem(res.status, res.errorBody?.code));
    if (res.ok) await load();
  };

  return (
    <section className="space-y-3">
      <h2 className="break-words font-heading text-[19px] font-bold leading-6">{t("ofProgramme", { programme: title })}</h2>
      {entry.photos.length > 0 ? (
        <ul className="grid grid-cols-3 gap-2">
          {entry.photos.map((photo, i) => (
            <li key={photo.id}>
              <button
                type="button"
                onClick={() => setOpen(photo.id)}
                className="block aspect-square w-full overflow-hidden rounded-lg bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={entryPhotoPath(photo.id, true)} alt={t("alt", { name, number: i + 1 })} loading="lazy" className="h-full w-full object-cover" />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        entry.why_not !== "not_yet" && !entry.stopped && <p>{t("none")}</p>
      )}

      {!isLoading &&
        (entry.why_not ? (
          entry.why_not !== "event_over" && <p className="text-muted-foreground">{t(`problem.${entry.why_not}`)}</p>
        ) : session.authenticated ? (
          <>
            <AddPhotos slug={slug} entryId={entry.entry_id} onSaved={load} />
            {first && <p className="text-muted-foreground">{t("everybodySees")}</p>}
          </>
        ) : first && (
          <div className="space-y-1">
            <p>{t("signInFirst")}</p>
            <a href={signInHref("google", welcomePath(here, locale), locale)} className={cn(BUTTON, LINE, "w-full")}>
              <GoogleMark className="h-5 w-5 shrink-0" />
              {t("signIn")}
            </a>
            <a
              href={signInHref("email", welcomePath(here, locale), locale)}
              className="flex min-h-12 items-center justify-center rounded-lg font-semibold underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              {t("byEmail")}
            </a>
          </div>
        ))}

      {isAdmin && (
        <button
          type="button"
          disabled={busy}
          onClick={() => void setStop(!entry.stopped)}
          className="inline-flex min-h-12 items-center text-left font-semibold text-primary underline underline-offset-4"
        >
          {t(entry.stopped ? "allowEntry" : "stopEntry")}
        </button>
      )}
      {problem && (
        <p role="alert" className={PROBLEM}>
          {t(`problem.${problem}`)}
        </p>
      )}
      <PhotoView
        slug={slug}
        name={name}
        photos={entry.photos}
        openId={open}
        onOpen={setOpen}
        isAdmin={isAdmin}
        onChanged={load}
        share={(photo) => ({ title: `${title}: ${name}`, path: linkHref(slug, "photos", photo.id) })}
      />
    </section>
  );
}
