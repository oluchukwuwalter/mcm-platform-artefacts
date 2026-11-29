import requests

import cloudinary
import cloudinary.api

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Migrate Cloudinary media to Cloudflare R2"

    def add_arguments(self, parser):
        parser.add_argument(
            "--folder",
            required=True,
            choices=[
                "passport_photos",
                "certificates",
            ],
        )

        parser.add_argument(
            "--limit",
            type=int,
            default=None,
        )

    def handle(self, *args, **options):

        folder = options["folder"]
        limit = options["limit"]

        cloudinary.config(
            cloud_name=settings.CLOUDINARY_CLOUD_NAME,
            api_key=settings.CLOUDINARY_API_KEY,
            api_secret=settings.CLOUDINARY_API_SECRET,
            secure=True,
        )

        migrated = 0
        skipped = 0
        failed = 0
        processed = 0

        next_cursor = None

        while True:

            result = cloudinary.api.resources(
                resource_type="image",
                type="upload",
                prefix=folder,
                max_results=500,
                next_cursor=next_cursor,
            )

            resources = result.get("resources", [])

            if not resources:
                break

            for asset in resources:

                if limit and processed >= limit:
                    break

                processed += 1

                public_id = asset["public_id"]
                extension = asset.get("format")

                object_key = f"{public_id}.{extension}"

                if default_storage.exists(object_key):

                    skipped += 1

                    self.stdout.write(
                        self.style.WARNING(
                            f"SKIPPED : {object_key}"
                        )
                    )

                    continue

                try:

                    response = requests.get(
                        asset["secure_url"],
                        timeout=120,
                    )

                    response.raise_for_status()

                    default_storage.save(
                        object_key,
                        ContentFile(response.content),
                    )

                    migrated += 1

                    self.stdout.write(
                        self.style.SUCCESS(
                            f"MIGRATED : {object_key}"
                        )
                    )

                except Exception as e:

                    failed += 1

                    self.stdout.write(
                        self.style.ERROR(
                            f"FAILED : {object_key}"
                        )
                    )

                    self.stdout.write(str(e))

            if limit and processed >= limit:
                break

            next_cursor = result.get("next_cursor")

            if not next_cursor:
                break

        self.stdout.write("")
        self.stdout.write("=" * 60)
        self.stdout.write(f"Folder    : {folder}")
        self.stdout.write(f"Processed : {processed}")
        self.stdout.write(f"Migrated  : {migrated}")
        self.stdout.write(f"Skipped   : {skipped}")
        self.stdout.write(f"Failed    : {failed}")