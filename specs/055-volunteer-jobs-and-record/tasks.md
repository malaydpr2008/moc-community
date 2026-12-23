# Tasks: Volunteer controls, scoring jobs and the owner's record

**Plan**: [plan.md](plan.md)

## Before building

- [x] T001 Spec, decision 0019, and the older documents brought in line
- [x] T002 The words "helper" and "news writer" leave the screen (FR-016)
- [x] T003 Spec refined after the owner's second message
- [ ] T004 The owner answers the open points

## Stories 1, 2 and 5: scoring jobs

- [ ] T010 Role `MATCH_SCORER` for one match or group, with the unique constraints; old half-day tasks end
- [ ] T011 Give, move, give back, finish, undo; "the next matches here too"
- [ ] T012 Test on PostgreSQL with two connections: 50 clashes, one scorer, one alert
- [ ] T013 Rights for this match only, also through the offline queue; two different results go to the admins
- [ ] T014 Clash page for the second admin with its three ways on
- [ ] T015 Page of the volunteer: my match, "Confirm result", "I can score this", "I cannot do this"
- [ ] T017 Several requests for one match: one card, one alert, reserve (story 5)
- [ ] T016 "Needs you" when no scorer has started 10 minutes after the planned time

## Story 4: record

- [ ] T020 `VolunteerWork`, counted in the services, undone work taken out
- [ ] T021 Test: every way of deleting on the site leaves the lines
- [ ] T022 Test: nobody but a site admin sees it, in any reply
- [ ] T023 Page and sheet for the owner

## Story 3: controls

- [ ] T030 Journalist, match starter, stage list and website help as switches
- [ ] T031 Trusted journalist and trusted scorer, only from the owner
- [ ] T032 Team leader (after the event)

## Finish

- [ ] T040 Pictures in both languages at 360 px for the owner
- [ ] T041 Checks on PostgreSQL, `just ci`, then ask before it goes live
