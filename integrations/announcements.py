import logging
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from events.models import Event
from scoreboard.selectors import counted_solves, scoreboard

from .discord import escape, send
from .models import Announcement

logger = logging.getLogger(__name__)

TOP_SIZE = 10
FINAL_WINDOW = timedelta(days=1)


def deliver(event, key, make_content):
    try:
        with transaction.atomic():
            announcement = Announcement.objects.create(event=event, key=key)
    except IntegrityError:
        return False

    if send(event.discord_webhook, make_content()):
        logger.info("Announcement %s sent for event %s", key, event.id)
        return True

    announcement.delete()
    return False


def start_message(event):
    return (
        f"**{escape(event.title)}** стартував! Задач: {event.challenges.count()}. "
        f"Кінець <t:{int(event.end.timestamp())}:R>. Удачі, і не світіть флаги в чаті (ато бан, лол)."
    )


def final_message(event):
    rows = list(scoreboard(event)[:TOP_SIZE])
    if not rows:
        return f"**{escape(event.title)}** завершено. Ніхто нічого не зламав. Наступного разу пощастить."
    lines = [f"{place}. {escape(row['user__username'])} - {row['score']} XP" for place, row in enumerate(rows, start=1)]
    return f"**{escape(event.title)}** завершено! Фінальний скорборд:\n" + "\n".join(lines)


def announce_due_events():
    now = timezone.now()
    sent = 0
    events = Event.objects.exclude(discord_webhook="").filter(start__lte=now, end__gt=now - FINAL_WINDOW)
    for event in events:
        if event.end <= now:
            sent += deliver(event, "final", lambda event=event: final_message(event))
        else:
            sent += deliver(event, "start", lambda event=event: start_message(event))
    return sent


def announce_first_blood(submission):
    challenge = submission.challenge
    events = Event.objects.exclude(discord_webhook="").filter(
        challenges=challenge,
        start__lte=submission.created_at,
        end__gt=submission.created_at,
    )
    for event in events:
        first = counted_solves(event).filter(challenge=challenge).order_by("created_at", "id").first()
        if first is None or first.id != submission.id:
            continue
        deliver(
            event,
            f"first_blood:{challenge.id}",
            lambda event=event: (
                f"First Blood у **{escape(event.title)}**: **{escape(submission.user.username)}** "
                f"першим розв'язав '{escape(challenge.title)}'!"
            ),
        )
