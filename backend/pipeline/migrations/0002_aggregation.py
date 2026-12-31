import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """집계 게시 (03 T09·T13·T14): pipeline_run 컬럼 4개, mart_daily, mart_defect_daily"""

    dependencies = [
        ('pipeline', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='pipelinerun',
            name='retry_of_run',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='retries', to='pipeline.pipelinerun'),
        ),
        # 기존 행은 빈 범위({})로 채움. 새 행은 항상 값을 넣어야 함
        migrations.AddField(
            model_name='pipelinerun',
            name='scope',
            field=models.JSONField(default=dict),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='pipelinerun',
            name='output_dir',
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
        migrations.AddField(
            model_name='pipelinerun',
            name='row_count',
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name='pipelinerun',
            constraint=models.CheckConstraint(condition=models.Q(('row_count__isnull', True), ('row_count__gte', 0), _connector='OR'), name='run_row_count_valid'),
        ),
        migrations.CreateModel(
            name='MartDaily',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('inspected_date', models.DateField(unique=True)),
                ('ok_count', models.IntegerField(default=0)),
                ('ng_count', models.IntegerField(default=0)),
                ('unknown_count', models.IntegerField(default=0)),
                ('failed_count', models.IntegerField(default=0)),
                ('run', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='pipeline.pipelinerun')),
            ],
            options={
                'db_table': 'mart_daily',
                'constraints': [models.CheckConstraint(condition=models.Q(('ok_count__gte', 0), ('ng_count__gte', 0), ('unknown_count__gte', 0), ('failed_count__gte', 0)), name='mart_daily_counts_valid')],
            },
        ),
        migrations.CreateModel(
            name='MartDefectDaily',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('inspected_date', models.DateField()),
                ('class_label', models.CharField(max_length=50)),
                ('box_count', models.IntegerField(default=0)),
                ('run', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='pipeline.pipelinerun')),
            ],
            options={
                'db_table': 'mart_defect_daily',
                'constraints': [models.UniqueConstraint(fields=('inspected_date', 'class_label'), name='mart_defect_date_class_uk'), models.CheckConstraint(condition=models.Q(('box_count__gte', 0)), name='mart_defect_box_count_valid')],
            },
        ),
    ]
