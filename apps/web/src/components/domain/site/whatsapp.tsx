"use client";

import { Check, MessageCircle, UsersRound } from "lucide-react";
import { useTranslations } from "next-intl";

import { SECTION_TITLE } from "@/components/domain/site/plain-list";
import { useSite } from "@/components/domain/site-provider";
import { useOpened } from "@/components/domain/use-opened";
import { Link } from "@/i18n/routing";
import { cn } from "@/lib/utils";

const RING = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
export const GREEN = "bg-[#0b6b4b] text-white hover:bg-[#08553b]";
const BUTTON = cn("inline-flex min-h-14 w-full items-center justify-center gap-2.5 rounded-[10px] px-5 text-[17px] font-bold sm:w-auto", RING);
export const GREEN_BUTTON = cn(BUTTON, GREEN);
const SMALL = cn("inline-flex min-h-12 shrink-0 items-center justify-center rounded-lg px-3.5 text-base font-semibold", RING);
const SMALL_LINED = cn(SMALL, "border border-border bg-card hover:border-primary");
const ROW = "flex flex-wrap items-center gap-x-3 gap-y-2";
const LINE = "rounded-xl border border-border p-2.5 pl-3.5 print:hidden";

interface Way {
  link: string;
  /** Whether it was opened on this phone. */
  opened: boolean;
  open: () => void;
}

/** The channel and the group for everybody (spec 053). No link in the site settings: nothing about it is shown. */
export function useWhatsApp(): { channel: Way | null; group: Way | null } {
  const { whatsappChannel, whatsappGroup } = useSite().site;
  const [channelOpened, openChannel] = useOpened("moc:channel");
  // A group can get another link, for example when it is full. Then it is a new offer.
  const [groupOpened, openGroup] = useOpened(`moc:group:${whatsappGroup}`);
  return {
    channel: whatsappChannel ? { link: whatsappChannel, opened: channelOpened, open: openChannel } : null,
    group: whatsappGroup ? { link: whatsappGroup, opened: groupOpened, open: openGroup } : null,
  };
}

/** `noreferrer`: WhatsApp is not told which page the person came from. */
function Out({ way, className, children }: { way: Way; className?: string; children: React.ReactNode }) {
  return (
    <a href={way.link} target="_blank" rel="noopener noreferrer" onClick={way.open} className={className}>
      {children}
    </a>
  );
}

/** Straight into the channel. The group has no such link: before it opens, a page must say that numbers are seen there. */
export function ChannelLink({ className, children }: { className?: string; children: React.ReactNode }) {
  const { channel } = useWhatsApp();
  if (!channel) return null;
  return (
    <Out way={channel} className={className}>
      {children}
    </Out>
  );
}

/** For small places: the page with both ways, which has room for the words about the numbers. */
export function WhatsAppPageLink({ className }: { className?: string }) {
  const t = useTranslations("whatsapp");
  const { channel, group } = useWhatsApp();
  if (!channel && !group) return null;
  return (
    <Link href="/whatsapp" className={className}>
      <MessageCircle className="h-5 w-5 shrink-0" aria-hidden="true" />
      {t("title")}
    </Link>
  );
}

/** Beside the title of an event day: one tap into the channel. Once that was done, it leads quietly to the page with both. */
export function WhatsAppButton() {
  const t = useTranslations("whatsapp");
  const { channel, group } = useWhatsApp();
  const first = channel ?? group;
  if (!first) return null;
  const look = cn(
    "inline-flex min-h-12 shrink-0 items-center gap-2 whitespace-pre rounded-[10px] px-3 text-base font-bold leading-5 print:hidden",
    RING,
    first.opened ? "border border-input hover:border-primary" : GREEN,
  );
  const inside = (
    <>
      <MessageCircle className="h-6 w-6 shrink-0" aria-hidden="true" />
      {t(first.opened ? "name" : "button")}
    </>
  );
  if (channel && !channel.opened) {
    return (
      <Out way={channel} className={look}>
        {inside}
      </Out>
    );
  }
  return (
    <Link href="/whatsapp" className={look}>
      {inside}
    </Link>
  );
}

function Opened({ kind, way }: { kind: "channel" | "group"; way: Way }) {
  const t = useTranslations("whatsapp");
  return (
    <div className={ROW}>
      <Check className="h-5 w-5 shrink-0 text-success" strokeWidth={3} aria-hidden="true" />
      <p role="status" className="min-w-0 flex-1 basis-32 font-semibold">
        {t(`opened.${kind}`)}
      </p>
      <Out way={way} className={SMALL_LINED}>
        {t("again")}
      </Out>
    </div>
  );
}

/**
 * The large box, at most once on a page. The channel comes first, because the others see no number there. What was
 * opened on this phone gets small, and once nothing is left to open, only lines stay.
 */
export function WhatsAppBox({ title }: { title?: string }) {
  const t = useTranslations("whatsapp");
  const { channel, group } = useWhatsApp();
  if (!channel && !group) return null;
  const done = {
    channel: channel?.opened && <Opened kind="channel" way={channel} />,
    group: group?.opened && <Opened kind="group" way={group} />,
  };
  if ((!channel || done.channel) && (!group || done.group)) {
    return (
      <div className={cn(LINE, "space-y-2.5")}>
        {done.channel}
        {done.group}
      </div>
    );
  }
  return (
    <section className="space-y-3 rounded-[14px] bg-[#e3f1eb] p-4 dark:bg-emerald-950/40 print:hidden">
      <div className="flex items-start gap-3">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#0b6b4b] text-white">
          <MessageCircle className="h-6 w-6" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <h2 className={SECTION_TITLE}>{title ?? t("title")}</h2>
          <p>{t("text")}</p>
        </div>
      </div>
      <div className="flex flex-col gap-2.5 sm:flex-row sm:flex-wrap">
        {channel &&
          (done.channel || (
            <Out way={channel} className={GREEN_BUTTON}>
              <MessageCircle className="h-5 w-5 shrink-0" aria-hidden="true" />
              {t("follow")}
            </Out>
          ))}
        {group &&
          (done.group || (
            <Out
              way={group}
              className={cn(BUTTON, "border-2 border-[#0b6b4b] bg-background text-[#0b6b4b] hover:bg-secondary dark:border-emerald-500 dark:text-emerald-300")}
            >
              <UsersRound className="h-5 w-5 shrink-0" aria-hidden="true" />
              {t("join")}
            </Out>
          ))}
      </div>
      <p>{t(channel && group ? "words.both" : channel ? "words.channel" : "words.group")}</p>
    </section>
  );
}

/** One line for pages where people look at something else. */
export function ChannelLine({ text }: { text: "live" | "results" | "news" }) {
  const t = useTranslations("whatsapp");
  const { channel } = useWhatsApp();
  if (!channel) return null;
  return (
    <div className={cn(ROW, LINE)}>
      <MessageCircle className="h-5 w-5 shrink-0 text-success" aria-hidden="true" />
      <p className="min-w-0 flex-1 basis-40">{t(`line.${text}`)}</p>
      <ChannelLink className={channel.opened ? SMALL_LINED : cn(SMALL, GREEN)}>{t("short")}</ChannelLink>
    </div>
  );
}
