"use client";

import { ShieldAlert } from "lucide-react";
import { useParams, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense, useEffect } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { EventPage } from "@/components/domain/event-desk/event-page";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useRouter } from "@/i18n/routing";

function WorkEventManagerContent() {
  const params = useParams<{ slug: string }>();
  const searchParams = useSearchParams();
  const slug = String(params?.slug ?? "");
  const query = searchParams.toString();
  const router = useRouter();
  const tWork = useTranslations("work");
  const { session, isLoading } = useAuth();

  useEffect(() => {
    if (!isLoading && !session.authenticated) {
      const nextPath = `/work/events/${slug}${query ? `?${query}` : ""}`;
      router.replace(`/auth/login?next=${encodeURIComponent(nextPath)}`);
    }
  }, [isLoading, session.authenticated, router, slug, query]);

  if (isLoading || !session.authenticated) return null;

  if (!session.has_workspace_access) {
    return (
      <Card className="mx-auto max-w-lg text-center">
        <CardHeader className="items-center">
          <ShieldAlert className="h-10 w-10 text-destructive" />
          <CardTitle className="pt-2">{tWork("accessDeniedTitle")}</CardTitle>
          <CardDescription>{tWork("accessDeniedBody")}</CardDescription>
        </CardHeader>
      </Card>
    );
  }

  return <EventPage />;
}

/** One event in the workspace, for whoever has a task there (spec 039). */
export default function WorkEventManagerPage() {
  return (
    <Suspense fallback={null}>
      <WorkEventManagerContent />
    </Suspense>
  );
}
