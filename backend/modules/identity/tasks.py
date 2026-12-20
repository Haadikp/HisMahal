"""Background jobs for the identity module."""

from urllib.parse import urlencode

from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail


@shared_task(autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def send_password_reset_email(user_id: int) -> bool:
    """The token is made here, inside the worker, so it never sits in the task queue."""
    user = get_user_model().objects.filter(pk=user_id, is_active=True).first()
    if user is None or not user.email:
        return False
    token = default_token_generator.make_token(user)
    # The token goes in the URL fragment, which browsers never send to servers or proxies.
    link = (
        f"{settings.FRONTEND_BASE_URL}/reset-password#"
        f"{urlencode({'uid': str(user.public_id), 'token': token})}"
    )
    minutes = settings.PASSWORD_RESET_TIMEOUT // 60
    send_mail(
        subject="Reset your Mahal Manager password",
        message=(
            f"Assalamu alaikum {user.display_name},\n\n"
            "Someone asked to reset the password for your Mahal Manager account. "
            f"If it was you, open this link within {minutes} minutes:\n\n{link}\n\n"
            "If you did not ask for this, ignore this email; your password stays the same.\n"
        ),
        from_email=None,
        recipient_list=[user.email],
    )
    return True
