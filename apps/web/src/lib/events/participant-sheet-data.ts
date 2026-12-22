/** The participant list as this device keeps it: only what everybody may see. */
import type {
  ParticipantSheetFilters,
  ParticipantSheetResponse,
  ParticipantSheetRow,
} from "@/lib/events/sheet-api";
import { localDb } from "@/lib/offline/db";
import { getMeta } from "@/lib/offline/sync-client";

export function sheetCacheKey(
  festivalSlug: string,
  moduleSlug?: string,
  categoryId?: string,
): string {
  return `participant_sheet_public:${festivalSlug}:${moduleSlug || "*"}:${categoryId || "*"}`;
}

export function toPublicOfflineSnapshot(
  response: ParticipantSheetResponse,
): ParticipantSheetResponse {
  // Strictly strip all staff-only / private / per-user fields
  // before persisting in IndexedDB (only public activity fee rules are kept).
  return {
    festival: {
      id: response.festival.id,
      slug: response.festival.slug,
      title: response.festival.title,
      title_hi: response.festival.title_hi,
      status: response.festival.status,
      start_date: response.festival.start_date ?? null,
      end_date: response.festival.end_date ?? null,
      venue: response.festival.venue ?? "",
      venue_hi: response.festival.venue_hi ?? "",
      entries_close_at: response.festival.entries_close_at ?? null,
      public_intake_open: response.festival.public_intake_open,
      fee_billing_basis: response.festival.fee_billing_basis,
      fee_instructions: response.festival.fee_instructions,
      fee_instructions_hi: response.festival.fee_instructions_hi,
      nominations_open: Boolean(response.festival.nominations_open),
      nominations_close_at: response.festival.nominations_close_at ?? null,
    },
    is_staff_view: false,
    can_direct_edit: false,
    counts: response.counts,
    filters: {
      activities: response.filters.activities,
      categories: response.filters.categories,
      villages: response.filters.villages,
      village_options: response.filters.village_options ?? [],
    },
    rows: response.rows.map((row) => ({
      registration_id: row.registration_id,
      module_id: row.module_id,
      module_slug: row.module_slug,
      activity_name: row.activity_name,
      activity_name_hi: row.activity_name_hi,
      play_format: row.play_format,
      group_label: row.group_label,
      age_tier: row.age_tier,
      category_id: row.category_id,
      category_name: row.category_name,
      category_name_hi: row.category_name_hi,
      entry_type: row.entry_type,
      player_name: row.player_name,
      player_name_hi: row.player_name_hi ?? "",
      partner_team: row.needs_partner ? "" : row.partner_team,
      partner_team_hi: row.needs_partner ? "" : (row.partner_team_hi ?? ""),
      village_unit: row.village_unit,
      village_unit_hi: row.village_unit_hi ?? "",
      status: row.status,
      status_label: row.status_label,
      seed_number: row.seed_number,
      entry_fee_amount: row.entry_fee_amount ?? 0,
      effective_fee_billing_basis:
        row.effective_fee_billing_basis ??
        response.festival.fee_billing_basis ??
        "PER_ACTIVITY",
      needs_partner: row.needs_partner,
      is_locked_for_draw: row.is_locked_for_draw,
      pending_edits_count: row.pending_edits_count,
      public_intake_responses: Array.isArray(row.public_intake_responses)
        ? row.public_intake_responses.map((item) => ({
            key: item.key,
            label: item.label,
            label_hi: item.label_hi,
            value: item.value,
            value_label: item.value_label ?? "",
            value_label_hi: item.value_label_hi ?? "",
          }))
        : [],
      members: row.members.map((m) => ({
        member_id: m.member_id,
        team_member_id: m.team_member_id ?? null,
        display_name: m.display_name,
        display_name_hi: m.display_name_hi ?? "",
        person_number: m.person_number ?? "",
        village_unit: m.village_unit ?? "",
        village_unit_hi: m.village_unit_hi ?? "",
        is_unclaimed_guest: Boolean(m.is_unclaimed_guest),
        is_current_user: false,
        has_my_pending_claim: false,
      })),
    })),
  };
}

export async function loadPublicOfflineSheet(
  festivalSlug: string,
  moduleSlug?: string,
  categoryId?: string,
): Promise<ParticipantSheetResponse | null> {
  const cached = await getMeta<ParticipantSheetResponse | null>(
    sheetCacheKey(festivalSlug, moduleSlug, categoryId),
    null,
  );
  if (cached && Array.isArray(cached.rows)) {
    return toPublicOfflineSnapshot({
      ...cached,
      is_staff_view: false,
      can_direct_edit: false,
    });
  }

  const festival = await localDb.festivals.where("slug").equals(festivalSlug).first();
  if (!festival) return null;

  const allModules = await localDb.modules.where("festival_id").equals(festival.id).toArray();
  const scopedModules = moduleSlug
    ? allModules.filter((m) => m.slug === moduleSlug || m.id === moduleSlug)
    : allModules;
  const moduleMap = new Map(scopedModules.map((m) => [m.id, m]));
  const moduleIds = scopedModules.map((m) => m.id);
  if (moduleIds.length === 0) return null;

  const allCategories = await localDb.categories.where("module_id").anyOf(moduleIds).toArray();
  const scopedCategories = categoryId
    ? allCategories.filter((c) => c.id === categoryId)
    : allCategories;
  const categoryIds = scopedCategories.map((c) => c.id);
  if (categoryIds.length === 0) return null;
  const categoryMap = new Map(scopedCategories.map((c) => [c.id, c]));

  const regs = await localDb.registrations.where("category_id").anyOf(categoryIds).toArray();
  const activeRegs = regs.filter(
    (r) => r.status === "REGISTERED" || r.status === "CHECKED_IN",
  );

  // Strictly public-safe offline fallback: NEVER attach staff_fields, notes, or private data.
  const rows: ParticipantSheetRow[] = activeRegs.map((reg) => {
    const cat = categoryMap.get(reg.category_id);
    const mod = cat ? moduleMap.get(cat.module_id) : undefined;
    const locked = mod?.live_status === "LIVE" || mod?.live_status === "COMPLETED";
    const teamMembers = Array.isArray(reg.team_members) ? reg.team_members : [];
    const sep = cat?.entry_type === "DOUBLES" ? " & " : ", ";
    const joinedMembers = teamMembers
      .map((tm) => tm.display_name)
      .filter(Boolean)
      .join(sep);
    const partnerTeam = teamMembers.length > 0 ? joinedMembers : "";

    return {
      registration_id: reg.id,
      module_id: mod?.id ?? "",
      module_slug: mod?.slug ?? "",
      activity_name: mod?.name ?? "",
      activity_name_hi: mod?.name_hi ?? "",
      play_format:
        cat?.entry_type === "DOUBLES"
          ? "Doubles"
          : cat?.entry_type === "TEAM"
            ? "Team"
            : "Singles",
      group_label: cat?.division?.name ?? cat?.gender_filter ?? "",
      age_tier: cat?.age_group_filter ?? "",
      category_id: cat?.id ?? reg.category_id,
      category_name: cat?.name ?? "",
      category_name_hi: cat?.name_hi ?? "",
      entry_type: (cat?.entry_type ?? "SOLO") as ParticipantSheetRow["entry_type"],
      player_name: reg.display_name,
      player_name_hi: "",
      partner_team: partnerTeam,
      partner_team_hi: "",
      village_unit: reg.village_unit ?? "",
      village_unit_hi: "",
      status: reg.status as ParticipantSheetRow["status"],
      status_label: reg.status,
      seed_number: reg.seed_number ?? null,
      entry_fee_amount: 0,
      effective_fee_billing_basis: "PER_ACTIVITY",
      needs_partner: Boolean(reg.needs_partner),
      is_locked_for_draw: locked,
      pending_edits_count: 0,
      public_intake_responses: [],
      members:
        teamMembers.length > 0
          ? teamMembers.map((tm) => ({
              member_id: tm.member_id ?? null,
              team_member_id: null,
              display_name: tm.display_name,
              display_name_hi: "",
              person_number: "",
              village_unit: tm.village_unit ?? "",
              village_unit_hi: "",
              is_unclaimed_guest: false,
              is_current_user: false,
              has_my_pending_claim: false,
            }))
          : [
              {
                member_id: reg.member_id ?? null,
                team_member_id: null,
                display_name: reg.display_name,
                display_name_hi: "",
                person_number: "",
                village_unit: reg.village_unit ?? "",
                village_unit_hi: "",
                is_unclaimed_guest: false,
                is_current_user: false,
                has_my_pending_claim: false,
              },
            ],
    };
  });

  const villageSet = new Set<string>();
  for (const row of rows) {
    if (row.village_unit.trim()) villageSet.add(row.village_unit.trim());
  }

  const lockedRows = rows.filter((r) => r.is_locked_for_draw).length;
  const filters: ParticipantSheetFilters = {
    activities: scopedModules.map((m) => ({
      id: m.id,
      slug: m.slug,
      name: m.name,
      name_hi: m.name_hi ?? "",
    })),
    categories: scopedCategories.map((c) => {
      const mod = moduleMap.get(c.module_id);
      return {
        id: c.id,
        module_id: c.module_id,
        name: c.name,
        name_hi: c.name_hi ?? "",
        entry_type: c.entry_type as ParticipantSheetRow["entry_type"],
        is_locked_for_draw:
          mod?.live_status === "LIVE" || mod?.live_status === "COMPLETED",
      };
    }),
    villages: [...villageSet].sort((a, b) => a.localeCompare(b)),
    village_options: [...villageSet]
      .sort((a, b) => a.localeCompare(b))
      .map((village) => ({
        value: village,
        name: village,
        name_hi: "",
      })),
  };

  return {
    festival: {
      id: festival.id,
      slug: festival.slug,
      title: festival.title,
      title_hi: festival.title_hi ?? "",
      status: festival.status as ParticipantSheetResponse["festival"]["status"],
      start_date: festival.start_date ?? null,
      end_date: festival.end_date ?? null,
      venue: festival.venue ?? "",
      venue_hi: festival.venue_hi ?? "",
      entries_close_at: festival.entries_close_at ?? null,
      public_intake_open: Boolean(festival.public_intake_open),
      fee_billing_basis: "PER_ACTIVITY",
      fee_instructions: "",
      fee_instructions_hi: "",
      nominations_open: false,
      nominations_close_at: null,
    },
    is_staff_view: false,
    can_direct_edit: false,
    counts: {
      total_rows: rows.length,
      unlocked_rows: rows.length - lockedRows,
      locked_rows: lockedRows,
      looking_for_partner: rows.filter((r) => r.needs_partner).length,
    },
    filters,
    rows,
  };
}
