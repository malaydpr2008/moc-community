"use client";

import { useParams, useSearchParams } from "next/navigation";

import { DirectPodiumScorer } from "@/components/domain/events/direct-podium-scorer";

export default function DirectPodiumScorerPage() {
  const params = useParams<{ categoryId: string }>();
  const searchParams = useSearchParams();
  const categoryId = String(params?.categoryId ?? "");
  const rawTab = searchParams.get("tab");
  const initialTab = rawTab === "podium" ? "podium" : rawTab === "heats" ? "heats" : undefined;

  return (
    <div className="mx-auto w-full max-w-4xl min-w-0 py-2">
      <DirectPodiumScorer categoryId={categoryId} initialTab={initialTab} />
    </div>
  );
}
