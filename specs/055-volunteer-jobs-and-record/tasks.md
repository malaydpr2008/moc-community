# Tasks: Volunteer controls, scoring jobs and the owner's record

**Plan**: [plan.md](plan.md)

## Before building

- [x] T001 Spec, decision 0019, and the older documents brought in line
- [x] T002 The words "helper" and "news writer" leave the screen (FR-016)
- [x] T003 Spec refined after the owner's second message
- [ ] T004 The owner answers the open points

## Stories 1, 2, 5 and 6: scoring jobs

- [x] T010 Role `MATCH_SCORER` for one match or group, with the unique constraints; old half-day tasks end
- [x] T011 Give, move, give back, finish, undo; "the next matches here too"
- [x] T012 Test on PostgreSQL with two connections: 50 clashes, one scorer, one alert
- [x] T013 Rights for this match only, also through the offline queue; two different results go to the admins, side by side
- [x] T014 Clash page for the second admin with its three ways on
- [x] T015 Page of the volunteer: my match, "Confirm result", "I can score this", "I cannot do this"
- [x] T017 Several requests for one match: one entry, reserve (story 5)
- [x] T016 "Needs you" for a silent match, and "I score it myself" (story 6)

## Story 4: record

- [x] T020 `VolunteerWork`, counted in the services, undone work taken out
- [x] T021 Test: every way of deleting on the site leaves the lines
- [x] T022 Test: nobody but a site admin sees it, in any reply
- [x] T023 Page and sheet for the owner

## Story 3: controls

  Today a journalist, a judge and a match starter are given as before, on the Volunteers page, until the event ends.

- [x] T030 Journalist, match starter, stage list and website help as switches
- [x] T031 Trusted journalist, only from the owner. The trusted scorer was built and removed again (decision 154)
- [x] T033 One approval together with the match, and everything about scorers on its own page (decisions 155 to 159)
- [ ] T032 Team leader (after the event)

## Finish

- [x] T040 Pictures in both languages at 360 px for the owner
- [X] T041 Checks on PostgreSQL, `just ci`, then ask before it goes live
