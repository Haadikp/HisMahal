"""Notification providers (FR-14.3). Only the interface and an email provider are built; SMS
and WhatsApp need a provider account (for example an Indian DLT-registered SMS gateway or the
WhatsApp Business API) and are logged, not sent, until one is configured."""

import logging
from datetime import timedelta
from typing import Protocol

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.module_loading import import_string

from core.models import NotificationOutbox as OutboxMessage

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5


def _period_unlocked(p: dict) -> tuple[str, str]:
    return (
        "Mahal Manager: a locked month was unlocked",
        f"{p.get('unlocked_by', 'A user')} unlocked month {p.get('month', '')} "
        f"for sub-committee {p.get('sub_committee_id', '')}.\nReason: {p.get('reason', '')}\n",
    )


def _backup_stale(p: dict) -> tuple[str, str]:
    return (
        "Mahal Manager: backup overdue",
        "The Mahal Manager backup has not completed in the last 26 hours.\n"
        f"Last good backup: {p.get('last_ok', 'never')}.\n\n"
        "Open Settings > Backup to see the error, or check the backup container log.\n",
    )


# Message text lives here, not in the queue: rows hold a template name and its values.
TEMPLATES = {"period_unlocked": _period_unlocked, "backup_stale": _backup_stale}


def render(message: OutboxMessage) -> tuple[str, str]:
    return TEMPLATES[message.template](message.payload or {})


class Provider(Protocol):
    def send(self, message: OutboxMessage) -> str:
        """Deliver the message and return the provider's reference. Raise to retry later."""
        ...


class EmailProvider:
    def send(self, message: OutboxMessage) -> str:
        subject, body = render(message)
        send_mail(
            subject=subject,
            message=body,
            from_email=None,
            recipient_list=[message.recipient],
        )
        return "email"


class LogOnlyProvider:
    """Stand-in until a real SMS or WhatsApp provider is configured. Never logs the content
    or the full recipient."""

    def send(self, message: OutboxMessage) -> str:
        logger.info(
            "notification_not_sent_no_provider",
            extra={"channel": message.channel, "recipient_tail": message.recipient[-4:]},
        )
        return "log-only"


def provider_for(channel: str) -> Provider:
    path = settings.NOTIFY_PROVIDERS.get(channel)
    if not path:
        raise LookupError(f"No provider configured for {channel}")
    return import_string(path)()


def enqueue(channel: str, recipient: str, template: str, payload: dict, *, key: str):
    """Add a message once per key. A second call with the same key returns the first row."""
    if template not in TEMPLATES:
        raise KeyError(template)
    try:
        with transaction.atomic():
            return OutboxMessage.objects.create(
                channel=channel,
                recipient=recipient,
                template=template,
                payload=payload,
                dedupe_key=key,
                next_attempt_at=timezone.now(),
            )
    except IntegrityError:
        return OutboxMessage.objects.get(dedupe_key=key)


def deliver_due(limit: int = 50) -> int:
    """Send messages that are due. Each row is locked while it is sent, so two workers never
    send the same message; failures back off 1, 4, 9, 16 minutes, then stop."""
    sent = 0
    now = timezone.now()
    ids = list(
        OutboxMessage.objects.filter(status="pending", next_attempt_at__lte=now)
        .order_by("next_attempt_at")
        .values_list("pk", flat=True)[:limit]
    )
    for pk in ids:
        with transaction.atomic():
            msg = (
                OutboxMessage.objects.select_for_update(skip_locked=True)
                .filter(pk=pk, status="pending")
                .first()
            )
            if msg is None:
                continue
            msg.attempts += 1
            try:
                provider_for(msg.channel).send(msg)
            except Exception as exc:
                msg.last_error = type(exc).__name__[:300]
                if msg.attempts >= MAX_ATTEMPTS:
                    msg.status = OutboxMessage.Status.FAILED
                else:
                    msg.next_attempt_at = timezone.now() + timedelta(minutes=msg.attempts**2)
                logger.warning(
                    "notification_failed",
                    extra={
                        "channel": msg.channel,
                        "attempt": msg.attempts,
                        "error": msg.last_error,
                    },
                )
            else:
                msg.status = OutboxMessage.Status.SENT
                msg.last_error = ""
                sent += 1
            msg.save()
    return sent
