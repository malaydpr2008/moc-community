"use client";

import type { NewsPost } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";

import { useAuth } from "@/components/domain/auth-provider";
import { Shot } from "@/components/domain/coverage/shot";
import { WhenAndWhere } from "@/components/domain/news/story-facts";
import { Link } from "@/i18n/routing";
import { frame, seesPhoto } from "@/lib/events/coverage";
import { headline, tagOf } from "@/lib/events/news";
import { newsPhotoPath } from "@/lib/events/news-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** One story in a list, with a small photo on the right. `large`: the first one of the page. */
export function NewsRow({ post, time, large = false }: { post: NewsPost; time: string; large?: boolean }) {
  const t = useTranslations("news");
  const locale = useLocale();
  const { session } = useAuth();
  const { title, small } = headline(post, locale);
  const text = pickField(locale, post, "body") || small;
  const href = `/events/${post.event_slug}/news/${post.id}`;
  // A visitor finds the way to a photo for members on the page of the news itself.
  const photo = seesPhoto(post, session.authenticated);
  const shot = (ratio: number) => (
    <Shot href={href} src={newsPhotoPath(post.id, true, post.photo_key)} alt="" ratio={ratio} eager={large} small={!large} className={large ? "rounded-xl" : "rounded-lg"} />
  );
  const Title = large ? "h2" : "h3";
  return (
    <article className={cn("group", large ? "space-y-3" : "flex items-start gap-3")}>
      {large && photo && shot(frame(post.photo_ratio, 1.2))}
      <div className="min-w-0 flex-1 space-y-1">
        <p className="break-words leading-[22px]">
          <span className="font-bold text-primary">{tagOf(post, locale, (kind) => t(`kind.${kind}`))}</span>{" "}
          <span className="text-muted-foreground">{time}</span>
        </p>
        <Title
          className={cn("break-words font-heading font-extrabold", large ? "text-[24px] leading-[30px] lg:text-[30px] lg:leading-9" : "text-[18px] leading-6")}
        >
          <Link
            href={href}
            className="rounded-md group-hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {title}
          </Link>
        </Title>
        {large && <WhenAndWhere at={post.begins_at} place={pickField(locale, post, "place")} />}
        {large && text && <p className="line-clamp-3 whitespace-pre-line break-words">{text}</p>}
      </div>
      {!large && photo && <div className="w-27 shrink-0">{shot(1.25)}</div>}
    </article>
  );
}
