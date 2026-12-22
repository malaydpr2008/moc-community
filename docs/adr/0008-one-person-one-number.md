# 0008: One permanent number for each person, and when two cards are one person

**Status**: Accepted 2026-12-22 (owner)

**Extends**: [0005](0005-automatic-approval-needs-phone-and-email.md), points 1 and 4

## Context

The owner wants a unique number for everyone. A date of birth that matches together with the mobile, the email or many
other details should approve by itself. Everything else is for staff.

The staff sheets of 22 December have 333 rows. Only 20 have a date of birth, and 163 have a mobile number. In 12 cases one
mobile number belongs to two or more people of a family. Twins share both the mobile and the date of birth.

## Decision

1. Every person gets a short permanent number. It stays the same in every event and is not reused.
2. When two cards are joined, the old number keeps leading to the person.
3. Two records are **surely the same person** when the date of birth and the name agree, and also one of these: the
   mobile number, the email, or both the father's (or husband's) name and the village. Nothing else may disagree. The
   name may be spelled differently. The site then approves without staff:
   - a public registration or a row of a sheet goes to the person who is already there;
   - "It's me" is approved, but only with the mobile number or the checked email. Father and village are known to every
     neighbor, and this gives access to a card.
4. With the same mobile and date of birth but another first name, staff are asked: they may be twins.
5. Everything else is decided by staff. A percentage alone never joins two cards.
6. A registration without an account never changes the details of the person it goes to, and the sender is not told that
   the person was known.
7. A parent's claim for a child still needs phone and email (0005): the parent's own birth date says nothing about it.

## Consequences

- Dates of birth must be collected better, because today they are missing for almost everyone.
- A person who knows someone's name, mobile and birth date can add an entry for them. Staff see it as automatic and can
  undo it.
- Until then, most repeats can only be found by name, father, village and mobile, so a person has to look at them.
