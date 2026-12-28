"""Operator command to bootstrap or promote a global Admin via RoleAssignment."""

from django.core.management.base import BaseCommand, CommandParser

from accounts import oidc
from accounts.adapters import ensure_member_profile_for_user
from accounts.models import RoleAssignment, User
from accounts.services.roles import assign_role


class Command(BaseCommand):
    help = (
        "Promote an email address to global ADMIN via RoleAssignment (creating account if needed)."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("email", type=str, help="Email address to promote to global ADMIN")

    def handle(self, *args: object, **options: object) -> None:
        email = str(options["email"]).strip().lower()
        user, created = User.objects.get_or_create(email=email)
        profile = ensure_member_profile_for_user(user)
        assign_role(member=profile, role=RoleAssignment.Role.ADMIN)
        status_word = "Created & promoted" if created else "Promoted"
        self.stdout.write(self.style.SUCCESS(f"{status_word} {email} to global ADMIN."))
        if not oidc.came_through_main_site(user):
            self.stdout.write(
                self.style.WARNING(
                    "This account has not signed in through the main site, so nobody has checked "
                    "that the address belongs to this person."
                )
            )
