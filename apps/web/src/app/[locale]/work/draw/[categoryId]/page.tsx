"use client";

import { useParams, useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { PageHead } from "@/components/domain/event-desk/bits";
import { DrawEditor } from "@/components/domain/event-desk/draw-editor";
import { fetchCategoryDetail } from "@/lib/events/api";
import { deskHref } from "@/lib/event-desk";
import { pickField } from "@/lib/pick";

/** The draw of one group on a page of its own, for links from other places. In an event it stands under its game. */
export default function DrawPage() {
  const params = useParams<{ categoryId: string }>();
  const slug = useSearchParams().get("event") || "";
  const categoryId = String(params?.categoryId ?? "");
  const t = useTranslations("draw");
  const locale = useLocale();
  const [name, setName] = useState("");

  useEffect(() => {
    void fetchCategoryDetail(categoryId)
      .then((res) => {
        if (res.ok && res.data) setName(pickField(locale, res.data, "name"));
      })
      .catch(() => {});
  }, [categoryId, locale]);

  // The old address of a group opens it under its game.
  const href = slug ? `${deskHref(slug)}#category-${categoryId}` : "/work/events";
  return (
    <div className="mx-auto max-w-5xl space-y-4 pb-8">
      <PageHead title={t("title")} sub={name} back={{ href, label: t("back") }} />
      <DrawEditor categoryId={categoryId} slug={slug} entriesHref={href} matchesHref={href} />
    </div>
  );
}
