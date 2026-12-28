"use client";

import { useParams, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { Nothing } from "@/components/domain/event-desk/bits";
import { PapersPage } from "@/components/domain/events/papers/papers-page";
import { useSignedIn } from "@/components/domain/news/bits";

function Papers() {
  const { slug } = useParams<{ slug: string }>();
  const query = useSearchParams().toString();
  const t = useTranslations("papers");
  const signedIn = useSignedIn(`/work/events/${slug}/paperwork${query ? `?${query}` : ""}`);
  const { session } = useAuth();
  if (!signedIn) return null;
  // The frame around the page knows the event only for people of the workspace.
  if (!session.has_workspace_access) return <Nothing>{t("denied")}</Nothing>;
  return <PapersPage />;
}

export default function PaperworkPage() {
  return (
    <Suspense>
      <Papers />
    </Suspense>
  );
}
