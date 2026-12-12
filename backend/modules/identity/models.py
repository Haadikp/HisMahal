"""User model. Defined in M0 so the custom user exists from the first migration; M2 extends it."""

import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower


class User(AbstractUser):
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    email = models.EmailField(max_length=254, blank=True)
    language = models.CharField(max_length=5, default="en")
    must_reset_password = models.BooleanField(default=False)

    class Meta:
        db_table = "users"
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                name="uniq_user_email_ci",
                condition=~models.Q(email=""),
            ),
            models.UniqueConstraint(Lower("username"), name="uniq_user_username_ci"),
        ]
