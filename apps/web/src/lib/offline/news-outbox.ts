/**
 * Spec 013 FR-016: news with its photo waits on the phone until it is sent. It has its own table,
 * because the ordinary queue sends JSON and a photo is a file. Only the person who wrote it can send
 * it, and it stays when they sign out.
 */

import { orOffline } from "@/lib/connection";
import { afterSending } from "@/lib/events/news";
import { sendNews } from "@/lib/events/news-api";
import { localDb, type LocalNewsItem } from "@/lib/offline/db";

/** For showing: without the photo, which can be large. */
export type WaitingNews = Omit<LocalNewsItem, "photo">;

export async function listWaitingNews(): Promise<WaitingNews[]> {
  const items = await localDb.news_outbox.orderBy("created_at").toArray();
  return items.map((item) => {
    const rest: WaitingNews & { photo?: unknown } = { ...item };
    delete rest.photo;
    return rest;
  });
}

function formOf(item: LocalNewsItem): FormData {
  const form = new FormData();
  for (const key of ["id", "kind", "line", "subject_type", "subject_id", "heading", "body"] as const) {
    if (item[key]) form.set(key, item[key]);
  }
  form.set("photo_public", String(item.photo_public));
  if (item.photo) form.set("photo", new File([item.photo], "photo.jpg", { type: item.photo_type }));
  return form;
}

async function run(authorId: string): Promise<number> {
  const tried = new Set<string>();
  let sent = 0;
  for (;;) {
    // Read again each time: news saved while another photo was on its way goes out too.
    const item = await localDb.news_outbox
      .orderBy("created_at")
      .filter((n) => n.author_id === authorId && n.status === "QUEUED" && !tried.has(n.id))
      .first();
    if (!item) return sent;
    tried.add(item.id);
    const res = await orOffline(sendNews(item.festival_slug, formOf(item)));
    const code = typeof res.errorBody?.code === "string" ? res.errorBody.code : undefined;
    const next = afterSending(res.status, code);
    if (next === "sent") {
      await localDb.news_outbox.delete(item.id);
      sent += 1;
    } else if (next === "stop") {
      return sent;
    } else if (next !== "later") {
      await localDb.news_outbox.update(item.id, { status: "REFUSED", error: next.refused });
    }
  }
}

let running: Promise<number> | null = null;

/** Sends what waits, one after the other, and answers how many went out. */
export async function sendWaitingNews(authorId: string): Promise<number> {
  // A run that is going on may have looked before the newest one was saved, so another follows it.
  if (running) await running.catch(() => 0);
  running ??= run(authorId).finally(() => {
    running = null;
  });
  return running;
}

export async function sendNewsAgain(id: string): Promise<void> {
  await localDb.news_outbox.update(id, { status: "QUEUED", error: "" });
}

export async function removeWaitingNews(id: string): Promise<void> {
  await localDb.news_outbox.delete(id);
}
