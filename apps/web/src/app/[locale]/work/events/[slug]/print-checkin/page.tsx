import { ParticipantPrintView } from "@/components/domain/events/participant-print-view";

export default async function StaffCheckInPrintPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  return <ParticipantPrintView festivalSlug={slug} mode="staff" />;
}
