import os

import cloudinary
import cloudinary.api

from django.core.management.base import BaseCommand
from members.models import Member


class Command(BaseCommand):
    help = "Repairs passport_photo filenames by restoring missing file extensions from Cloudinary."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show changes without updating the database."
        )

    def handle(self, *args, **options):

        dry_run = options["dry_run"]

        # Configure Cloudinary
        cloudinary.config(
            cloud_name=os.environ["CLOUDINARY_CLOUD_NAME"],
            api_key=os.environ["CLOUDINARY_API_KEY"],
            api_secret=os.environ["CLOUDINARY_API_SECRET"],
            secure=True,
        )

        self.stdout.write("")
        self.stdout.write("Loading Cloudinary assets...")

        lookup = {}
        next_cursor = None

        while True:

            result = cloudinary.api.resources(
                resource_type="image",
                type="upload",
                prefix="passport_photos",
                max_results=500,
                next_cursor=next_cursor,
            )

            for asset in result["resources"]:

                public_id = asset["public_id"]
                extension = asset["format"]

                lookup[public_id] = f"{public_id}.{extension}"

            next_cursor = result.get("next_cursor")

            if not next_cursor:
                break

        self.stdout.write(f"Loaded {len(lookup)} Cloudinary assets.\n")

        processed = 0
        updated = 0
        already_ok = 0
        missing = 0

        for member in Member.objects.exclude(passport_photo=""):

            processed += 1

            current = member.passport_photo.name

            if "." in os.path.basename(current):
                already_ok += 1
                continue

            corrected = lookup.get(current)

            if not corrected:
                missing += 1
                self.stdout.write(
                    self.style.WARNING(
                        f"NOT FOUND: {current}"
                    )
                )
                continue

            if dry_run:

                self.stdout.write(
                    f"[DRY RUN]\n"
                    f"    {current}\n"
                    f" -> {corrected}\n"
                )

            else:

                member.passport_photo.name = corrected
                member.save(update_fields=["passport_photo"])

                self.stdout.write(
                    self.style.SUCCESS(
                        f"UPDATED\n"
                        f"    {current}\n"
                        f" -> {corrected}\n"
                    )
                )

            updated += 1

        self.stdout.write("")
        self.stdout.write("=" * 50)
        self.stdout.write("SUMMARY")
        self.stdout.write("=" * 50)
        self.stdout.write(f"Processed        : {processed}")
        self.stdout.write(f"{'Would update' if dry_run else 'Updated'}          : {updated}")
        self.stdout.write(f"Already correct  : {already_ok}")
        self.stdout.write(f"Missing          : {missing}")

        if dry_run:
            self.stdout.write("")
            self.stdout.write(
                self.style.WARNING(
                    "Dry run completed. No database records were changed."
                )
            )
        else:
            self.stdout.write("")
            self.stdout.write(
                self.style.SUCCESS(
                    "Repair completed successfully."
                )
            )