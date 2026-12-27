"use client";

import type { VolunteerList, VolunteerPerson } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { AccessPanel } from "@/components/domain/alerts/access-panel";
import { useAuth } from "@/components/domain/auth-provider";
import { Head } from "@/components/domain/control/bits";
import { useView } from "@/components/domain/control/use-view";
import { AlertsCard } from "@/components/domain/live/my-event";
import { PROBLEM, useSignedIn } from "@/components/domain/news/bits";
import { EventAdminsBox } from "@/components/domain/roles/event-admins-box";
import { ShareButton } from "@/components/domain/ShareButton";
import { GroupLink } from "@/components/domain/volunteers/group-link";
import { LoadingBox } from "@/components/ui/loading-box";
import { Switch } from "@/components/ui/switch";
import { orOffline, type OFFLINE_REPLY } from "@/lib/connection";
import { replyCode } from "@/lib/events/reply-code";
import { fetchVolunteers, setVolunteerGroup, setVolunteerTasksOff } from "@/lib/events/volunteer-api";
import { canSeeGroup, halfDays, TASKS, toggled } from "@/lib/events/volunteers";
import { pickField } from "@/lib/pick";

/** The one page for the roles of an event (spec 060). It took the place of "Volunteers" and "Event
 * admins". Site admins give every role here, event admins those of volunteers. */
export function RolesPage({ slug }: { slug: string }) {
  const t = useTranslations("control");
  const tVol = useTranslations("volunteers");
  const tTask = useTranslations("volunteer");
  const locale = useLocale();
  const { session } = useAuth();
  const ready = useSignedIn(`/work/events/${slug}/roles`);
  const view = useView();
  const [data, setData] = React.useState<VolunteerList | null>(null);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  const take = React.useCallback((res: Awaited<ReturnType<typeof fetchVolunteers>> | typeof OFFLINE_REPLY) => {
    if (res.ok && res.data) setData(res.data);
    const denied = res.status === 401 || res.status === 403;
    const isPublic = replyCode(res) === "group_is_public";
    setProblem(res.ok ? null : res.status === 0 ? "offline" : denied ? "denied" : isPublic ? "public" : "failed");
    return res.ok;
  }, []);
  const load = React.useCallback(async () => void take(await orOffline(fetchVolunteers(slug))), [slug, take]);
  React.useEffect(() => {
    if (ready) void load();
  }, [ready, load]);

  const save = async (request: ReturnType<typeof fetchVolunteers>) => {
    setBusy(true);
    const ok = take(await orOffline(request));
    setBusy(false);
    return ok;
  };

  const owner = Boolean(session.is_global_admin);
  const glance = owner && view.name === "today";
  const admins = owner && <EventAdminsBox slug={slug} glance={glance} onGlance={() => view.open("today")} onBack={view.close} />;
  if (glance) return <div className="mx-auto max-w-3xl space-y-4 pb-10">{admins}</div>;

  // "public" is said beside the link of the group.
  const alert = problem && problem !== "public" && (
    <p role="alert" className={PROBLEM}>
      {tVol(`problem.${problem}`)}
    </p>
  );
  const times = data ? halfDays(data.start_date, data.days, locale) : [];
  const aboutOffer = (p: VolunteerPerson) => {
    const chosen = times.filter((h) => p.half_days.includes(h.key));
    return [
      chosen.length === 0 || chosen.length === times.length
        ? tVol("anyTime")
        : tVol("free", { times: chosen.map((h) => tTask(h.part, { day: h.day })).join(", ") }),
      p.plays.length > 0 ? tVol("plays", { games: p.plays.map((g) => pickField(locale, g, "name")).join(", ") }) : "",
      p.age_known ? "" : tVol("ageUnknown"),
    ]
      .filter(Boolean)
      .join(" · ");
  };

  return (
    <div className="mx-auto max-w-3xl space-y-4 pb-10">
      <Head title={t("giveRole")} sub={data ? pickField(locale, data, "title") : ""} back={`/work/events/${slug}/control`} />
      {!data && !problem && <LoadingBox className="h-72 rounded-xl bg-secondary" />}
      {problem === "denied" || !data ? (
        alert
      ) : (
        <AccessPanel slug={slug} offers={data.people} aboutOffer={aboutOffer} onChanged={() => void load()}>
          {alert}
          {admins}
          <section className="space-y-3 border-t border-border pt-5">
            <h2 className="font-heading text-xl font-bold">{tVol("shareTitle")}</h2>
            <p className="text-muted-foreground">{tVol("shareHint")}</p>
            <ShareButton title={pickField(locale, data, "title")} text={tTask("shareText")} path={`/events/${slug}/volunteer`} />
            {data.manages && (
              <>
                <details>
                  <summary className="min-h-12 cursor-pointer py-3 text-[17px] font-bold">{tVol("tasksTitle")}</summary>
                  <p className="text-muted-foreground">{tVol("tasksHint")}</p>
                  <ul className="divide-y divide-border">
                    {TASKS.map((task) => (
                      <li key={task}>
                        <label className="flex min-h-14 cursor-pointer items-center justify-between gap-3 py-2">
                          <span className="text-[17px]">{tTask(`task.${task}`)}</span>
                          <Switch
                            checked={!data.tasks_off.includes(task)}
                            disabled={busy}
                            onCheckedChange={() => void save(setVolunteerTasksOff(slug, toggled(data.tasks_off, task)))}
                          />
                        </label>
                      </li>
                    ))}
                  </ul>
                </details>
                <GroupLink
                  link={data.group_link}
                  isPublic={problem === "public"}
                  count={data.people.filter(canSeeGroup).length}
                  busy={busy}
                  onSave={(link) => save(setVolunteerGroup(slug, link))}
                />
              </>
            )}
          </section>
          <AlertsCard slug={slug} purpose={tVol("alerts")} />
        </AccessPanel>
      )}
    </div>
  );
}
