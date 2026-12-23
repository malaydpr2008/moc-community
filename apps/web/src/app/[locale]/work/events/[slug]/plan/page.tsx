import { PlanPage } from "@/components/domain/control/plan-page";

export default async function PlanTheDaysPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <PlanPage slug={slug} />;
}
