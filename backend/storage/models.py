"""Evaluation storage. Published datasets and completed attempts are append-only."""

from uuid import uuid4

from tortoise import fields
from tortoise.models import Model


def new_id() -> str:
    return uuid4().hex


class DatasetVersion(Model):
    id = fields.CharField(32, primary_key=True, default=new_id)
    index_version = fields.CharField(128)
    report = fields.JSONField()
    published_at = fields.DatetimeField(null=True)
    excluded_rows = fields.JSONField(null=True)

    class Meta:
        table = "dataset_version"


class Case(Model):
    dataset = fields.ForeignKeyField("models.DatasetVersion", related_name="cases")
    case_id = fields.CharField(128)
    row_number = fields.IntField()
    data = fields.JSONField()

    class Meta:
        table = "evaluation_case"
        unique_together = (("dataset", "case_id"),)


class EvidenceMap(Model):
    dataset = fields.ForeignKeyField("models.DatasetVersion", related_name="chunks")
    chunk_id = fields.CharField(255)
    location = fields.JSONField()

    class Meta:
        table = "evidence_map"
        unique_together = (("dataset", "chunk_id"),)


class Run(Model):
    id = fields.CharField(32, primary_key=True, default=new_id)
    dataset = fields.ForeignKeyField("models.DatasetVersion", related_name="runs")
    operation_id = fields.CharField(128, unique=True)
    config = fields.JSONField()
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "evaluation_run"


class Experiment(Model):
    """One immutable comparison, including selected attempts and score revisions."""

    id = fields.CharField(32, primary_key=True, default=new_id)
    baseline = fields.ForeignKeyField("models.Run", related_name="baseline_experiments")
    experiment = fields.ForeignKeyField("models.Run", related_name="experiments")
    report = fields.JSONField()
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "experiment_report"


class RunCase(Model):
    run = fields.ForeignKeyField("models.Run", related_name="items")
    case = fields.ForeignKeyField("models.Case", related_name="items")
    status = fields.CharField(24, default="pending")

    class Meta:
        table = "run_case"
        unique_together = (("run", "case"),)


class Attempt(Model):
    id = fields.CharField(32, primary_key=True, default=new_id)
    item = fields.ForeignKeyField("models.RunCase", related_name="attempts")
    group_no = fields.IntField(default=1)
    sequence = fields.IntField(default=1)
    request_id = fields.CharField(128)
    request = fields.JSONField(null=True)
    response = fields.JSONField(null=True)
    error = fields.CharField(64, null=True)
    started_at = fields.DatetimeField()
    finished_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "attempt"
        unique_together = (("item", "group_no", "sequence"),)


class ReceiptResolution(Model):
    attempt = fields.OneToOneField("models.Attempt", related_name="resolution", primary_key=True)
    decision = fields.CharField(24)
    evidence_ref = fields.CharField(128)
    response = fields.JSONField(null=True)
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "receipt_resolution"


class BusinessReview(Model):
    """An independent, append-only US26 assessment of one successful answer."""

    attempt = fields.ForeignKeyField("models.Attempt", related_name="business_reviews")
    revision = fields.IntField()
    data = fields.JSONField()
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "business_review"
        unique_together = (("attempt", "revision"),)


class Score(Model):
    attempt = fields.ForeignKeyField("models.Attempt", related_name="scores")
    metric = fields.CharField(24)
    revision = fields.IntField(default=1)
    status = fields.CharField(24)
    value = fields.FloatField(null=True)
    reason = fields.CharField(128, null=True)

    class Meta:
        table = "metric_score"
        unique_together = (("attempt", "metric", "revision"),)


class JudgeRecord(Model):
    attempt = fields.OneToOneField("models.Attempt", related_name="judgment", primary_key=True)
    data = fields.JSONField()

    class Meta:
        table = "judge_record"


class JudgeBudget(Model):
    id = fields.IntField(primary_key=True)
    used_micro = fields.BigIntField(default=0)

    class Meta:
        table = "judge_budget"


class Retry(Model):
    run = fields.ForeignKeyField("models.Run", related_name="retries")
    operation_id = fields.CharField(128)
    selected = fields.JSONField()
    groups = fields.JSONField(source_field="groups_json")

    class Meta:
        table = "run_retry"
        unique_together = (("run", "operation_id"),)


class Review(Model):
    score = fields.ForeignKeyField("models.Score", related_name="reviews")
    revision = fields.IntField()
    conclusion = fields.CharField(128)
    note = fields.TextField()
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "score_review"
