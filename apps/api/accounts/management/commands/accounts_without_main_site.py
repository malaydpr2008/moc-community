"""Which accounts did not come through the main site? It only reads.

Every account is made by a sign-in through the main site (spec 007). Another one may only be a site
admin made on the server. For the operator, on the server: it shows email addresses.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta

from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import OuterRef, Subquery
from django.utils import timezone

from accounts.models import User
from accounts.services.person_numbers import person_number
from core.models import HistoryEntry

# The account and its tie to the main site are made in one step.
AT_ONCE = timedelta(minutes=5)


def _time(when: datetime | None) -> str:
    return timezone.localtime(when).strftime("%Y-%m-%d %H:%M") if when else "never"


class Command(BaseCommand):
    help = "List the accounts that did not come through the main site (reads only)."

    def handle(self, *args: object, **options: object) -> None:
        tied = SocialAccount.objects.filter(
            user=OuterRef("pk"), provider=settings.MOC_OIDC_PROVIDER_ID
        ).order_by("date_joined")
        users = list(
            User.objects.select_related("member_profile")
            .annotate(tied_at=Subquery(tied.values("date_joined")[:1]))
            .order_by("date_joined")
        )
        never = [u for u in users if u.tied_at is None]
        later = [u for u in users if u.tied_at and u.tied_at - u.date_joined > AT_ONCE]
        if not never and not later:
            self.stdout.write(
                self.style.SUCCESS(f"All {len(users)} accounts came through the main site.")
            )
            return
        self.stdout.write(f"{len(users)} accounts in all.")
        self._show("Did not come through the main site", never)
        self._show("Made without the main site and tied to it later", later)

    def _show(self, title: str, users: list[User]) -> None:
        self.stdout.write(self.style.WARNING(f"{title}: {len(users)}"))
        for user in users:
            member = getattr(user, "member_profile", None)
            card = f"{member.full_name} {person_number(member)}".strip() if member else "no card"
            self.stdout.write(
                f"- {user.email} | {card} | made {_time(user.date_joined)}"
                f" | last sign-in {_time(user.last_login)}"
                f"{' | site admin' if user.is_superuser else ''}"
            )
            done = Counter(
                HistoryEntry.objects.filter(actor=member).values_list("action", flat=True)
                if member
                else ()
            )
            for action, times in done.most_common(12):
                self.stdout.write(f"    {action}: {times}")
