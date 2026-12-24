# Decision log

Every design and architecture decision, newest first, in one or two lines. It is written on the day the decision is made.
A decision that changes several features or is hard to undo also gets a [decision record](adr/README.md). Decisions before
23 December 2026 are in those records and in the specs.

States: **Decided** by the owner, **Our choice** (made while building, the owner can change it), **Open** (waits for the owner),
**Replaced** (with a link to the newer one).

## 2026-12-24

| No. | Decision | Why | State | Where |
|---|---|---|---|---|
| 1 | Volunteers mostly come to scoring by the QR code of a match, or by finding a match and asking for it | Fastest at the court | Decided | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 2 | Control still sends a phone the next 12 matches of each place, and also every match that has a scorer or that somebody asked for | A request for a later match was seen by nobody | Our choice | This log |
| 3 | A volunteer sees every match without a scorer and can search by name, game or place. The limit of three requests stays | Only 20 were shown, so a match could not be found | Our choice | This log |
| 4 | "The next matches here too" leaves out matches the person plays in or cannot come to | Nobody was warned about them | Our choice | This log |
| 5 | Undoing a result gives the match back to its scorer only if they still score in this event | Somebody who was told no got the right again | Our choice | This log |
| 6 | A name that a person wrote is accepted, also if it equals their email address | The page asked for it again and again | Our choice | This log |
| 7 | The scorer of one match does not see "Starts soon" | The server refuses it; admins announce matches | Our choice | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 8 | Scoring is a right for one match only, and it ends when that match is finished. The wide role Scorer (a whole event or the whole site) goes away | Nobody may score at will without the approval of an event admin | Decided, not built yet | Changes [0014](adr/0014-helpers-are-roles-with-a-place-and-an-end.md) |
| 9 | No page "Scorers". Everybody finds matches with the filters of the schedule page: volunteers ask there, and event admins answer there | One place to find a match | Decided, not built yet. Replaces 135, 156 and 157 of 23 December | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 10 | The control "start matches" only starts matches. It no longer enters results | Otherwise its holders still score at will | Decided, not built yet | This log |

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
| 22 | Pictures of the rest of the public site are drawn before any page is built: Home, who we are, members, events, winners, photos, Me, writing news | The owner asked for pictures first | Decided | [Design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8) |
| 23 | The pictures are right. The page for writing news is built first, and does not go on the live site yet | The owner said yes on 2026-12-23 | Decided | 044 FR-007, 013 story 7 |
| 24 | The first page and the bottom bar change by themselves with the date: before and during the event, for 30 days after it, and between two events. Addresses stay the same | Each time people look for something else | Our choice | [044](../specs/044-community-pages/spec.md) |
| 25 | During the event the bottom bar is Event, Schedule, News, People, Me. Winners is reached from the event page, News and the menu, and loses its own place in the bar | At most five places fit, and news brings the winners to people | Our choice | 044 FR-002 |
| 26 | Between events the bar is Home, Events, News, Members, Me | The same five places as in the plan | Our choice | 044 FR-002 |
| 27 | Photo albums are drawn for members only. Everyone sees the cover photo the organizer chose | Children are in many photos | Our choice | 044 FR-006 |
| 28 | May everyone see the one photo in a news post, also when a child is in it? | News is made for sharing, albums are not | Open | 013, 044 FR-006 |
| 29 | A member is in the members' list only after switching it on under "Me". The list shows name, village and games | Nobody should be surprised to find themselves there | Our choice | 044 story 3 |
| 30 | The page for new members says that others never see phone number, birth date or address, and that only the organizers do | "Nobody sees it" would not be true | Our choice | 044 story 3 |
| 31 | "Me" begins with the person's next match, then entries, family and settings | It is the question people open the page with | Our choice | 044 |
| 32 | News is written on one page: what happened, photo, punch line, own words, and below them the news as readers will see it. Send works once there is a photo | Four small steps without changing the page | Our choice | 013 story 7 |
| 33 | Readers see an own heading large, with the punch line small above it. Without an own heading the punch line is the heading | A post looks complete in both cases | Our choice | 013 story 7 |
| 34 | Punch lines are changed on their own staff page. A line can be used only when it is written in both languages | News is read in both languages | Our choice | 013 FR-013 |
| 35 | A volunteer who may send news gets the role Editor for that event. It gives nothing else, and their news waits for an OK | Approval alone gives no rights (ADR 0014) | Our choice | [013 plan](../specs/013-news-feed-and-sharing/plan.md) |
| 36 | Scorers and judges can send news too, and it waits as well | They are at the court when it happens | Our choice | 013 plan |
| 37 | The five kinds of news are fixed. Only the punch lines are data | Each kind has its own rule for what it is about | Our choice | 013 plan |
| 38 | "Champion" is offered only for the final | A win in an early round makes nobody a champion | Our choice | 013 plan |
| 39 | A notice can go without a photo, but needs own words. All other news needs a photo | "The matches are late" has no picture | Our choice | 013 plan |
| 40 | The photo is for members, and a person who decides can open it to everyone, one by one. This holds until question 28 is answered | The careful choice can be opened later; the other way round is too late | Our choice | 013 FR-009 |
| 41 | News photos never lie in the public media folder and are never kept by the browser | A photo that is taken down must be gone | Our choice | 013 plan |
| 42 | News with its photo has its own queue on the phone. Only its writer can send it, and signing out does not delete it | The ordinary queue cannot carry files | Our choice | 013 plan |
| 43 | Words that wait follow a corrected result; posted words stay until a person changes them | Nobody should find that their news says something else | Our choice | 013 plan |
| 44 | Readers do not see who wrote the news. The organizer does | Privacy, also for young volunteers | Our choice | 013 plan |
| 45 | With news in the bar, Results moves to the ☰ menu. The place "Participants" keeps its name | At most five places fit; changes row 25 in one word | Our choice | 044 FR-002 |
| 46 | Everyone can still reach a page of news that was taken down. It says so and offers more news | The link may be in many WhatsApp groups | Our choice | 013 plan |
| 47 | Build the alert for waiting news and the news on the front page now. They go live only when the owner says so | News must not wait unseen during the event | Decided | 013 tasks T020, T022 |
| 48 | An alert comes at once for the first waiting news, then at most every ten minutes for all of it. It shows the ready line | Many helpers send at the same time; the phone should not ring all day | Our choice | 013 plan |
| 49 | Admins, organizers of the event and site-wide Editors get this alert, not the writers | Only those who usually approve need it | Our choice | 013 plan |
| 50 | The front page shows the three newest news. During the event live games come first; after it the newest news is large, above the results | Follows the approved pictures | Our choice | 013 plan |
| 51 | On the front page visitors see news with a members' photo as text only. Without news there is no block | Privacy, and no empty places | Our choice | 013 plan |
| 52 | The alert for waiting news and the news on the front page go live | The owner said yes after the checks | Decided | PR 72 |
| 53 | Three trusted people take over most of the admin's work during the event: volunteers, their tasks, the schedule, starting early. The owner stays the only site admin. They cannot create events or drafts | The owner takes photos at the event | Decided; rights in row 54 | [0016](adr/0016-event-admins.md) |
| 54 | Which rights the three get, from which day, whether they may call players and add late players | Analysis first, then the owner decides | Replaced by rows 55 to 57 | 0016 |
| 55 | Event admins prepare from 28 December. Games and results open for them on the event days | Volunteers must be approved and placed before the event | Decided | [0016](adr/0016-event-admins.md) |
| 56 | Event admins may call a missing player with a button on match day. The site shows no number and no list, but the phone shows the number while calling. Each call is in the history | A phone cannot call without showing the number | Decided | 0016 |
| 57 | Event admins may add a late player only while a place is free. A made draw is changed only by the owner | A new draw during play confuses everyone | Decided | 0016 |
| 58 | An alert goes first to the event admin of that area, after 5 minutes to all three, after 10 to the owner | Two chances before the owner is disturbed | Our choice | 0016 |
| 59 | Approving a volunteer and giving the task is one step. Start early asks whether the next ones keep their times or come earlier too. Finals keep their time | Fewer pages on the day | Our choice | 0016 |
| 60 | Build the event admin role and quick control only after the owner's yes to the pictures | Pictures first, as always | Decided | [Canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8), top row |
| 61 | The owner approves the pictures. Event admins and then quick control are built on the PC, not yet on the live site | The three need both before the event | Decided | [054](../specs/054-event-admins/spec.md), [046](../specs/046-quick-control/spec.md) |
| 62 | A role can have a begin, an end and a stop. Every check sees only roles that hold now | Nobody has to remember to take rights away | Our choice | [054 plan](../specs/054-event-admins/plan.md) |
| 63 | Event admins prepare from five days before the event, run it on its days until 4 at night, and correct until 8 in the evening after | Follows the date when the event moves | Our choice | 0016 |
| 64 | At most five event admins | Room for a stand-in | Our choice | 0016 |
| 65 | New task "match starter": starts matches and enters who won, nothing else | A small right for people we do not know well yet | Our choice | 0016 |
| 66 | A task is for one game or the whole event, not for one court. Half days overlap by three hours | Courts change during the day, and nobody should be cut off in a match. Differs from the picture | Our choice | 0016 |
| 67 | Stopping the event admins also stops what their phones still have to send | A stop must be a stop | Our choice | 054 plan |
| 68 | "Mark an entry as not playing" is not built | "Not here" is enough on the day | Our choice | 0016 |
| 69 | A late player can be added only to groups for one person | Pairs and teams need the organizer | Our choice | 0016 |
| 70 | Each tap in Control is one command with the values before it. Undo puts back exactly these | A safe way back is the reason to dare to be fast | Our choice | [046 plan](../specs/046-quick-control/plan.md) |
| 71 | Undo is refused when somebody changed the match since, when points were scored, or when the next match has begun | An old tap must not destroy newer work | Our choice | 046 plan |
| 72 | Alerts about a start or a result wait 10 seconds | Undo can still stop them | Our choice | 046 plan |
| 73 | "Late" is 5 minutes, "too long" is one third more than usual, both fixed for now | Enough for this event | Our choice; can change | 046 task T011 |
| 74 | With a tie or missing marks Control does not offer winners. The score may be written in words with the winner | The site never invents an order | Our choice | 046 plan |
| 75 | People with a task for one game cannot bring other matches forward. Only the organizer moves finals | Many people come for the finals | Our choice | 046 plan |
| 76 | "Still going on" hides a card for 15 minutes on this phone only | Others may know more | Our choice | 046 plan |
| 77 | The last state of Control and its page are kept on the phone, and the state is removed at sign-out | Control must open on a ground without internet | Our choice | 046 plan |
| 78 | During a break nothing counts as late | No alerts about what everybody knows | Our choice | 054 plan |
| 79 | The owner's page says "All fine" while the event admins still have time to answer, and says how many things they have | The owner should be disturbed last, but not be misled | Our choice | 054 |
| 80 | One change that makes the server fail no longer holds up the others. It stays on the phone and is tried again | A single fault must not stop a phone on match day | Our choice | 046 plan |
| 81 | When something locks rows in the database, it is also tried on PostgreSQL | Our tests use SQLite, which hid a fault in calling the next performer | Our choice | 046 plan |
| 82 | Event admins and quick control go live | The owner said yes after the checks | Decided | PR 73 |
| 83 | A hidden practice event is prepared on this PC first and shown to the owner before it goes live | The owner said yes to it | Decided | 054 story 5 |
| 84 | Practice uses the same pages and rules as the real event; only its people and matches are made up | Every upgrade is there by itself, and people learn the real buttons | Our choice | [054 plan](../specs/054-event-admins/plan.md) |
| 85 | It is a button for site admins in the Workspace, not a command on the server | The owner makes it, starts over and removes it alone, from a phone | Our choice | [054 plan](../specs/054-event-admins/plan.md) |
| 86 | There is one practice event at most, and the database refuses to make it public | A mistake must not show made-up matches to visitors | Our choice | 054 FR-008 |
| 87 | Made-up people have no phone number and the village "Practice" | A call must not reach a stranger, and staff see who is made up | Our choice | 054 FR-009 |
| 88 | "Start over" keeps the event admins and their alerts | Nobody has to be named or turn alerts on again | Our choice | [054 plan](../specs/054-event-admins/plan.md) |
| 89 | Practice matches stay out of the lists of site admins; Control has a "Practice" mark | Nobody mixes them up with the real event | Our choice | [054 plan](../specs/054-event-admins/plan.md) |
| 90 | The practice event goes live | The owner said yes after the pictures | Decided | PR 74 |
| 91 | Quick control is finished before helpers and the plan of both days | Three people practise with it this week | Our choice after "do what is recommended" | 046 tasks |
| 92 | Control is a round black button on every page, with the number of the first tab. Not on scoring pages | One tap from everywhere, but it must not cover the buttons of a scorer | Our choice | [046 plan](../specs/046-quick-control/plan.md) |
| 93 | A player who is live at two places gives a warning before Start, never a refusal | The person at the court knows better than the site | Our choice | 046 edge cases |
| 94 | Only the organizer sets when something is late or too long, for the whole event | Event admins would get different alerts otherwise | Our choice | 046 FR-008 |
| 95 | The owner can call an event admin who did not answer. The number shows only for the call, and the call is kept | The same rule as for players | Our choice | 054 T011 |
| 96 | Quick control for all pages goes live | The owner said yes | Decided | PR 75 |
| 97 | The final lists come around 26 and 27 December and are imported. Until then the site holds only test data | The lists of the organizer decide, so entries by people themselves matter less for this event | Decided | [0017](adr/0017-final-lists-locked.md) |
| 98 | After the import the lists are locked: only a site admin changes entries, and nobody withdraws. People can still send requests | The names are in the printed lists already | Decided | 0017 |
| 99 | The lock also holds for organizers and event admins, and for late players on the match day | The owner said "except I can modify". One tap unlocks the lists if it takes too long | Our choice | 0017 |
| 100 | Check-in, draws, results and "This is me" work while the lists are locked | They do not change who plays | Our choice | 0017 |
| 101 | Before the import the owner empties the site with "Start fresh". We delete nothing on the live site ourselves | Old test data and old answers go in one step | Decided | [0011](adr/0011-deleting-for-good.md) |
| 102 | Organizers and site admins can delete a team that is in no event. The cards of the players and old results stay | A team made by mistake could not be removed | Decided | [017](../specs/017-teams-and-team-managers/spec.md) |
| 103 | Answers to requests leave the status box after three days, and the words are "Not confirmed" and "Not changed" instead of "Rejected" | People should not be warned all the time | Our choice after the owner's wish | 0017 |
| 104 | The link of the WhatsApp group is pasted by the owner on the live site only, never in code or documents | The group is only for approved volunteers | Decided | [0015](adr/0015-whatsapp-channel-and-group.md) |
| 105 | Locking the lists, deleting a team and fewer warnings go live | The owner said yes after the pictures | Decided | PR 76 |
| 106 | Accounts and data of people who signed up are never deleted. "Start fresh" loses its choice for accounts | The owner's rule | Decided | [0018](adr/0018-signed-up-members-are-never-deleted.md) |
| 107 | The card of a child whose parent signed up counts as data of that parent and stays too | "Start fresh" would have deleted it, because it has no account of its own | Our choice | 0018 |
| 108 | The rule "never delete who signed up" goes live | The owner said yes | Decided | PR 77 |
| 109 | Everybody who helps is a "volunteer". "Helper" leaves the screen, and who writes news is a "journalist" | Two words for the same people confuse | Decided | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 110 | A job given to one person is not given to another | Two people with one job enter different results | Decided | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 111 | More people for the same work are numbered places, added on purpose. A taken job can be moved in one step; others who asked stay in reserve | Judges and photographers are often several, and people drop out | Replaced by 120 to 123 | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 112 | Volunteers get levels: volunteer, senior volunteer, team leader. More trust gives more control | The owner wants to give more to people who do well | Replaced by 124 | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 113 | The site only suggests a level. Event admins may make somebody senior; only the owner makes team leaders | Many small results do not show that somebody can lead | Replaced by 124 | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 114 | Volunteers get activity points and a short record of their jobs. This replaces "volunteers are not rated" | To reward them later | Decided, details in 125 | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 115 | Points come only from recorded work and an admin's "Thank you". No minus points, and undone work does not count | Fair, and nobody can type a number | Our choice, without "Thank you" (126) | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 116 | The record stays when an event is deleted and with "Start fresh" | It is data of a member (0018), and rewards come after the event | Our choice | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 117 | Points and records are seen by the person and the admins only | Some volunteers are children | Replaced by 125 | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 118 | How many points for what, and which rights at each level | The tables in the spec are a proposal | Replaced by 127 | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 119 | Jobs and record are built first, then points. Team leader comes after the event | Work on 2 and 3 January that is not kept cannot be rewarded | Replaced by 128 | 055 plan |
| 120 | Scoring is the only temporary job. It is for one match and ends when the result is confirmed | A clear end, and a clear thing it belongs to | Decided; "one match" is how we read "a particular game" | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 121 | When two admins give one match at the same time, the first at the server counts. The second sees who has it and can keep, move, or give another match | Two people had the same job, and nobody could go on | Our choice | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 122 | A volunteer gets the alert only after the job is saved | Nobody has to be sent away again | Our choice | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 123 | An admin can always enter the result or move the match, also when a volunteer has it. Two different results are shown side by side | A phone that is off must not stop a match | Our choice | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 124 | Journalist, match starter, stage list and website help are permanent controls. Who does well gets more controls; there are no levels | Owner: permanent and temporary controls. A control says exactly what a person may do | Decided, without levels is our choice | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 125 | Points and the record are seen by the owner only, not by the volunteer or an event admin. No rewards | The owner's wish | Decided | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 126 | No "Thank you" points from admins | They would show admins that points exist | Our choice | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 127 | Should the volunteer page say that a short record is kept? The points stay hidden either way | It is honest, and people may ask. Recommended | Answered by 140 | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 128 | Scoring jobs first, then the record, then controls. Team leader after the event | Work on 2 and 3 January must be kept from the first match | Our choice | 055 plan |
| 129 | The record has no link to anything that can be deleted, and the database refuses to delete a person who has one | It must survive deletions | Decided | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 130 | When several volunteers ask for one match, the admins get one card and one alert with all names, not one for each person | Two alerts for one match lead two admins to two different answers | Changed by 156 and 158 | [055](../specs/055-volunteer-jobs-and-record/spec.md) story 5 |
| 131 | Whoever did not get the match stays in reserve and is offered free matches. A volunteer sees beforehand that somebody already asked | Nobody waits for nothing | Our choice | [055](../specs/055-volunteer-jobs-and-record/spec.md) story 5 |
| 132 | The repository becomes private, but not before the home server can read a private one | The owner wants it. Today the server reads the code and the checks without a login, so updates would stop | Replaced by 134 | home-cloud, gate |
| 133 | Admins can take a match from its scorer at any time, and score it themselves. The volunteer is thanked, not warned | Somebody may take a job and not do it | Decided | [055](../specs/055-volunteer-jobs-and-record/spec.md) story 6 |
| 134 | The repository stays public | The owner's answer after hearing that the home server needs it | Decided | |
| 135 | A page "Scorers" in Control lists every match without a scorer, so that matches can be given the evening before | Giving them one by one during the day would be too slow | Our choice | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 136 | What a volunteer tapped before an admin took over still counts. What came after does not, and the volunteer is told | The admin's result must not be overwritten by a phone that was offline | Our choice | [055](../specs/055-volunteer-jobs-and-record/spec.md) story 6 |
| 137 | Only people approved as volunteers get points. Event admins and site admins do not, and the practice event never counts | It is a record of volunteers | Our choice | [055 plan](../specs/055-volunteer-jobs-and-record/plan.md) |
| 138 | The record names game, group, round and court, but no players | It must stay brief and private | Our choice | 055 FR-014 |
| 139 | A member card with a record is never deleted, also not by "Start fresh" | The record must survive every deletion | Decided | [0019](adr/0019-volunteer-jobs-levels-and-record.md) |
| 140 | The volunteer page does not mention the record | The owner's answer: keep the page short and easy | Decided | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 141 | "A particular game" means one match: a scoring job is for one match and ends with its result | The owner's answer | Decided | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 142 | Five switches for volunteers: write news, start matches, stage list; and, only from the site owner, post news at once and take a match | Each opens one thing, and the words say which | Replaced by 154 | [055](../specs/055-volunteer-jobs-and-record/spec.md) story 3 |
| 143 | What the owner switches on stays for later events. What an event admin switches on ends with the event | An event admin has their own power only for the event | Our choice | [055 plan](../specs/055-volunteer-jobs-and-record/plan.md) |
| 144 | An event admin cannot switch off what the owner gave, but can take the person out of the team, and then all switches end | To stop somebody must always be possible at once | Our choice | [055 plan](../specs/055-volunteer-jobs-and-record/plan.md) |
| 145 | In the practice event no switch stays | It is only for trying | Our choice | [055 plan](../specs/055-volunteer-jobs-and-record/plan.md) |
| 146 | "Approve" opens the switches that fit what the person asked for, already on. "Approve all" and "Only approve" switch nothing on | One tap for the usual case, and no rights by accident | Our choice | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 147 | Website help and scoring have no switch. Being approved is enough | Website help changes nothing on the site; a match is given one by one | Our choice | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 148 | Judge stays a task with a game and hours | Marks are only given while the group is on stage | Our choice | [0016](adr/0016-event-admins.md) |
| 149 | A trusted journalist posts only their own news at once. Their photo is for members until an admin opens it to all, and they decide about no other news | Photos of people need a second look | Our choice | [055 plan](../specs/055-volunteer-jobs-and-record/plan.md) |
| 150 | A trusted scorer takes only a free match, three at most, never one that somebody has | Two people must not have one match | Replaced by 154 | [055 plan](../specs/055-volunteer-jobs-and-record/plan.md) |
| 151 | Whoever keeps the stage list, and an event admin, changes the order and who is on stage. Times, the lock, marks and winners stay with the organizer | Only what the stage needs | Our choice | [055 plan](../specs/055-volunteer-jobs-and-record/plan.md) |
| 152 | Two different winners for one match: the first stays on the site, and the admins see both and keep one. The same winner twice is no question | Nothing is replaced silently, and a phone without internet loses nothing | Our choice, asked for by the owner as "side by side" | [055](../specs/055-volunteer-jobs-and-record/spec.md) FR-007 |
| 153 | This also holds between two admins. The phone sends whether the match still looked open; only who saw the first result can put it right | In the test the later admin silently replaced the first | Our choice | [055 plan](../specs/055-volunteer-jobs-and-record/plan.md) |
| 154 | Nobody takes a match alone. The switch "take a match" is gone; four switches stay: write news, start matches, stage list, and post news at once (only from the site owner) | Somebody could take three matches and score none of them | Decided | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 155 | Anyone can volunteer for scoring and choose matches at once. An admin talks to them and gives the match, and that is the approval too. Other tasks of the person keep waiting for their own answer | One answer instead of two | Decided | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 156 | Everything about scorers is on its own page "Scorers" in Control. The main page shows only a small number on that button: no cards, no names | The admins' main page is for urgent things | Decided | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 157 | The page "Scorers" opens with the matches somebody asked for, and comes back after each answer. Who chose no match yet is one line with a link | The next answer is one tap away | Our choice | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 158 | A new volunteer for scoring sets off the usual alert, at most every 15 minutes, and it opens the page "Scorers". Further matches asked for by the same people only raise the number | Quiet phones; the admins speak with the people anyway | Our choice | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 159 | The admin sees "Under 18" beside a name before giving a match | The approval now happens here, so the note must be here too | Our choice | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 160 | Every signed-in member has a bell on every page with what concerns them now. Most people read "nothing for you right now" | Nobody should have to search the website | Decided | [056](../specs/056-bell-and-rights/spec.md) |
| 161 | When an admin starts a match, its scorer sees a black strip on every page and gets an alert on the phone. Both open the points of that match with one tap | The owner's wish: straight from the alert to the scoring | Decided | [056](../specs/056-bell-and-rights/spec.md) |
| 162 | The lines are read from what is true now and are not stored | A stored line can be wrong a minute later, and there is nothing to clean up | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 163 | The bell also shows a player their own match in the last hour before it, and answers to a volunteer for three days | These concern the member too | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 164 | Whoever only scores matches sees no Control button. The bell is their one way in | Simple for volunteers | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 165 | The owner's panel behind the bell has a second part "Roles and rights": who waits, who has rights, search, and one switch for each right. Only site admins see it | The owner gives rights most of the time | Decided | [056](../specs/056-bell-and-rights/spec.md) |
| 166 | Three rights ask once more before they are given: organizer, participant manager, admin. "Organizer" in the panel is for this event only | They open private details or everything | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 167 | Who waits only for scoring is not in "Roles and rights" | That is answered match by match on the page "Scorers" (155, 156) | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 168 | Members can turn on an alert for one match in the schedule and hear when it goes live | Owner's wish. Today only players and teams can be followed | Decided | [056](../specs/056-bell-and-rights/spec.md) |
| 169 | Whoever schedules and starts matches is an event admin. There is no separate role "scheduler", and the limit of five event admins goes | Owner's idea: trusted volunteers become admins. Event admins can already start and score matches without approval | Decided | [0016](adr/0016-event-admins.md) |
| 170 | Under 18 is a note for the admin and never stops anybody from volunteering | Owner's rule. The WhatsApp group link stays hidden from them (row 11 of the WhatsApp table) unless the owner says otherwise | Decided | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 171 | An admin who scores a match themselves holds it, and nobody can ask for it | Owner's rule. Starting a match alone does not make the admin its scorer, because one admin may start matches on several courts | Decided | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 172 | Five to ten minutes before play the admin taps "Get ready", which looks for a scorer. "Live" comes only when play begins | Owner wants time to find a scorer. If the match were live too early, followers would get a false alert | Decided | [055](../specs/055-volunteer-jobs-and-record/spec.md) |
| 173 | The alert for one match tells only that it goes live, not the result | Asked for the start; a second alert nobody asked for makes people switch alerts off | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 174 | The bell stands beside matches that have not begun, for visitors too. A visitor whose phone does not allow alerts is told why and nothing is saved. A member keeps it, and sees the match behind the bell of the site | A visitor has no other place to see it | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 175 | Who follows both a match and its players gets one alert, and it opens the match | One thing, one alert | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 176 | "Get ready" calls the scorer if the match has one. Otherwise it asks approved scorers and people who offered scoring, but not who plays or scores at that time | Only people who can come | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 177 | Whoever tapped "Get ready" gets one alert when somebody can score. The answer is one tap on the page "Scorers" | Minutes count, and the usual alert comes at most every 15 minutes | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 178 | From 15 minutes before play the next match of each court stands under "Starts soon" on the first page of Control, until it is called and has a scorer. "Get ready" works also while another match still runs on that court. A second tap changes nothing, and nobody has to tap it before "Start" | The admin need not look through all places, and the scorer is found before the court is free | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 179 | Whoever may only start matches can call for a scorer but not say who scores | Scorers are given by admins only (154, 155) | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 180 | The right "Start matches" is no longer offered in "Roles and rights". It is shown only to take it from somebody who has it | Whoever starts matches is an event admin (169) | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 181 | Each match has a QR code. Somebody who says yes to scoring scans it, signs in with Google if needed, asks for the match, and an admin allows it. Then the phone goes on to the scoring by itself | People are asked in passing, and most have no account yet | Decided | [056](../specs/056-bell-and-rights/spec.md) |
| 182 | The code gives no right. It is only the address of the match, so it can be printed or sent. An admin still allows each person | A copied or photographed code does no harm | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 183 | The same code serves people with an account; it brings them straight to the page of the match. Who has no account signs in first | The admin need not know who is a member | Decided | [056](../specs/056-bell-and-rights/spec.md) |
| 184 | Whoever taps sign-in on the page of the code has asked: the request goes out by itself after the sign-in. A member who scans taps "I will score this match" once | Fewest taps, and nobody asks by only looking | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 185 | A scanned code counts even if the event looks for no more scorers and the person already asked for three matches. Somebody who was told no still cannot ask | An admin stands beside them | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 186 | Codes need no making: every match has one. They can be printed as cards for all matches in the schedule whose sides are known, and again after each round | Nothing to forget when the schedule changes | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 187 | The code also works in the hidden practice event, where the page names the match to whoever has the code | The team must be able to rehearse it. Practice names are made up | Our choice | [056](../specs/056-bell-and-rights/spec.md) |
| 188 | A full rehearsal with made-up people on 25 December. Until then we finish work that is begun | Faults are found before the real lists come | Decided | [Roadmap](12-roadmap-from-december-2026.md) |
| 189 | The site proposes the schedule before the event: courts, minutes and hours in, both days out, nobody in two places at once. The automatic proposal comes before the event instead of after it | Planning by hand is the hardest part for one person | Our choice | [041 plan](../specs/041-schedule-without-clashes/plan.md) |
| 190 | The plan becomes the schedule only when an organizer accepts it, and only until the first match starts. It replaces the times and places of all matches; other lines made by hand stay | No surprise for people who already know their time | Our choice | [041 plan](../specs/041-schedule-without-clashes/plan.md) |
| 191 | Hours, courts and minutes are kept as soon as the plan is shown, also before the draws exist. Until then the number of matches is an estimate and is marked so | The numbers are known days before the draws | Our choice | [041 plan](../specs/041-schedule-without-clashes/plan.md) |
| 192 | Clashes that only happen if somebody keeps winning are shown apart, closed, and block nothing | There are many of them and most never happen | Our choice | [041 plan](../specs/041-schedule-without-clashes/plan.md) |
| 193 | Usual values at the start: 25 minutes for a match in sets, 30 at a board, 90 for cricket, 5 for a performance, 20 for the rest; 9 am to 6 pm with lunch from 1 to 2 pm | A first plan without typing. The organizer changes them | Open: the owner gives the real numbers by 26 December | [041 plan](../specs/041-schedule-without-clashes/plan.md) |
| 194 | No rigid schedule and no automation by the clock. Event admins and the owner move every match by hand; the plan is an order with "about" times | Matches start early, late or not at all. Only a person there knows | Decided | [0020](adr/0020-people-run-the-schedule.md) |
| 195 | A match goes Upcoming, Live, Scoring, Results, Finished. The filters for everyone are Upcoming, Live and Finished | One clear way for every game | Decided | [0020](adr/0020-people-run-the-schedule.md) |
| 196 | Scoring and Results follow from the points. Finished always needs a tap | Two steps fewer to tap, and nothing ends by itself | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 197 | A missed match can be marked finished directly, also without a score or a winner. The result can be added at any time later | The list must be right even if nobody was there | Decided | [057](../specs/057-schedule-run-by-people/spec.md) |
| 198 | The schedule page finds matches by search and by state, day, game, group and "My matches", also matches without a time | People must find their match quickly | Decided; day, group and "My matches" are our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 199 | Opening a finished match again: same button, a warning, a reason, and then the owner decides | The owner wants to look at each case | Replaced by 209 | [0020](adr/0020-people-run-the-schedule.md) |
| 200 | Whoever finished a match by mistake can undo it alone for 2 minutes | A slip of the finger should not wait for the owner | Replaced by 209 | [0020](adr/0020-people-run-the-schedule.md) |
| 201 | After these 2 minutes, choosing another winner needs the owner too. A corrected score with the same winner does not | Otherwise the rule above could be walked around | Replaced by 209 | [0020](adr/0020-people-run-the-schedule.md) |
| 202 | Who answers such requests when the owner cannot | The owner takes photos at the event | Replaced by 209 | [0020](adr/0020-people-run-the-schedule.md) |
| 203 | Every event admin sees in small letters who started and finished each match, and all its steps. Members and volunteers do not | Names prevent misuse, and the owner can take a person out | Decided; hidden from others is our choice | [0020](adr/0020-people-run-the-schedule.md) |
| 204 | An event admin announces "starts soon" 30 or 15 minutes before. All members see it in the bell | It brings people to the right place through the day | Decided | [057](../specs/057-schedule-run-by-people/spec.md) |
| 205 | The phone itself rings only for players, their followers, people who chose the match and its scorer | With about 100 matches in two days, everyone would turn alerts off | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 206 | Whether "starts soon" of a final may ring on all phones | A final needs its audience | Open: proposed, only for the owner | [057](../specs/057-schedule-run-by-people/spec.md) |
| 207 | Taken out: the alert 10 minutes before the planned time, phone alerts about late and long matches, questions to silent places, the line that calls the next match, the forecast | They act by the clock, against the first line of this block | Decided in principle; the list is our choice | [0020](adr/0020-people-run-the-schedule.md) |
| 208 | "Get ready" and "starts soon" become one button | Two buttons for the same moment confuse | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 209 | Every event admin may finish a match and open it again, without the owner's yes. The same button asks once | With the name on the match nobody can misuse it unseen | Decided | [0020](adr/0020-people-run-the-schedule.md) |
| 210 | One tiny line on the match names the last step: finished by, or opened again by, with the time. A tap shows all steps | The owner wants to know who reopened as well as who finished, without filling the page | Decided; one line for the last step is our choice | [0020](adr/0020-people-run-the-schedule.md) |
| 211 | A match cannot be opened again once the winner's next match has begun. The site names that match | Otherwise two matches contradict each other | Our choice | [0020](adr/0020-people-run-the-schedule.md) |
| 212 | Schedule page: four buttons All, Live, Upcoming, Finished with numbers; below them day, game, group and "My matches"; the list in the same order | Few taps on a small phone, and every filter is visible | Decided: the owner approved the pictures | [057](../specs/057-schedule-run-by-people/spec.md) |
| 213 | An upcoming match has "Starts soon" and "Start" as buttons, and "Already played? Finish it" as a smaller link | The usual way is large, the missed match is still one tap away | Decided: the owner approved the pictures | [057](../specs/057-schedule-run-by-people/spec.md) |
| 214 | The scorer marks the match finished. Nobody has to check it first | Matches should not wait | Decided | [0020](adr/0020-people-run-the-schedule.md) |
| 215 | Finish works only with a final score. The site works it out from the rules of the game, also for typed scores and on the server | A wrong tap must not end a match | Decided | [0020](adr/0020-people-run-the-schedule.md) |
| 216 | The tiny line names who scored and who finished | The owner wants both on record | Decided | [0020](adr/0020-people-run-the-schedule.md) |
| 217 | An untouched match stays "Upcoming", also when its time has passed | One standard word for each state | Decided | [0020](adr/0020-people-run-the-schedule.md) |
| 218 | A match finished without a score says only "Finished" to visitors. "Result will follow" is dropped. Event admins see "No score yet" | The sentence was our own idea and confused | Decided in principle; the words for admins are our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 219 | A match that ends early: the scorer can say that one side stopped or did not come. Any other reason goes to an event admin. "Finish early" in cricket is taken from scorers | The score is not final, so a person with more rights must say why | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 220 | Games that end by time: Finish shows score and winner and asks once | No rule can tell that the time is up | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 221 | An event admin can finish without a score only while no points were counted | Counted points must not be ended half way unseen | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 222 | The card "Score is final" in Control stays, although the scorer usually finishes first | A scorer may leave, forget, or have an empty battery. The match then still ends with one tap | Decided: the owner approved it | [057](../specs/057-schedule-run-by-people/spec.md) |
| 223 | A set to 21 ends at 30 at the latest, so 30–29 is final | Common rule. Otherwise a real score would be refused | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 224 | Public pages no longer say "Delayed" | A match waits for a person, so the clock cannot make it late | Our choice; follows [0020](adr/0020-people-run-the-schedule.md) | [057](../specs/057-schedule-run-by-people/spec.md) |
| 225 | Public answers of the server never say who scored, finished or opened a match | The names are for the event admins and the owner | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 226 | A person can put their own wrong result right for 2 minutes. After that an event admin does it | A slip of the finger needs no admin | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 227 | Counted points without a winner: an event admin can finish, but must write the reason | Everybody can read later why the match ended early | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 228 | "Starts soon" tapped again within 5 minutes counts as the same announcement | Phones must not ring twice for one match | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 229 | Control has a page with all matches. Start, Finish and Open again stand on the card of the match | No second page for one tap | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 230 | Of the settings for match times only the usual length remains | Nothing rings because of the time any more | Our choice; follows [0020](adr/0020-people-run-the-schedule.md) | [057](../specs/057-schedule-run-by-people/spec.md) |
| 231 | The filters of the schedule stand in the address of the page | A link sent on WhatsApp opens the same list, and Back brings it again | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 232 | "Women" in the group filter means all games with a group of this name | People look for their group, not for a record of one game | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 233 | An empty list names the filters that hide matches, with the number behind each | Nobody has to guess which filter to take away | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 234 | The points page loads its own match first and everything else later | A scorer who has just scanned the QR code saw an empty page for several seconds | Our choice | [057](../specs/057-schedule-run-by-people/spec.md) |
| 235 | The new Workspace (039) is drawn and planned now, no longer after the event | The owner calls the page of the event terrible, and three event admins will use it | Decided by the owner; replaces row 5 for 039 | [039](../specs/039-organizer-workspace-redesign/spec.md) |
| 236 | The Workspace has six places: Today, Entries, Games, Schedule, Papers, More | One home for each job, reached with the thumb | Decided: approved by the owner on 23 December | [039](../specs/039-organizer-workspace-redesign/spec.md) |
| 237 | Each game has one page with Entries, Draw, Matches and Winners. The tabs Lists, Draws & Results and Winners of the event page go | People think of a game, not of a kind of list | Decided: approved by the owner on 23 December | [039](../specs/039-organizer-workspace-redesign/spec.md) |
| 238 | Today shows what needs the organizer, as a number, a sentence and one tap. On event days Control stands first | One or two people run the event and need the next step | Decided: approved by the owner on 23 December | [039](../specs/039-organizer-workspace-redesign/spec.md) |
| 239 | All kinds of requests are one list | Four sections inside a section hide work that waits | Decided: approved by the owner on 23 December | [039](../specs/039-organizer-workspace-redesign/spec.md) |
| 240 | The change history gets a page. Notices, information for visitors, awards, big screen, codes for scorers and undoing an import get their own line in the menu | They were built, but could hardly be found | Decided: approved by the owner on 23 December | [039](../specs/039-organizer-workspace-redesign/spec.md) |
| 241 | The Workspace is built place by place. An old page stays until its new one is ready | The event is on 2 January and nothing may break | Our choice; when each part goes live is open | [039](../specs/039-organizer-workspace-redesign/spec.md) |
| 242 | Only bad pages are designed again: the event page with its six tabs, and Print papers. Workspace home, Events, Games and dates, People and limits, People and roles get small repairs. Control, Plan the days, Event admins, Volunteers, News, Awards, Teams, Library and the settings stay | The owner said some pages are already good. Every page was looked at on 23 December at computer size | Decided: approved by the owner on 23 December | [039](../specs/039-organizer-workspace-redesign/spec.md) |
| 243 | A new design is shown beside a photo of the page as it is now, at the size the owner uses | The first drawings were phone pages with other names, and the owner could not tell which pages they meant | Decided | [039](../specs/039-organizer-workspace-redesign/spec.md) |
| 244 | On a computer the site's own bar at the top stays. Inside an event one menu at the left replaces the ten buttons and six tabs | The owner works on a computer and knows that bar | Decided: approved by the owner on 23 December | [039](../specs/039-organizer-workspace-redesign/spec.md) |
| 245 | The new event page stays one address with `?tab=`. The old tabs and links lead to the new places | One stored page opens everything without internet, and nobody loses a bookmark | Our choice | [039 plan](../specs/039-organizer-workspace-redesign/plan.md) |
| 246 | Start, finish and results on the page of a game are the same taps as in Control | They work offline, can be undone, and it is recorded who did it | Our choice | [039 plan](../specs/039-organizer-workspace-redesign/plan.md) |
| 247 | The old schedule editor stays behind one button, "Change courts, breaks and single matches" | Nothing may be lost before the event. The page itself is only for looking | Our choice | [039 plan](../specs/039-organizer-workspace-redesign/plan.md) |
| 248 | "Last changes" on Today is shown to the organizers of the event only | It names who did what | Our choice | [039 plan](../specs/039-organizer-workspace-redesign/plan.md) |
| 249 | Each game has one page and one address, with Entries, Draw, Matches and Winners. Old addresses lead there | Links that people saved or got as an alert must keep working | Our choice | [039 plan](../specs/039-organizer-workspace-redesign/plan.md) |
| 250 | A name somebody looks for is never put in the address of a page | Addresses are kept in the logs of the server | Our choice | [039 plan](../specs/039-organizer-workspace-redesign/plan.md) |
| 251 | Long lists show the first 20 to 30 rows, and the rest with one tap | A phone stays quick with hundreds of entries | Our choice | [039 plan](../specs/039-organizer-workspace-redesign/plan.md) |
| 252 | Winners of a game that is not live: the page asks "Save anyway?", and the history notes it. Before, the server refused and the names were gone | Organizers often write winners after the game is over | Our choice | [039 plan](../specs/039-organizer-workspace-redesign/plan.md) |
| 253 | The menu and the tabs show only what this person may do. Whoever scores single matches sees no Control, no draw and no winners there | A button the server refuses confuses people | Our choice | [039 plan](../specs/039-organizer-workspace-redesign/plan.md) |
| 254 | The first download of a phone asks the database once for each kind of thing, not once for each person. A test guards it | It took 15 to 20 seconds in our test, and every save waited behind it | Our choice | [039 plan](../specs/039-organizer-workspace-redesign/plan.md) |

## 2026-12-24, made while checking the whole site before the event

| No. | Decision | Why | State | Where |
|---|---|---|---|---|
| 255 | The old page for typing places directly is removed. Places are written on the page of the game or in Control; the old address leads to the workspace | Two ways to do one thing, and the old one froze | Owner asked | This log |
| 256 | A phone gets one first download at a time, and scores are sent beside it. The server answers "busy" and the phone tries again by itself | Forty phones starting together could fill the memory of the server | Our choice | This log |
| 257 | The server of the site answers with threads and is not restarted after a number of requests | A restart in the middle of a match looks like a freeze | Our choice | This log |
| 258 | Every request has a time limit. No internet is an ordinary answer, not an error | A page that waits for ever looks frozen | Our choice | This log |
| 259 | A page that loads says so after a moment, and offers to try again after a longer one | Grey boxes that never end tell nobody what to do | Our choice | This log |
| 260 | The first page of the workspace shows only what is used today. Parts nobody opens any more are deleted | Old parts confuse volunteers | Owner asked | [039 tasks](../specs/039-organizer-workspace-redesign/tasks.md) |
| 261 | The stage list fills itself from the entries when somebody who keeps the order opens it. A locked order never changes; the page says how many wait | No page could fill it, so no stage program could run | Our choice | This log |
| 262 | Fun games that come in from a sheet are races: only 1st, 2nd and 3rd place, no draw | They stood in the lists as knockouts nobody wants to draw | Our choice | This log |
| 263 | Winners of a judged program come from the marks: the page shows all marks and fills in the first three once every judge is done. Equal marks share a place, and the organizer decides | The marks were stored, but no page showed them | Our choice | This log |
| 264 | Games with boards have no shorter last board and no lead of two | Those are rules of rally games | Our choice | This log |
| 265 | A finished match is corrected or opened again on purpose, never by saving the score form once more | A second tap could take a result back | Our choice | This log |
| 266 | On public pages "On now" means that a match or a performance is running, not that the game has begun. Lunch leaves the list once something after it has begun | Finished games stood there as "On now" | Our choice | This log |
| 267 | The page for a big screen is new and small: what is on, what comes next, the last results. The full TV stays in spec 042 | The old one called lunch "live" and had its own, wrong rules | Our choice | [042](../specs/042-live-schedule-and-controllers/spec.md) |
| 268 | Nobody scores from the public page of a game any more. Scoring starts in Control, on the page of the match or with its code | Its buttons were shown to volunteers whom the server refuses | Our choice | This log |
| 269 | When every game has begun, the site no longer offers a late entry and says to speak to the organizer | The form could only refuse at its second step | Our choice | This log |

## 2026-12-22, made while building volunteers

| No. | Decision | Why | State | Where |
|---|---|---|---|---|
| 1 | Approving a volunteer gives no rights | Rights need a place, a time and an end | Decided | [0014](adr/0014-helpers-are-roles-with-a-place-and-an-end.md) |
| 2 | The organizer sees "Under 18", never the age. "Approve all" leaves these people out | Privacy, and care for children | Our choice | 051 FR-006 |
| 3 | New requests come as one alert, at most every 15 minutes. "Approved" waits 10 seconds, so that Undo can stop it | A phone that rings all day is switched off | Our choice | [051 plan](../specs/051-volunteers-and-duty/plan.md) |
| 4 | What a visitor tapped before signing in is kept in the tab for an hour, never in the address | A link that is passed on must not send a request for somebody else | Our choice | 051 plan |
| 5 | Black buttons are for staff only. Public pages use orange and outlined buttons | Everyone sees at once which side of the site they are on | Our choice | Design canvas |
