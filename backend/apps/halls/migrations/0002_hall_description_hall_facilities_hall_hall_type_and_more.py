# Generated safely for Step 1: extend Hall with type, location, description, facilities and add HallImage.

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('halls', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='hall',
            name='description',
            field=models.TextField(blank=True, default='', verbose_name='Description'),
        ),
        migrations.AddField(
            model_name='hall',
            name='facilities',
            field=models.JSONField(blank=True, default=list, verbose_name='Facilities'),
        ),
        migrations.AddField(
            model_name='hall',
            name='hall_type',
            field=models.CharField(
                choices=[
                    ('wedding', 'Wedding Hall'),
                    ('banquet', 'Banquet Hall'),
                    ('lawn', 'Garden / Lawn'),
                    ('mini', 'Mini Hall'),
                    ('conference', 'Conference Hall'),
                    ('other', 'Other'),
                ],
                default='wedding',
                max_length=20,
                verbose_name='Hall type',
            ),
        ),
        migrations.AddField(
            model_name='hall',
            name='location',
            field=models.CharField(blank=True, default='', max_length=200, verbose_name='Location'),
        ),
        migrations.CreateModel(
            name='HallImage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('image', models.ImageField(upload_to='halls/gallery/%Y/%m/', verbose_name='Photo')),
                ('caption', models.CharField(blank=True, max_length=160, verbose_name='Caption')),
                ('sort_order', models.PositiveSmallIntegerField(default=0)),
                ('is_primary', models.BooleanField(default=False)),
                ('hall', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='images', to='halls.hall')),
            ],
            options={
                'ordering': ['-is_primary', 'sort_order', 'id'],
            },
        ),
    ]
