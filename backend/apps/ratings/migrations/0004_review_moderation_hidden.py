# Generated manually for AnimeRank v0.5 moderation flag on reviews.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("ratings", "0003_review"),
    ]

    operations = [
        migrations.AddField(
            model_name="review",
            name="hidden_by_moderation",
            field=models.BooleanField(default=False),
        ),
    ]
