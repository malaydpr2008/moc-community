# 064: Photos of participants

**Status**: Built 2026-12-24. Not tried on real phones yet.
**Decisions**: [ADR 0026](../../docs/adr/0026-photos-of-participants-are-public.md), [decision log](../../docs/14-decision-log.md) of 2026-12-24, 83 to 93.
Builds on [013](../013-news-feed-and-sharing/spec.md) (news with a photo) and [062](../062-scorers-do-the-work/spec.md) (stage programmes).

**Input**: owner, 2026-12-24, in this order:

- "we can add photography coverage for each candidate in drawing , rangoli , mehandi , sinsing , dance and poetry [...] people can open the
  participant and watch their work. we can use them as news feeds too."
- "main task is to redirect people to event which can be done by qr codes for candidates. overall news coverage will be done by assigned
  jaurnalists [...] people can open and watch publically without login anytime. [...] let them click photos freely and let it add to candidates
  inventory."
- "i think we should provide event qr code instead of individual and let people scan code to enter event and choose candidate and take pics.
  individual qr will become too messy to manage"

## Stories

1. **One code brings people to the site.** The admin prints one QR code for the event and hangs it up in many places. Whoever scans it sees the
   participants of the stage programmes, without signing in, and finds one by name, number or programme.
2. **Watch.** The page of the participant shows their photos, what they take part in, and the way to the whole event.
3. **Take photos freely.** Somebody signs in once, takes or chooses photos, and they are shown at once. Nobody asks an admin first.
4. **Something is wrong.** Everybody can tap "Report this photo". It is hidden at once, and an admin decides.
5. **News.** Journalists and admins tap "Use in news" on a photo, and it is already chosen in the new news.

## Requirements

- **FR-001** Works for each stage programme (062). No name of a game stands in the code.
- **FR-002** One sheet with the QR code is printed from the site, in English or Hindi. The code is only the address of a public page and gives no right.
- **FR-003** The list of participants, their pages and photos can be opened by everyone, also without signing in.
- **FR-004** Only somebody who is signed in can add photos. Admins see who added one; visitors do not.
- **FR-005** Photos can be added from the first day of the event until the event is finished for good.
- **FR-006** Up to 30 photos for each entry, 10 from one person. The page says "saved" only when the server has the photo. One that failed can be
  sent again, and is never there twice.
- **FR-007** The server draws each photo anew, removes the place where it was taken, and gives it a name that says nothing about the person.
- **FR-008** A reported photo is hidden at once. If an admin shows it again, a new report asks the admin but does not hide it.
- **FR-009** The participant, a linked parent, whoever added the photo, and admins can delete it, with its files. No browser shows its own copy for longer
  than a minute.
- **FR-010** An admin can switch off adding for the event or a programme. They can stop one participant or one person who adds photos: then their
  photos are hidden too, and come back when it is allowed again.
- **FR-011** Lists load small copies. The large one loads when it is opened.
- **FR-012** The camera app of the phone takes one photo at a time, and the button then says "Take another". The gallery gives several at once. The
  page asks for JPEG, so that an iPhone turns its own format into it; a file the site cannot read is refused with the reason.
- **FR-013** The pages show no private field: no age, parents, phone, address or district. A test proves it.
- **FR-014** Reported photos stand in Control and in the alerts of the event admins.
- **FR-015** A stage programme that is added to an event starts with one common list, "Open to all". Choosing age groups for it takes the empty list away. (Changed by [066](../066-one-way-to-make-lists/spec.md): an admin makes the list.)

## Edge cases

- Photos went to the wrong person: an admin moves them with "Wrong participant".
- A team dances: one set of photos for the entry, shown with each member. A team without any person on the list cannot be chosen.
- A person takes part in several programmes: each has its own photos. The one chosen in the list comes first.
- A programme has one common list: only its name is shown. The group is named when several groups of it have entries.
- An entry is withdrawn: its photos are hidden, not deleted. An entry is removed for good, or the event is deleted: the files go too.
- Two cards of one person are joined, or two entries become a pair: the photos go along, and the old address of the person still works.
- The phone closes the page while photos are being sent: the browser asks first. Photos that were not saved have to be chosen again.

## Not part of this

Videos, comments, likes, photos of matches, and points for photos.
