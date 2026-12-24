# 00 — Vision & Scope

> **Changed on 2026-12-24:** the site works online only ([ADR 0022](adr/0022-online-only.md)). Where this page says that something is saved
> on the phone first, works offline or is sent later, that is no longer so.

## Purpose

Communities run regular sports tournaments, casual games, and cultural programs (Carrom, Chess, Badminton, Table Tennis, Cricket, Singing, Poetry, Speech, etc.), yet records usually end up scattered across paper registers, WhatsApp messages, and spreadsheets. Scores get lost, venue internet is unreliable, and members have no single place to see schedules, leaderboards, or past winners.

**Community Hub (`community.malayonlineclasses.in`)** solves this with a single, self-hosted platform that works seamlessly on:
1. **Desktop & Laptop Web Browsers** — for organizers setting up festivals, generating brackets, reviewing sync conflicts, managing members, and for visitors viewing full tournament trees and leaderboards on a large screen.
2. **Mobile Phones (Web + Installable PWA)** — for scorers and judges entering results courtside or backstage (even with zero internet), and for members registering, updating profiles, and checking live results from their phones.

## Core Principles

1. **Zero Extra Domain or Store Cost:** Hosted on the subdomain `community.malayonlineclasses.in` on the existing home server. Distributed as an installable PWA (no Google Play / Apple App Store fees or review bottlenecks).
2. **Offline-First by Design:** At community grounds, halls, or schools, mobile data is often patchy. Every scoring, judging, and walk-in registration action saves locally first and syncs reliably to the server database once connectivity returns.
3. **Extensible Modules, Not Hardcoded One-Offs:** Games, programmes, age and gender groups, event types, bracket shapes and member details are data the Admins manage from the site; the code names none of them (plan [10](10-community-solution-plan.md), specs 011–012). The examples in these docs (Carrom, Chess, Singing, …) are examples, not a fixed list.
4. **Inclusive Participation:** Children, elders, and walk-in guests without smartphones or accounts can still be registered by Organizers as Guest/Offline profiles and later claim their history if they sign up.
5. **Privacy by Default, Public Celebration:** Published schedules, brackets, leaderboards, and winners are publicly viewable and easy to share on WhatsApp. Personal details (phone number, address, work/occupation, date of birth) remain private to the member and Admins/Organizers unless the member explicitly opts into the Community Directory.
6. **Bilingual Interface (`en` / `hi`):** Follows the same English and Hindi UI toggle pattern as `malay-online-classes`, while user-entered names, event titles, and remarks remain exactly as typed.
7. **Decoupled from Classes:** Runs as an independent repository and database on the same server so community events never risk breaking `malayonlineclasses.in` releases or mixing student and community data.

## Out of Scope for v1

- Real-time video broadcasting (cultural performances may link to external YouTube/photo URLs later). Ball-by-ball
  Cricket scoring with a live score on the match page was added later by spec 031; see
  `docs/runbooks/cricket-scoring.md`.
- Anything about money: fees, payments, receipts or tickets (`docs/adr/0013`).
- Automated PDF certificate generation (can be added as a post-v1 slice).
- Native iOS/Android App Store binaries (PWA covers mobile installation; TWA/Capacitor remains a future option if ever needed).

## Next: the complete community site (plan 10, specs 010–016)

The community site is the **parent**; each event is a **child mini-site** with the same blueprint, and the current
event is in front (spec 015, built first).

The site grows from an events tool into the samaj's own place: **news on the home page** with WhatsApp sharing, a
**photo gallery**, a **member register** that staff fill by hand or from Excel with helpers given plain roles, an
**activity library** instead of fixed games, **bracket templates** with players placed by hand or by drawing lots,
and a **Winners** page. Every screen follows the ease rules for members who are not computer people. Details:
[10-community-solution-plan.md](10-community-solution-plan.md).
