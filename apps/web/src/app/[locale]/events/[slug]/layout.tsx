import type { FestivalList, FestivalSections } from "@moc-community/api-client";

import { EventScope } from "@/components/domain/event-site/event-scope";
import { fetchPublicJson } from "@/lib/site/server";

/**
 * An event is a small site of its own (spec 015 US2). Since spec 038 its menu is the site's one menu,
 * so a page starts with its own content and not with the event's header again.
 */
export default async function EventLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { slug } = await params;
  const path = `/api/v1/festivals/${encodeURIComponent(slug)}`;
  const [festival, sections] = await Promise.all([
    fetchPublicJson<FestivalList>(`${path}/`, 30),
    fetchPublicJson<FestivalSections>(`${path}/sections/`, 30),
  ]);
  const event =
    festival && festival.is_published !== false
      ? {
          slug: festival.slug ?? slug,
          title: festival.title ?? "",
          title_hi: festival.title_hi ?? "",
          sections,
        }
      : null;

  return (
    <EventScope slug={event?.slug ?? slug} event={event}>
      {children}
    </EventScope>
  );
}
