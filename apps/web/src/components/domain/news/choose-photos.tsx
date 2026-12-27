"use client";

import { ArrowUp, Camera, Images, X } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { Shot } from "@/components/domain/coverage/shot";
import { BUTTON, DARK, INPUT, LINE, PROBLEM } from "@/components/domain/news/bits";
import { PhotoInput } from "@/components/domain/photos/photo-input";
import { Switch } from "@/components/ui/switch";
import { entryPhotoPath } from "@/lib/events/entry-photos-api";
import { compressReceiptImage } from "@/lib/events/image-compress";
import { CAPTION_MAX, captionIn, PHOTOS_MAX } from "@/lib/events/news";
import { generateUuidV4 } from "@/lib/offline/sync-client";
import { cn } from "@/lib/utils";

/** A photo from the camera or the phone, or one of a participant that is on the site already. */
export interface ChosenPhoto {
  id: string;
  file: File | null;
  /** The id of the photo of a participant. */
  entryPhoto: string;
  url: string;
  caption: string;
}

export const fromSite = (entryPhoto: string): ChosenPhoto => ({ id: generateUuidV4(), file: null, entryPhoto, url: entryPhotoPath(entryPhoto, true), caption: "" });

/** The phone holds a picture until it is told that nobody shows it any more. */
export function letGo(photo: ChosenPhoto) {
  if (photo.file) URL.revokeObjectURL(photo.url);
}

type PhotoProblem = "file_too_large" | "invalid_image";

/** Why a picture of the phone cannot be sent, or the picture made small. */
export async function smallPhoto(file: File): Promise<File | PhotoProblem> {
  return compressReceiptImage(file).catch((e: unknown) => (e instanceof Error && e.message === "file_too_large" ? "file_too_large" : "invalid_image"));
}

/** The photo and the words below it, as the server takes them. */
export function putPhoto(form: FormData, photo: ChosenPhoto) {
  if (photo.file) form.set("photo", photo.file, "photo.jpg");
  else form.set("entry_photo", photo.entryPhoto);
  for (const [name, words] of Object.entries(captionIn(photo.caption))) if (words) form.set(name, words);
}

export const PHOTO_BUTTON = cn(BUTTON, LINE, "min-h-12 px-3 text-base");

/** A small photo beside the words below it, and its buttons. */
export function PhotoCard({
  src,
  number,
  caption,
  onCaption,
  children,
}: {
  src: string;
  number: number;
  caption: string;
  onCaption: (caption: string) => void;
  children: React.ReactNode;
}) {
  const t = useTranslations("news");
  return (
    <li className="space-y-2 rounded-xl border border-border p-2.5">
      <div className="flex gap-3">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={src} alt={t("photoNumber", { number })} className="h-24 w-24 shrink-0 rounded-lg bg-secondary object-cover" />
        <textarea
          aria-label={t("captionOf", { number })}
          placeholder={t("caption")}
          value={caption}
          maxLength={CAPTION_MAX}
          onChange={(e) => onCaption(e.target.value.replace(/\n/g, " "))}
          className={cn(INPUT, "h-24 min-w-0 flex-1 resize-none py-2.5 leading-6")}
        />
      </div>
      <div className="flex flex-wrap gap-2">{children}</div>
    </li>
  );
}

export function EveryoneSwitch({ checked, disabled, onChange }: { checked: boolean; disabled?: boolean; onChange: (on: boolean) => void }) {
  const t = useTranslations("news");
  return (
    <label className="flex min-h-14 cursor-pointer items-center justify-between gap-3">
      <span>
        <span className="block text-[17px] font-semibold">{t("everyone")}</span>
        <span className="block text-muted-foreground">{t("everyoneHint")}</span>
      </span>
      <Switch checked={checked} disabled={disabled} onCheckedChange={onChange} aria-label={t("everyone")} />
    </label>
  );
}

/** Up to five photos. The first one is the large one of the story. */
export function ChoosePhotos({
  photos,
  onChange,
  offered,
  everyone,
  onEveryone,
}: {
  photos: ChosenPhoto[];
  onChange: (change: (photos: ChosenPhoto[]) => ChosenPhoto[]) => void;
  /** Photos of the participants in the story. */
  offered: readonly string[];
  everyone: boolean;
  onEveryone: (on: boolean) => void;
}) {
  const t = useTranslations("news");
  const [problem, setProblem] = React.useState<PhotoProblem | "too_many" | "">("");
  const full = photos.length >= PHOTOS_MAX;

  const pick = async (files: File[]) => {
    const room = PHOTOS_MAX - photos.length;
    setProblem(files.length > room ? "too_many" : "");
    for (const file of files.slice(0, room)) {
      const small = await smallPhoto(file);
      if (typeof small === "string") {
        setProblem(small);
        continue;
      }
      const photo = { id: generateUuidV4(), file: small, entryPhoto: "", url: URL.createObjectURL(small), caption: "" };
      onChange((now) => (now.length < PHOTOS_MAX ? [...now, photo] : now));
    }
  };
  const drop = (photo: ChosenPhoto) => {
    setProblem("");
    letGo(photo);
    onChange((now) => now.filter((p) => p.id !== photo.id));
  };

  return (
    <section className="space-y-3">
      <div>
        <h2 className="font-heading text-xl font-bold">{t("step2")}</h2>
        <p className="text-muted-foreground">{t(photos.length ? "photosHint" : "photoHelps", { count: PHOTOS_MAX })}</p>
      </div>
      {problem && (
        <p role="alert" className={PROBLEM}>
          {t(`refused.${problem}`)}
        </p>
      )}

      {photos.length > 0 && (
        <ul className="space-y-3">
          {photos.map((photo, i) => (
            <PhotoCard
              key={photo.id}
              src={photo.url}
              number={i + 1}
              caption={photo.caption}
              onCaption={(caption) => onChange((now) => now.map((p) => (p.id === photo.id ? { ...p, caption } : p)))}
            >
              {i > 0 && (
                <button type="button" onClick={() => onChange((now) => [photo, ...now.filter((p) => p.id !== photo.id)])} className={PHOTO_BUTTON}>
                  <ArrowUp className="h-5 w-5 shrink-0" aria-hidden="true" />
                  {t("putFirst")}
                </button>
              )}
              <button type="button" onClick={() => drop(photo)} className={PHOTO_BUTTON}>
                <X className="h-5 w-5 shrink-0" aria-hidden="true" />
                {t("delete")}
              </button>
            </PhotoCard>
          ))}
        </ul>
      )}

      {!full && (
        <div className="grid grid-cols-2 gap-2">
          <PhotoInput camera onPick={(files) => void pick(files)} className={cn(BUTTON, photos.length ? LINE : DARK, "px-2")}>
            <Camera className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("takePhoto")}
          </PhotoInput>
          <PhotoInput several onPick={(files) => void pick(files)} className={cn(BUTTON, LINE, "px-2")}>
            <Images className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("choosePhoto")}
          </PhotoInput>
        </div>
      )}

      {offered.length > 0 && (
        <div className="space-y-2">
          <p className="font-semibold">{t("sitePhotos")}</p>
          <ul className="grid grid-cols-3 gap-2 sm:grid-cols-4">
            {offered.map((id, i) => {
              const chosen = photos.find((p) => p.entryPhoto === id);
              return (
                <li key={id}>
                  <Shot
                    src={entryPhotoPath(id, true)}
                    alt=""
                    label={t("photoNumber", { number: i + 1 })}
                    ratio={1}
                    small
                    pressed={Boolean(chosen)}
                    disabled={full && !chosen}
                    onOpen={() => (chosen ? drop(chosen) : onChange((now) => [...now, fromSite(id)]))}
                    className={cn("rounded-lg", chosen && "outline outline-4 outline-primary")}
                  />
                </li>
              );
            })}
          </ul>
        </div>
      )}
      {photos.length > 0 && <EveryoneSwitch checked={everyone} onChange={onEveryone} />}
    </section>
  );
}
