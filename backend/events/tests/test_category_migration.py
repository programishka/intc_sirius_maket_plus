from pathlib import Path

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from events.management.commands.import_events import read_events


class CategoryMigrationTests(TransactionTestCase):
    before_category = ("events", "0005_event_registration")
    category_schema = ("events", "0006_category")
    category_data = ("events", "0007_seed_categories")

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        return executor.migrate([target]).apps

    def test_demo_import_backfill_rollback_and_reapply(self):
        demo = Path(__file__).resolve().parents[1] / "demo/events.csv"
        with demo.open(encoding="utf-8", newline="") as stream:
            events, _ = read_events(stream)
        events["01"].direction = "Культура и искусство"

        self.addCleanup(self.migrate, self.category_data)
        before = self.migrate(self.before_category).get_model("events", "Event")
        fields = [field.attname for field in before._meta.fields]
        before.objects.bulk_create([
            before(**{name: getattr(event, name) for name in fields}) for event in events.values()
        ])

        expected = {"10": "science", "08": "tech", "07": "business", "02": "education", "09": "sport", "01": None}
        for attempt in range(2):
            with self.subTest(attempt=attempt):
                apps = self.migrate(self.category_data)
                category = apps.get_model("events", "Category")
                event = apps.get_model("events", "Event")
                slugs = ["science", "tech", "business", "education", "sport"]
                self.assertEqual(list(category.objects.values_list("slug", "color")), [(slug, slug) for slug in slugs])
                self.assertEqual(dict(event.objects.filter(pk__in=expected).values_list("pk", "category__slug")), expected)
                self.assertEqual(event.objects.count(), 12)

                apps = self.migrate(self.category_schema)
                self.assertFalse(apps.get_model("events", "Category").objects.exists())
                self.assertFalse(apps.get_model("events", "Event").objects.filter(category__isnull=False).exists())
                self.migrate(self.before_category)
