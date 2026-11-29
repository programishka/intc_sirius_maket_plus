import re
from itertools import batched

from django.db import migrations


SEED = (
    ("science", "Наука", "наука, биомедицина"),
    ("tech", "Технологии", "технологии, ит"),
    ("business", "Бизнес", "бизнес, предпринимательство"),
    ("education", "Образование", "образование"),
    ("sport", "Спорт", "спорт"),
)


def seed_categories(apps, schema_editor):
    database = schema_editor.connection.alias
    categories = apps.get_model("events", "Category").objects.using(database)
    events = apps.get_model("events", "Event").objects.using(database)
    seeded = categories.bulk_create([
        categories.model(slug=slug, name=name, color=slug, order=order, keywords=keywords)
        for order, (slug, name, keywords) in enumerate(SEED, start=1)
    ])
    by_word = {word.strip(): category.pk for category in seeded for word in category.keywords.split(",")}
    for batch in batched(events.only("direction").iterator(), 500):
        matched = []
        for event in batch:
            word = re.split(r"[\s-]+", event.direction.strip(), maxsplit=1)[0].lower()
            if word in by_word:
                event.category_id = by_word[word]
                matched.append(event)
        events.bulk_update(matched, ["category"])


def clear_categories(apps, schema_editor):
    database = schema_editor.connection.alias
    apps.get_model("events", "Event").objects.using(database).update(category=None)
    apps.get_model("events", "Category").objects.using(database).all().delete()


class Migration(migrations.Migration):
    dependencies = [("events", "0006_category")]
    operations = [migrations.RunPython(seed_categories, clear_categories)]
