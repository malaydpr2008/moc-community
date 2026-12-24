"use client";

import { useParams, useSearchParams } from "next/navigation";

import { useAuth } from "@/components/domain/auth-provider";
import { StageCallingQueuePanel } from "@/components/domain/events/stage-calling-queue-panel";

export default function StageCallingQueuePage() {
  const params = useParams<{ categoryId: string }>();
  const searchParams = useSearchParams();
  const { session } = useAuth();
  const categoryId = String(params?.categoryId ?? "");
  const rawMode = searchParams.get("mode");
  const mode =
    rawMode === "setup"
      ? "setup"
      : rawMode === "backstage"
        ? "backstage"
        : "auto";

  return (
    <div className="mx-auto w-full max-w-4xl min-w-0 py-2">
      <StageCallingQueuePanel
        categoryId={categoryId}
        mode={mode}
        canManage={Boolean(session.is_global_admin)}
        canOrder={(session.profile?.roles ?? []).some((r) => r.role === "STAGE" || r.role === "EVENT_ADMIN")}
      />
    </div>
  );
}
