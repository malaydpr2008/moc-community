"""Can this image run against this database? (spec 008)

The server's rollback (`just rollback <tag>`, `hc-apps --stack community rollback`) runs
`migration_state --check-runnable` with the older image first: if the database has migrations that
image doesn't contain, old code would meet a schema it doesn't know, so the rollback is refused.
"""

import sys
from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.db import connection
from django.db.migrations.loader import MigrationLoader


class Command(BaseCommand):
    help = "List applied migrations this code doesn't have; --check-runnable exits 1 if any."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--check-runnable",
            action="store_true",
            help="Exit 1 when the database is ahead of this code",
        )

    def handle(self, *args: Any, check_runnable: bool = False, **options: Any) -> None:
        loader = MigrationLoader(connection, ignore_no_migrations=True)
        unknown = sorted(set(loader.applied_migrations) - set(loader.disk_migrations))
        if not unknown:
            self.stdout.write("migrations: runnable (the database has nothing this code lacks)")
            return
        self.stdout.write("migrations: the database is ahead of this code:")
        for app, name in unknown:
            self.stdout.write(f"  {app}.{name}")
        if check_runnable:
            self.stderr.write("not runnable: restore the pre-deploy backup instead")
            sys.exit(1)
