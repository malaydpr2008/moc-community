# 0005: Automatic approval needs both the phone number and the email to match

**Status**: Accepted 2026-12-22 (owner). First used by [spec 034](../../specs/034-invoices-only/spec.md). Extended the same day by
[0008](0008-one-person-one-number.md): a birth date that matches, together with other details, can approve too.

## Context

"It's me" links a person's account to the card that staff, a sheet or a public sign-up made for them. A parent needs the
same for a child. Until now staff approved every request. With invoices only in the profile
([0003](0003-invoices-are-for-members.md)), many people will ask in the same few days, so the site should approve the
clear cases itself.

A wrong approval shows a stranger's entries and private details, and joining a card to an account cannot be undone. What
the site knows about the two facts is not equal:

- The **email** of an account comes from the main site, which has checked it. A person cannot change it here.
- The **phone number** is typed by the person. Nobody has checked it. Many people in the community know it.

## Decision

1. The site approves by itself only when the phone number **and** the email of the signed-in person are both the same as
   on the card. Both must be filled in on both sides. Everything else waits for staff, as before.
2. The email compared is the checked one of the **account**, never the email a person can type into their profile.
3. This holds for "It's me", for a parent claiming a child, and for any automatic approval added later.
4. "It's me" is approved by the site only if the name is alike too. A parent's phone and email are on the cards of all
   their children, and a child's card must never be joined into the parent's.
5. A child's card is **linked** to the parent, not joined. The child stays a separate person, and the link can be removed.
6. An email typed in the public sign-up form is saved only on a card made by that same sign-up. It is never added to a
   card that already existed. Otherwise a stranger could put their own email on someone's card and then claim it.
7. The person is told only "approved" or "waiting for staff", never which part did not match. Tries are limited.
8. Every automatic approval is kept in the history and shown to staff as automatic.

## Alternatives considered

- **Phone number and sign-up number.** Rejected by the owner: both can be known to other people.
- **Email alone.** Safe, but a family often shares one email. The owner wants both.
- **A code by SMS.** Would prove the phone number, but costs money and needs another service.

## Consequences

- Good: clear cases take seconds and need no staff.
- Cards without an email always wait for staff. The public form did not ask for one before, so this includes most people
  who are already in the event, unless the email is added from the sheet or by staff.
- The public form now asks for an email. It stays optional, because many people have none.
