"""Print the guide for files that are uploaded (spec 076): with made-up names, or those of an event.

uv run python manage.py files_guide > ../../docs/16-files-for-import.md
"""

from __future__ import annotations

import sys
from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.shortcuts import get_object_or_404

from events.models import Festival
from events.services.files.guide import MADE_UP, guide_for, guide_text


class Command(BaseCommand):
    help = "Print the guide for files that are uploaded."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("event", nargs="?", help="The address (slug) of an event.")

    def handle(self, *args: Any, **options: Any) -> None:
        event = options["event"]
        text = guide_for(get_object_or_404(Festival, slug=event)) if event else guide_text(MADE_UP)
        # Bytes, so that Hindi letters and line ends are the same on every computer.
        sys.stdout.buffer.write(text.encode())
