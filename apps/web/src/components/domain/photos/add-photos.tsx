"use client";

import { Camera, Images, RotateCcw, X } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, DARK, LINE, PROBLEM } from "@/components/domain/news/bits";
import { PhotoInput } from "@/components/domain/photos/photo-input";
import { orOffline } from "@/lib/connection";
import { canRetry, photoProblem, stopsTheRest } from "@/lib/events/entry-photos";
import { addEntryPhoto } from "@/lib/events/entry-photos-api";
import { compressReceiptImage } from "@/lib/events/image-compress";
import { generateUuidV4 } from "@/lib/offline/sync-client";
import { cn } from "@/lib/utils";

interface Waiting {
  /** The same id each time it is sent, so that it is never on the page twice. */
  id: string;
  file: File;
  url: string;
  problem: string;
}

/** Take or choose photos. Each is sent at once and leaves this list only when the server has it. */
export function AddPhotos({ slug, entryId, onSaved }: { slug: string; entryId: string; onSaved: () => Promise<void> }) {
  const t = useTranslations("photos");
  const [list, setList] = React.useState<Waiting[]>([]);
  const [busy, setBusy] = React.useState(false);
  const [saved, setSaved] = React.useState(0);
  const urls = React.useRef(new Set<string>());

  React.useEffect(() => {
    const all = urls.current;
    return () => all.forEach((url) => URL.revokeObjectURL(url));
  }, []);

  // The photos are only in this page until they are sent.
  const unsent = list.length > 0;
  React.useEffect(() => {
    if (!unsent) return;
    const ask = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", ask);
    return () => window.removeEventListener("beforeunload", ask);
  }, [unsent]);

  const drop = (item: Waiting) => {
    URL.revokeObjectURL(item.url);
    urls.current.delete(item.url);
    setList((l) => l.filter((x) => x.id !== item.id));
  };

  const send = async (items: Waiting[]) => {
    setBusy(true);
    setSaved(0);
    setList((l) => l.map((x) => (items.some((i) => i.id === x.id) ? { ...x, problem: "" } : x)));
    let stopped = "";
    for (const item of items) {
      let problem = stopped;
      if (!problem) {
        const small = await compressReceiptImage(item.file).catch((e: unknown) =>
          e instanceof Error && e.message === "file_too_large" ? "file_too_large" : "invalid_image",
        );
        if (typeof small === "string") problem = small;
        else {
          const res = await orOffline(addEntryPhoto(slug, item.id, entryId, small));
          if (!res.ok) problem = photoProblem(res.status, res.errorBody?.code);
        }
        if (stopsTheRest(problem)) stopped = problem;
      }
      if (problem) setList((l) => l.map((x) => (x.id === item.id ? { ...x, problem } : x)));
      else {
        setSaved((n) => n + 1);
        await onSaved();
        drop(item);
      }
    }
    setBusy(false);
  };

  const pick = (files: File[]) => {
    const items = files.map((file) => {
      const url = URL.createObjectURL(file);
      urls.current.add(url);
      return { id: generateUuidV4(), file, url, problem: "" };
    });
    setList((l) => [...l, ...items]);
    void send(items);
  };

  const failed = list.filter((x) => x.problem);
  const again = failed.filter((x) => canRetry(x.problem));
  const reasons = [...new Set(failed.map((x) => x.problem))];

  return (
    <div className="space-y-3">
      {!busy && (
        <div className="grid grid-cols-2 gap-2">
          <PhotoInput camera onPick={pick} className={cn(BUTTON, DARK, "px-2")}>
            <Camera className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t(saved ? "takeAnother" : "take")}
          </PhotoInput>
          <PhotoInput several onPick={pick} className={cn(BUTTON, LINE, "px-2")}>
            <Images className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("choose")}
          </PhotoInput>
        </div>
      )}
      <div role="status" className="space-y-1 empty:hidden">
        {busy && <p className="rounded-xl bg-secondary p-3.5 font-semibold">{t("sending", { count: list.length - failed.length })}</p>}
        {!busy && saved > 0 && <p className="font-semibold text-success dark:text-emerald-400">{t("saved", { count: saved })}</p>}
      </div>
      {list.length > 0 && (
        <ul className="grid grid-cols-3 gap-2">
          {list.map((item) => (
            <li key={item.id} className="relative aspect-square overflow-hidden rounded-lg bg-secondary">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={item.url} alt={t(item.problem ? "notSaved" : "beingSent")} className="h-full w-full object-cover opacity-50" />
              {item.problem && !busy && (
                <button
                  type="button"
                  aria-label={t("drop")}
                  onClick={() => drop(item)}
                  className="absolute right-1 top-1 inline-flex h-12 w-12 items-center justify-center rounded-lg bg-card text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <X className="h-5 w-5" aria-hidden="true" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {!busy && failed.length > 0 && (
        <div role="alert" className={cn(PROBLEM, "space-y-1")}>
          <p>{t("notSavedCount", { count: failed.length })}</p>
          {reasons.map((r) => (
            <p key={r}>{t(`problem.${r}`)}</p>
          ))}
        </div>
      )}
      {!busy && again.length > 0 && (
        <button type="button" onClick={() => void send(again)} className={cn(BUTTON, DARK, "w-full")}>
          <RotateCcw className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("sendAgain")}
        </button>
      )}
    </div>
  );
}
