"use client";

import type { NewsDeskPost } from "@moc-community/api-client";
import { Camera, Images, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, DARK, LINE, PROBLEM } from "@/components/domain/news/bits";
import { EveryoneSwitch, PHOTO_BUTTON, PhotoCard, smallPhoto } from "@/components/domain/news/choose-photos";
import { EmptyLanguage, LanguageSwitch, WordFields } from "@/components/domain/news/word-fields";
import { PhotoInput } from "@/components/domain/photos/photo-input";
import { orOffline } from "@/lib/connection";
import { captionIn, intoPlace, PHOTOS_MAX, WORDS, type Language, type Words } from "@/lib/events/news";
import {
  addNewsPhoto,
  changeNews,
  changeNewsCaption,
  changeNewsPhoto,
  newsMorePhotoPath,
  newsPhotoPath,
  removeNewsMorePhoto,
  removeNewsPhoto,
  type NewsChange,
} from "@/lib/events/news-api";
import { generateUuidV4 } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** The first photo has no id of its own. */
const FIRST = "first";

/** Correct the words in both languages, and the photos. Words are saved with the button, photos at once. */
export function StoryChange({
  post,
  busy,
  act,
  onRow,
  onStale,
  onClose,
}: {
  post: NewsDeskPost;
  busy: boolean;
  /** Sends a change of the story. True when the server has it. */
  act: (request: ReturnType<typeof changeNews>) => Promise<boolean>;
  onRow: (row: NewsDeskPost) => void;
  onStale: () => void;
  onClose: () => void;
}) {
  const t = useTranslations("news");
  const locale = useLocale();
  const [own, setOwn] = React.useState<Partial<Words>>({});
  const [captions, setCaptions] = React.useState<Record<string, string>>({});
  const [lang, setLang] = React.useState<Language>(locale === "hi" ? "hi" : "en");
  const [sending, setSending] = React.useState(false);
  const [problem, setProblem] = React.useState("");
  const added = React.useRef<{ file: File; id: string } | null>(null);
  const off = busy || sending;

  const photos = [
    ...(post.photo === "NONE" ? [] : [{ id: FIRST, src: newsPhotoPath(post.id, true, post.photo_key), caption: pickField(locale, post, "caption") }]),
    ...post.photos.map((p) => ({ id: p.id, src: newsMorePhotoPath(post.id, p.id, true, p.key), caption: pickField(locale, p, "caption") })),
  ];
  const base: Words = { heading: post.heading, heading_hi: post.heading_hi, body: post.body, body_hi: post.body_hi };
  const now: Words = { ...base, ...own };

  /** A change of a photo. True when the server has it. */
  const change = async (request: ReturnType<typeof addNewsPhoto>): Promise<boolean> => {
    setSending(true);
    setProblem("");
    const res = await orOffline(request);
    setSending(false);
    if (res.ok && res.data) {
      onRow(res.data);
      return true;
    }
    const code = String(res.errorBody?.code ?? "");
    setProblem(res.status === 0 ? "offline" : res.status === 413 ? "file_too_large" : code || "failed");
    if (code === "changed") onStale();
    return false;
  };

  /** Another photo, or none, in this place: the words that were typed for the old one do not fit. */
  const forget = (id: string) => setCaptions((now) => Object.fromEntries(Object.entries(now).filter(([key]) => key !== id)));

  /** `first`: in the place of the first photo. */
  const send = async (file: File | undefined, first: boolean) => {
    if (!file) return;
    const small = await smallPhoto(file);
    if (typeof small === "string") return setProblem(small);
    const form = new FormData();
    form.set("photo", small, "photo.jpg");
    if (first) {
      form.set("version", String(post.version));
      if (await change(changeNewsPhoto(post.id, form))) forget(FIRST);
      return;
    }
    // The same id when somebody chooses the same photo again after a lost answer.
    const same = added.current?.file.name === file.name && added.current.file.size === file.size && added.current.file.lastModified === file.lastModified;
    if (!same) added.current = { file, id: generateUuidV4() };
    form.set("id", added.current?.id ?? generateUuidV4());
    if (await change(addNewsPhoto(post.id, form))) added.current = null;
  };

  const remove = (id: string) => {
    if (!window.confirm(t("confirmRemovePhoto"))) return;
    void change(id === FIRST ? removeNewsPhoto(post.id, post.version) : removeNewsMorePhoto(post.id, id)).then((gone) => gone && forget(id));
  };

  const save = async () => {
    const words = { ...base, ...intoPlace(own) };
    const next: NewsChange = {};
    for (const word of WORDS) if (words[word].trim() !== base[word]) next[word] = words[word].trim();
    const another = photos.filter((p) => captions[p.id] !== undefined && captions[p.id].trim() !== p.caption);
    if (another.some((p) => p.id === FIRST)) Object.assign(next, captionIn(captions[FIRST]));
    if (Object.keys(next).length && !(await act(changeNews(post.id, post.version, next)))) return;
    for (const { id } of another) {
      if (id !== FIRST && !(await change(changeNewsCaption(post.id, id, captionIn(captions[id]))))) return;
    }
    onClose();
  };

  return (
    <div className="space-y-4 border-t border-border pt-3.5">
      <LanguageSwitch lang={lang} onLang={setLang} />
      <WordFields base={base} own={own} onOwn={setOwn} lang={lang} onLang={setLang} />
      {post.line && (
        <p className="text-muted-foreground">
          {t("readyLine")}: <span lang={lang}>{pickField(lang, post, "line")}</span>
        </p>
      )}
      <EmptyLanguage words={now} />

      {photos.length > 0 && (
        <ul className="space-y-3">
          {photos.map((photo, i) => (
            <PhotoCard
              key={photo.id}
              src={photo.src}
              number={i + 1}
              caption={captions[photo.id] ?? photo.caption}
              onCaption={(caption) => setCaptions({ ...captions, [photo.id]: caption })}
            >
              {photo.id === FIRST && !off && (
                <PhotoInput onPick={([file]) => void send(file, true)} className={PHOTO_BUTTON}>
                  <Images className="h-5 w-5 shrink-0" aria-hidden="true" />
                  {t("changePhoto")}
                </PhotoInput>
              )}
              <button type="button" disabled={off} onClick={() => remove(photo.id)} className={PHOTO_BUTTON}>
                <X className="h-5 w-5 shrink-0" aria-hidden="true" />
                {t("delete")}
              </button>
            </PhotoCard>
          ))}
        </ul>
      )}
      {photos.length < PHOTOS_MAX && !off && (
        <div className="grid grid-cols-2 gap-2">
          <PhotoInput camera onPick={([file]) => void send(file, !photos.length)} className={cn(PHOTO_BUTTON, "px-2")}>
            <Camera className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("takePhoto")}
          </PhotoInput>
          <PhotoInput onPick={([file]) => void send(file, !photos.length)} className={cn(PHOTO_BUTTON, "px-2")}>
            <Images className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("addPhoto")}
          </PhotoInput>
        </div>
      )}
      {sending && (
        <p role="status" className="rounded-xl bg-secondary p-3.5 font-semibold">
          {t("sending")}
        </p>
      )}
      {photos.length > 0 && (
        <EveryoneSwitch
          checked={post.photo === "EVERYONE"}
          disabled={off}
          onChange={(on) => void act(changeNews(post.id, post.version, { photo_public: on }))}
        />
      )}
      {problem && (
        <p role="alert" className={PROBLEM}>
          {t(t.has(`refused.${problem}`) ? `refused.${problem}` : "refused.failed")}
        </p>
      )}
      <div className="grid grid-cols-2 gap-2">
        <button type="button" disabled={off} onClick={() => void save()} className={cn(BUTTON, DARK)}>
          {t("save")}
        </button>
        <button type="button" onClick={onClose} className={cn(BUTTON, LINE)}>
          {t("cancel")}
        </button>
      </div>
    </div>
  );
}
