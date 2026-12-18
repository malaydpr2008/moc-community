# Requirements checklist · 007

- [X] Every FR has a task (FR-001 T003–T006; FR-002 T002, T007; FR-003 T005, T009; FR-004 T006, T010; FR-005 T006,
      T010; FR-006 T012; FR-007 T013, T016; FR-008 T014, T015; FR-009 T015; FR-010 T019, T021; FR-011 T008)
- [X] Every SC has a check (SC-001 T024 owner's phone; SC-002 T023; SC-003 T012; SC-004 T015; SC-005 T007, T018)
- [X] The edge cases have tests: provider unreachable (T009), email changed (T010), edited fields kept (T010),
      dev and tests without the main site (T008)
- [X] The constitution change is planned and justified (T001, research R9)
- [X] Secrets: the client secret only in the server's secret files (T019, T021); none in git or logs
- [X] Privacy: a profile made through the main site keeps every slice 01 default (T010, T012)
- [X] Offline: no session ends because the main site can't be reached (T015)
- [X] The main site's change (refresh grant) and the server's registration are tasks here (T020, T021)
