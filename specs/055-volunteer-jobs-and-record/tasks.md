# Tasks: Volunteer jobs, levels and record

**Plan**: [plan.md](plan.md)

## Before building

- [x] T001 Spec, decision 0019, and the older documents brought in line
- [x] T002 The words "helper" and "news writer" leave the screen (FR-016)
- [ ] T003 The owner says yes to the points and the rights of each level

## Stories 1 and 2: jobs

- [ ] T010 `VolunteerJob`, its migration, and existing tasks turned into jobs
- [ ] T011 Give, move, add one more person, give back; one way for all callers
- [ ] T012 Tests: two admins at once on PostgreSQL, all days against a half day, offline work of the first person
- [ ] T013 Volunteer page: free and taken jobs, reserve, "I cannot do this"
- [ ] T014 List for admins: the best free job filled in, who has a job, reserves, warnings for own matches

## Stories 3 and 4: record and points

- [ ] T020 `VolunteerRecord` and `VolunteerPoint`; they stay after a deletion and "Start fresh"
- [ ] T021 Points from starts, results, live scoring, stage, judging and news; undo takes them back
- [ ] T022 "Thank you" from an admin
- [ ] T023 Record in "Me", and the list for the owner with print and sheet
- [ ] T024 Tests: privacy, counted once, practice gives nothing, joined cards

## Story 5: levels

- [ ] T030 Level "senior" with its rights, suggestion and taking back
- [ ] T031 Level "team leader" (after the event)

## Finish

- [ ] T040 Pictures in both languages at 360 px for the owner
- [ ] T041 Checks on PostgreSQL, `just ci`, then ask before it goes live
