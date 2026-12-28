"""Draw the pictures anew that were stored as they were brought. For the operator, on the server.

It can run again at any time. Files that nothing uses any more are only listed; ``--delete-unused``
deletes them too.
"""

from __future__ import annotations

from typing import Any

from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandParser

from events.services import stored_pictures


class Command(BaseCommand):
    help = "Draw stored pictures anew: small, and without what the phone wrote into them."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--delete-unused", action="store_true", help="Also delete files that nothing uses."
        )

    def handle(self, *args: Any, delete_unused: bool = False, **options: Any) -> None:
        found = stored_pictures.draw_anew()
        self.stdout.write(f"Pictures drawn anew: {found.drawn}. Already fine: {found.fine}.")
        self._list("Stay as they are, please look at them", found.stays)
        left = stored_pictures.unused()
        if delete_unused:
            for file in left:
                default_storage.delete(file)
            self.stdout.write(f"Deleted, because nothing uses them: {len(left)}")
        elif left:
            self._list("Files that nothing uses", left)
            self.stdout.write("To delete these files too: clean_pictures --delete-unused")

    def _list(self, title: str, lines: list[str]) -> None:
        if lines:
            self.stdout.write(self.style.WARNING(f"{title}: {len(lines)}"))
        for line in lines:
            self.stdout.write(f"- {line}")
