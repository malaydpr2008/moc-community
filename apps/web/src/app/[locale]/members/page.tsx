"use client";

import * as React from "react";
import { Search, Phone, Briefcase, MessageCircle } from "lucide-react";
import { useTranslations } from "next-intl";
import { apiFetch, type DirectoryMember } from "@moc-community/api-client";

import { Link, useRouter } from "@/i18n/routing";
import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { localDb } from "@/lib/offline/db";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

/** Find samaj people (spec 015 US5): members who chose to be seen, with only what they allowed. */
export default function MembersPage() {
  const t = useTranslations("members");
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const { isOnline } = useSync();

  const [query, setQuery] = React.useState("");
  const [members, setMembers] = React.useState<DirectoryMember[]>([]);
  const [fetching, setFetching] = React.useState(true);

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) {
      router.replace("/auth/login?next=/members");
    }
  }, [isLoading, session.authenticated, router]);

  React.useEffect(() => {
    if (!session.authenticated) return;
    const handle = setTimeout(async () => {
      setFetching(true);
      const qLower = query.trim().toLowerCase();
      if (!isOnline) {
        const cached = await localDb.members.where("scope").equals("directory").toArray();
        const filtered = qLower
          ? cached.filter(
              (m) =>
                m.full_name.toLowerCase().includes(qLower) ||
                (m.work_occupation || "").toLowerCase().includes(qLower) ||
                (m.skills_interests || []).some((s) => s.toLowerCase().includes(qLower)),
            )
          : cached;
        setMembers(filtered as unknown as DirectoryMember[]);
        setFetching(false);
        return;
      }

      const url = query.trim()
        ? `/api/v1/members/?q=${encodeURIComponent(query.trim())}`
        : "/api/v1/members/";
      const res = await apiFetch<DirectoryMember[]>(url);
      if (res.ok && res.data) {
        setMembers(res.data);
      } else {
        const cached = await localDb.members.where("scope").equals("directory").toArray();
        setMembers(cached as unknown as DirectoryMember[]);
      }
      setFetching(false);
    }, 200);
    return () => clearTimeout(handle);
  }, [query, session.authenticated, isOnline]);

  if (isLoading || !session.authenticated) {
    return null;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-extrabold leading-tight tracking-tight lg:text-[34px]">{t("title")}</h1>
          <p className="text-base text-muted-foreground">{t("subtitle")}</p>
        </div>
        <Link href="/me" className="inline-flex min-h-12 items-center text-base font-semibold text-primary underline underline-offset-4">
          {t("optInCallout")}
        </Link>
      </div>

      <div className="relative max-w-lg">
        <Search className="pointer-events-none absolute left-3 top-3.5 h-5 w-5 text-muted-foreground" />
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t("searchPlaceholder")}
          className="pl-10"
        />
      </div>

      {fetching ? (
        <p className="text-base text-muted-foreground">{t("loading")}</p>
      ) : members.length === 0 ? (
        <p className="rounded-xl bg-secondary p-5">{t("emptyState")}</p>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {members.map((m) => (
            <Card key={m.id}>
              <CardHeader className="flex-row items-center gap-3 space-y-0">
                {m.avatar_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={m.avatar_url}
                    alt={m.full_name}
                    className="h-12 w-12 shrink-0 rounded-full border border-border object-cover"
                  />
                ) : (
                  <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-accent text-base font-bold text-accent-foreground">
                    {m.full_name.slice(0, 1).toUpperCase()}
                  </div>
                )}
                <div className="min-w-0">
                  <CardTitle className="truncate">
                    {/* Spec 011: the member's page with their medals. */}
                    <Link href={`/members/${m.id}`} className="inline-flex min-h-12 items-center hover:text-primary hover:underline">
                      {m.full_name}
                    </Link>
                  </CardTitle>
                  {m.age_group && <CardDescription>{m.age_group}</CardDescription>}
                </div>
              </CardHeader>
              <CardContent className="space-y-2.5 text-base">
                {m.work_occupation && (
                  <div className="flex items-center gap-2 text-muted-foreground">
                    <Briefcase className="h-3.5 w-3.5 shrink-0" />
                    <span>{m.work_occupation}</span>
                  </div>
                )}
                {m.phone && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    <a
                      href={`tel:${m.phone.replace(/[^\d+]/g, "")}`}
                      className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-3 text-base font-semibold hover:bg-secondary"
                    >
                      <Phone className="h-4 w-4 text-emerald-600" />
                      {t("call")}
                    </a>
                    <a
                      href={`https://wa.me/${m.phone.replace(/\D/g, "")}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-3 text-base font-semibold hover:bg-secondary"
                    >
                      <MessageCircle className="h-4 w-4 text-emerald-600" />
                      {t("whatsapp")}
                    </a>
                  </div>
                )}
                {Array.isArray(m.skills_interests) && m.skills_interests.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {m.skills_interests.map((tag) => (
                      <Badge key={String(tag)} variant="secondary" className="text-base">
                        {String(tag)}
                      </Badge>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
