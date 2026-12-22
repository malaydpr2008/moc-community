import { VolunteerRequests } from "@/components/domain/volunteers/volunteer-requests";

export default async function VolunteersPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <VolunteerRequests slug={slug} />;
}
