import { ParticipantPrintView } from "@/components/domain/events/participant-print-view";
import { printMessages } from "@/i18n/print-messages";

export default async function StaffCheckInPrintPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  return <ParticipantPrintView festivalSlug={slug} mode="staff" messages={printMessages} />;
}
