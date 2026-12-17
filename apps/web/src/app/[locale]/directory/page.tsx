"use client";

import * as React from "react";
import { Search, Phone, Briefcase } from "lucide-react";
import { useTranslations } from "next-intl";
import { apiFetch, type DirectoryMember } from "@moc-community/api-client";

import { Link, useRouter } from "@/i18n/routing";
import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { localDb } from "@/lib/offline/db";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function DirectoryPage() {
  const t = useTranslations("directory");
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const { isOnline } = useSync();

  const [query, setQuery] = React.useState("");
  const [members, setMembers] = React.useState<DirectoryMember[]>([]);
  const [fetching, setFetching] = React.useState(true);

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) {
      router.replace("/auth/login?next=/directory");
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
        ? `/api/v1/directory/?q=${encodeURIComponent(query.trim())}`
        : "/api/v1/directory/";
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
          <h1 className="text-2xl font-extrabold tracking-tight">{t("title")}</h1>
          <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>
        <Link href="/me" className="text-xs font-semibold text-primary hover:underline">
          {t("optInCallout")}
        </Link>
      </div>

      <div className="relative max-w-lg">
        <Search className="pointer-events-none absolute left-3 top-3.5 h-4 w-4 text-muted-foreground" />
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t("searchPlaceholder")}
          className="pl-9"
        />
      </div>

      {fetching ? (
        <p className="text-sm text-muted-foreground">{t("loading")}</p>
      ) : members.length === 0 ? (
        <Card>
          <CardContent className="p-8 text-center text-sm text-muted-foreground">
            {t("emptyState")}
          </CardContent>
        </Card>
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
                  <CardTitle className="truncate">{m.full_name}</CardTitle>
                  {m.age_group && <CardDescription>{m.age_group}</CardDescription>}
                </div>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                {m.work_occupation && (
                  <div className="flex items-center gap-2 text-muted-foreground">
                    <Briefcase className="h-3.5 w-3.5 shrink-0" />
                    <span>{m.work_occupation}</span>
                  </div>
                )}
                {m.phone && (
                  <div className="flex items-center gap-2 font-mono tabular-nums text-foreground">
                    <Phone className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
                    <span>{m.phone}</span>
                  </div>
                )}
                {Array.isArray(m.skills_interests) && m.skills_interests.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {m.skills_interests.map((tag) => (
                      <Badge key={String(tag)} variant="secondary">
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
