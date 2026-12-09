from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('board', '0001_initial'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='contestpost',
            name='first_seen_at',
        ),
        migrations.RenameField(
            model_name='contestpost',
            old_name='last_seen_at',
            new_name='last_collected_at',
        ),
    ]
