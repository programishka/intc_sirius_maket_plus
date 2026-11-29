import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("events", "0005_event_registration")]

    operations = [
        migrations.CreateModel(
            name="Category",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField("Название", max_length=60, unique=True)),
                ("slug", models.SlugField("Код", unique=True)),
                ("color", models.CharField("Цвет", max_length=9, choices=[
                    ("science", "Наука"), ("tech", "Технологии"), ("business", "Бизнес"),
                    ("education", "Образование"), ("sport", "Спорт"), ("neutral", "Нейтральный"),
                ])),
                ("order", models.PositiveSmallIntegerField("Порядок")),
                ("keywords", models.CharField("Ключевые слова", blank=True, help_text="Через запятую.")),
            ],
            options={
                "verbose_name": "категория",
                "verbose_name_plural": "категории",
                "ordering": ("order", "name"),
                "constraints": [models.CheckConstraint(
                    condition=~models.Q(slug="neutral"),
                    name="category_slug_not_neutral",
                    violation_error_message="Код neutral зарезервирован для мероприятий без категории.",
                )],
            },
        ),
        migrations.AddField(
            model_name="event",
            name="category",
            field=models.ForeignKey(
                "events.category", verbose_name="Категория", null=True, blank=True,
                on_delete=django.db.models.deletion.PROTECT, related_name="events",
            ),
        ),
    ]
