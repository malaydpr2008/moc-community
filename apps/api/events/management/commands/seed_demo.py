"""Development only: an event with made-up people, built from the library's games and groups."""

from __future__ import annotations

import random
from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from accounts.models import MemberProfile
from events.models import (
    ActivityType,
    CategoryModule,
    EventCategory,
    EventRegistration,
    Festival,
    Team,
    TeamMember,
)
from events.services.category_modules import combine_categories
from events.services.clean_up import delete_event, preview_event
from events.services.current import set_current, today
from events.services.setup import set_activities

SLUG = "demo-event"
WOMEN = [("Asha", "आशा"), ("Bhavna", "भावना"), ("Kavita", "कविता"), ("Meera", "मीरा")]
WOMEN += [("Leela", "लीला"), ("Rekha", "रेखा"), ("Sunita", "सुनीता"), ("Usha", "उषा")]
MEN = [("Anil", "अनिल"), ("Deepak", "दीपक"), ("Hemant", "हेमंत"), ("Kiran", "किरण")]
MEN += [("Rohan", "रोहन"), ("Suresh", "सुरेश"), ("Vijay", "विजय"), ("Nitin", "नितिन")]
SURNAMES = [("Testwala", "टेस्टवाला"), ("Sampleji", "सैंपलजी"), ("Demokar", "डेमोकर")]
PLACES = [("Oakville", "ओकविल"), ("Pinetown", "पाइनटाउन"), ("Lakeside", "लेकसाइड")]
FORMATS = {"DOUBLES": ("doubles",), "TEAM": ("team",)}
TEAM_SIZE = {EventCategory.EntryType.DOUBLES: 2, EventCategory.EntryType.TEAM: 6}


class Command(BaseCommand):
    help = "Create the demo event with made-up people; the demo event made before is deleted."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--people", type=int, default=48)
        parser.add_argument("--days", type=int, default=10, help="Days until the event starts")

    @transaction.atomic
    def handle(self, *args: object, **options: object) -> None:
        if not settings.DEBUG:
            raise CommandError("Made-up people belong in development only (DEBUG is off).")
        old = Festival.objects.filter(slug=SLUG).first()
        if old is not None:
            delete_event(old, actor=None, confirm=old.title, seen=preview_event(old)["seen"])

        dice = random.Random(7)  # The same event every time.
        event = self._event(today() + timedelta(days=int(options["days"])))
        people = [self._person(i, dice) for i in range(int(options["people"]))]
        entries = sum(
            self._enter(category, people, dice)
            for category in EventCategory.objects.filter(module__festival=event)
        )
        self.stdout.write(
            self.style.SUCCESS(f"/events/{SLUG}: {len(people)} people, {entries} entries.")
        )

    def _event(self, start: date) -> Festival:
        event = Festival.objects.create(
            title="Demo Event",
            title_hi="नमूना आयोजन",
            slug=SLUG,
            start_date=start,
            end_date=start + timedelta(days=1),
            venue="Riverside",
            venue_hi="नदी किनारा",
            organizer_name="Test Community Society",
            organizer_name_hi="परीक्षा समाज",
            is_published=True,
            public_intake_open=True,
            status=Festival.Status.OPEN_FOR_REGISTRATION,
        )
        set_activities(event, list(ActivityType.objects.values_list("pk", flat=True)))
        blocks = {(b.dimension, b.slug): b.pk for b in CategoryModule.objects.all()}
        for module in event.modules.all():
            if not module.categories.exists():
                combine_categories(
                    module,
                    [
                        {
                            "format_id": blocks["FORMAT", how],
                            "group_id": blocks["GROUP", who],
                            "age_tier_id": blocks["AGE_TIER", "open"],
                        }
                        for who in ("women", "men")
                        for how in FORMATS.get(module.activity_type.entry_kind, ("singles",))
                    ],
                )
        return set_current(event, True)

    def _person(self, i: int, dice: random.Random) -> MemberProfile:
        woman = i % 2 == 0
        names = WOMEN if woman else MEN
        first, last = names[i // 2 % len(names)], SURNAMES[i // 16 % len(SURNAMES)]
        place = PLACES[i % len(PLACES)]
        return MemberProfile.objects.create(
            full_name=f"{first[0]} {last[0]}",
            full_name_hi=f"{first[1]} {last[1]}",
            village_unit=place[0],
            village_unit_hi=place[1],
            gender=MemberProfile.Gender.FEMALE if woman else MemberProfile.Gender.MALE,
            date_of_birth=date(dice.randint(1975, 2016), dice.randint(1, 12), dice.randint(1, 28)),
            phone=f"+91980000{i:04d}",
            is_guest_profile=True,
        )

    def _enter(
        self, category: EventCategory, people: list[MemberProfile], dice: random.Random
    ) -> int:
        size = TEAM_SIZE.get(category.entry_type, 1)
        picked = dice.sample(people, min(len(people), size * 4))
        if size == 1:
            for person in picked:
                EventRegistration.objects.create(category=category, member=person)
            return len(picked)
        sides = [picked[i : i + size] for i in range(0, len(picked) - size + 1, size)]
        for number, side in enumerate(sides, 1):
            name = " / ".join(p.full_name for p in side) if size == 2 else f"Team {number}"
            team = Team.objects.create(category=category, name=name, captain_member=side[0])
            for person in side:
                TeamMember.objects.create(team=team, member=person)
            EventRegistration.objects.create(category=category, team=team)
        return len(sides)
