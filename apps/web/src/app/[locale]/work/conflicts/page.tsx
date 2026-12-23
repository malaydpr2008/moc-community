"use client";

import * as React from "react";
import { ShieldAlert, CheckCircle2, RotateCcw, Pencil } from "lucide-react";
import { useTranslations } from "next-intl";
import { apiFetch, type SyncConflict } from "@moc-community/api-client";

import { useRouter } from "@/i18n/routing";
import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { plainError } from "@/lib/connection";

function formatVal(val: unknown): string {
  if (val === null || val === undefined || val === "") return "—";
  if (Array.isArray(val)) return val.join(", ");
  if (typeof val === "object") return JSON.stringify(val);
  return String(val);
}

export default function WorkConflictsPage() {
  const t = useTranslations("conflicts");
  const tWork = useTranslations("work");
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const { refreshOfflineCache } = useSync();

  const [statusFilter, setStatusFilter] = React.useState<"OPEN" | "ALL">("OPEN");
  const [entityFilter, setEntityFilter] = React.useState<string>("ALL");
  const [conflicts, setConflicts] = React.useState<SyncConflict[]>([]);
  const [forbidden, setForbidden] = React.useState(false);
  const [loading, setLoading] = React.useState(true);
  const [editingId, setEditingId] = React.useState<string | null>(null);
  const [manualValues, setManualValues] = React.useState<Record<string, string>>({});
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) {
      router.replace("/auth/login?next=/work/conflicts");
    }
  }, [isLoading, session.authenticated, router]);

  const loadConflicts = React.useCallback(async () => {
    if (!session.authenticated) return;
    setLoading(true);
    setError(null);
    const res = await apiFetch<SyncConflict[]>(`/api/v1/conflicts/?status=${statusFilter}`);
    if (res.status === 403) {
      setForbidden(true);
      setLoading(false);
      return;
    }
    setForbidden(false);
    setConflicts(res.ok && res.data ? res.data : []);
    setLoading(false);
  }, [session.authenticated, statusFilter]);

  React.useEffect(() => {
    void loadConflicts();
  }, [loadConflicts]);

  if (isLoading || !session.authenticated) return null;

  if (forbidden) {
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

  const handleResolve = async (
    conflictId: string,
    action: "ACCEPTED" | "REVERTED" | "MANUALLY_EDITED",
    overrides?: Record<string, unknown>,
  ) => {
    setError(null);
    const res = await apiFetch<SyncConflict>(`/api/v1/conflicts/${conflictId}/resolve/`, {
      method: "POST",
      body: JSON.stringify({ action, manual_overrides: overrides ?? null }),
    });
    if (!res.ok) {
      setError(plainError(res));
      return;
    }
    setEditingId(null);
    await loadConflicts();
    await refreshOfflineCache();
  };

  const openInlineEditor = (c: SyncConflict) => {
    const init: Record<string, string> = {};
    const fields = Array.isArray(c.conflicting_fields) ? (c.conflicting_fields as string[]) : [];
    const merged = (c.merged_snapshot || {}) as Record<string, unknown>;
    for (const f of fields) {
      init[f] = formatVal(merged[f]) === "—" ? "" : formatVal(merged[f]);
    }
    setManualValues(init);
    setEditingId(c.id);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">{t("title")}</h1>
          <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          <Button
            type="button"
            size="sm"
            variant={statusFilter === "OPEN" ? "default" : "outline"}
            onClick={() => setStatusFilter("OPEN")}
          >
            {t("filterOpen")}
          </Button>
          <Button
            type="button"
            size="sm"
            variant={statusFilter === "ALL" ? "default" : "outline"}
            onClick={() => setStatusFilter("ALL")}
          >
            {t("filterAll")}
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {["ALL", "Match", "PerformanceEntry", "JudgeScore", "MemberProfile"].map((et) => (
          <Button
            key={et}
            type="button"
            size="sm"
            variant={entityFilter === et ? "default" : "outline"}
            onClick={() => setEntityFilter(et)}
          >
            {et}
          </Button>
        ))}
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-200"
        >
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-muted-foreground">{t("loading")}</p>
      ) : conflicts.filter((c) => entityFilter === "ALL" || c.entity_type === entityFilter).length === 0 ? (
        <Card>
          <CardContent className="p-8 text-center text-sm text-muted-foreground">
            {t("emptyState")}
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {conflicts
            .filter((c) => entityFilter === "ALL" || c.entity_type === entityFilter)
            .map((c) => {
            const fields = Array.isArray(c.conflicting_fields)
              ? (c.conflicting_fields as string[])
              : [];
            const prev = (c.server_snapshot || {}) as Record<string, unknown>;
            const inc = (c.incoming_payload || {}) as Record<string, unknown>;
            const merged = (c.merged_snapshot || {}) as Record<string, unknown>;
            const isOpen = c.resolution_status === "OPEN";

            return (
              <Card key={c.id}>
                <CardHeader>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <CardTitle className="text-base">
                        {c.entity_type} •{" "}
                        <span className="font-mono text-xs text-muted-foreground">
                          {c.entity_id}
                        </span>
                      </CardTitle>
                      <CardDescription>
                        {t("actorLabel")}: {c.incoming_actor_name} •{" "}
                        {new Date(c.created_at).toLocaleString()}
                      </CardDescription>
                    </div>
                    <Badge
                      variant={isOpen ? "default" : "sports"}
                      className={isOpen ? "bg-rose-600 text-white" : ""}
                    >
                      {c.resolution_status}
                    </Badge>
                  </div>
                  <div className="flex flex-wrap gap-1.5 pt-2">
                    {fields.map((f) => (
                      <Badge key={f} variant="preview" className="font-mono">
                        {f}
                      </Badge>
                    ))}
                  </div>
                </CardHeader>

                <CardContent className="space-y-4">
                  {/* 3-Column Desktop / Stacked Mobile Comparison */}
                  <div className="grid grid-cols-1 gap-3 text-xs lg:grid-cols-3">
                    <div className="rounded-xl border border-border bg-secondary/40 p-3 space-y-1">
                      <p className="font-bold uppercase text-muted-foreground">
                        1. {t("colPreviousServer")}
                      </p>
                      {fields.map((f) => (
                        <div key={f}>
                          <span className="font-mono text-muted-foreground">{f}:</span>{" "}
                          <span className="font-medium">{formatVal(prev[f])}</span>
                        </div>
                      ))}
                    </div>

                    <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3 dark:border-amber-900 dark:bg-amber-950/30 space-y-1">
                      <p className="font-bold uppercase text-amber-800 dark:text-amber-300">
                        2. {t("colIncomingOffline")}
                      </p>
                      {fields.map((f) => (
                        <div key={f}>
                          <span className="font-mono text-muted-foreground">{f}:</span>{" "}
                          <span className="font-bold">{formatVal(inc[f])}</span>
                        </div>
                      ))}
                    </div>

                    <div className="rounded-xl border-2 border-emerald-400 bg-emerald-50/40 p-3 dark:border-emerald-700 dark:bg-emerald-950/30 space-y-1">
                      <p className="font-bold uppercase text-emerald-800 dark:text-emerald-300">
                        3. {t("colMergedCurrent")}
                      </p>
                      {fields.map((f) => (
                        <div key={f}>
                          <span className="font-mono text-muted-foreground">{f}:</span>{" "}
                          <span className="font-bold">{formatVal(merged[f])}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Inline Conflicting-Field Editor */}
                  {editingId === c.id && (
                    <div className="rounded-xl border border-border bg-background p-4 space-y-3">
                      <p className="text-xs font-bold">{t("inlineEditorTitle")}</p>
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        {fields.map((f) => (
                          <div key={f} className="space-y-1">
                            <Label htmlFor={`manual-${c.id}-${f}`} className="font-mono text-xs">
                              {f}
                            </Label>
                            <Input
                              id={`manual-${c.id}-${f}`}
                              value={manualValues[f] ?? ""}
                              onChange={(e) =>
                                setManualValues((prevMap) => ({
                                  ...prevMap,
                                  [f]: e.target.value,
                                }))
                              }
                            />
                          </div>
                        ))}
                      </div>
                      <div className="flex justify-end gap-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          onClick={() => setEditingId(null)}
                        >
                          {t("cancelEdit")}
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          onClick={() => void handleResolve(c.id, "MANUALLY_EDITED", manualValues)}
                        >
                          {t("saveManualEdit")}
                        </Button>
                      </div>
                    </div>
                  )}

                  {/* Action Buttons */}
                  {isOpen && (
                    <div className="flex flex-wrap justify-end gap-2 border-t border-border pt-3">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => void handleResolve(c.id, "REVERTED")}
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        {t("revertServer")}
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => openInlineEditor(c)}
                      >
                        <Pencil className="h-3.5 w-3.5" />
                        {t("editManually")}
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        onClick={() => void handleResolve(c.id, "ACCEPTED")}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {t("acceptMerged")}
                      </Button>
                    </div>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
