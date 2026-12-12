from django.db import models

from core.models_base import SoftDeleteModel
from core.scoping import ScopedQuerySet


class Widget(SoftDeleteModel):
    name = models.CharField(max_length=50)
    sub_committee_id = models.IntegerField()

    scoped = ScopedQuerySet.as_manager()

    class Meta:
        app_label = "testapp"
