"use client";

import { PageDesk } from "@/components/domain/control/page-desk";
import { useRouter } from "@/i18n/routing";

/** The sheet on the page of a match, which the server draws again after a change. */
export function MatchDesk({ slug, festivalId }: { slug: string; festivalId?: string | null }) {
  const router = useRouter();
  return <PageDesk slug={slug} festivalId={festivalId} onChanged={() => router.refresh()} />;
}
