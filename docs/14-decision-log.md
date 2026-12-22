# Decision log

Every design and architecture decision, newest first, in one or two lines. It is written on the day the decision is made.
A decision that changes several features or is hard to undo also gets a [decision record](adr/README.md). Decisions before
23 December 2026 are in those records and in the specs.

States: **Decided** by the owner, **Our choice** (made while building, the owner can change it), **Open** (waits for the owner),
**Replaced** (with a link to the newer one).

## 2026-12-23

| No. | Decision | Why | State | Where |
|---|---|---|---|---|
| 1 | Volunteer tasks are only work on this website: score matches, photos and news, keep matches up to date, keep the stage list up to date, help people with the website. No chairs, water or guests | We run the digital side. Everything else belongs to the event organizer ([0006](adr/0006-we-manage-the-event.md)) | Decided | [051](../specs/051-volunteers-and-duty/spec.md) FR-003 |
| 2 | "Call players" is no task. The site calls players with alerts, and "keep matches up to date" sets them off | It was work at the court, not on the site | Our choice | 051, [048](../specs/048-alerts/spec.md) |
| 3 | News is written from ready templates: choose a punch line, add an own heading and description if wanted, take or add the photo in the same place | People who are not writers can send good news in under a minute | Decided | [013](../specs/013-news-feed-and-sharing/spec.md) story 7 |
| 4 | Templates and punch lines are data in both languages, changed on the site | No fixed names or texts in code | Our choice | 013 FR-013 |
| 5 | Quick control for the organizer (046) and the new Workspace layout (039) wait. First comes the structure of the public site | New ideas will come up while the site takes shape | Decided | [Roadmap](12-roadmap-from-december-2026.md) |
| 6 | We remind the owner of quick control on 26 December at the latest | Helpers use the same start and finish buttons, and the site freezes on 30 December | Our choice | Roadmap |
| 7 | A link on the site into a WhatsApp group, a WhatsApp channel, or a chat with one number | One number is possible today in the site settings. A group shows every member's phone number to the others, so a channel is safer for everyone | Replaced by 9 and 10 | |
| 8 | This log is kept with every piece of work | These decisions are the core of the project | Decided | `AGENTS.md` |
| 9 | WhatsApp: a channel for everyone, a group only for approved volunteers | A channel hides the followers' numbers from each other. A group shows them | Decided | [0015](adr/0015-whatsapp-channel-and-group.md), [053](../specs/053-whatsapp/spec.md) |
| 10 | The channel is on the front page and in other places. The way into the group on the front page is the Volunteer button, not the link itself | Anyone could copy a public group link and see the volunteers' numbers | Our choice | 053 |
| 11 | People under 18 do not get the group link by themselves | Strangers would see a child's number | Our choice | 053 FR-003 |
| 12 | In the first block "Follow channel" replaces the button "WhatsApp" that shared the page. Words: follow the channel, join the group, send to friends | Two WhatsApp signs with different jobs confuse | Our choice | 053 FR-008 |
| 13 | A large WhatsApp box at most once on a page, and only a line after it was used | It must help, not disturb | Our choice | 053 FR-005 |
| 14 | The site writes the channel's posts and a person pastes them | No known way to post by itself | Our choice | 053 story 4 |
| 15 | No contact number for questions is planned. The field in the site settings stays | The owner chose channel and group | Decided | 053 FR-010 |
| 16 | The pictures of spec 053 are right, and stories 1 to 3 are built | The owner said yes on 2026-12-23 | Decided | Design canvas |
| 17 | The channel link is in the site settings, the group link on the Volunteers page of the event | The channel belongs to the community, the group to one event and its organizers | Our choice | [053 plan](../specs/053-whatsapp/plan.md) |
| 18 | The group link is sent in two private answers only, never with the event itself | What is not in the event's data cannot slip into lists, offline copies or history | Our choice | 053 plan |
| 19 | During the event the front page has one line about the channel instead of the large box | People look for their match then | Our choice | 053 FR-005 |
| 20 | The phone notes only that a link was opened. We never say that somebody follows or joined | The site cannot know it | Our choice | 053 FR-006 |
| 21 | Both links from WhatsApp | The owner creates the channel and the group | Open | 053 T009 |

## 2026-12-22, made while building volunteers

| No. | Decision | Why | State | Where |
|---|---|---|---|---|
| 1 | Approving a volunteer gives no rights | Rights need a place, a time and an end | Decided | [0014](adr/0014-helpers-are-roles-with-a-place-and-an-end.md) |
| 2 | The organizer sees "Under 18", never the age. "Approve all" leaves these people out | Privacy, and care for children | Our choice | 051 FR-006 |
| 3 | New requests come as one alert, at most every 15 minutes. "Approved" waits 10 seconds, so that Undo can stop it | A phone that rings all day is switched off | Our choice | [051 plan](../specs/051-volunteers-and-duty/plan.md) |
| 4 | What a visitor tapped before signing in is kept in the tab for an hour, never in the address | A link that is passed on must not send a request for somebody else | Our choice | 051 plan |
| 5 | Black buttons are for staff only. Public pages use orange and outlined buttons | Everyone sees at once which side of the site they are on | Our choice | Design canvas |
