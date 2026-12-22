import { EventPeoplePage } from "@/components/domain/events/event-people";

export default async function PeoplePage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <EventPeoplePage slug={slug} />;
}
