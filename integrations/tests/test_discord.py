import json
import urllib.error
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.urls import reverse

from integrations.discord import TIMEOUT_SECONDS, send
from integrations.models import Announcement
from submissions.models import Submission

from .conftest import FLAG, WEBHOOK


def sent_messages(urlopen):
    return [json.loads(call.args[0].data)["content"] for call in urlopen.call_args_list]


def test_send_posts_json_with_timeout(discord):
    assert send(WEBHOOK, "hello @everyone") is True

    request = discord.call_args.args[0]
    payload = json.loads(request.data)
    assert request.full_url == WEBHOOK
    assert request.get_method() == "POST"
    assert payload == {"content": "hello @everyone", "allowed_mentions": {"parse": []}}
    assert discord.call_args.kwargs["timeout"] == TIMEOUT_SECONDS


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.HTTPError(WEBHOOK, 404, "Not Found", {}, None),
        urllib.error.URLError("no route"),
        TimeoutError(),
    ],
)
def test_send_failure_is_logged_without_webhook(discord, caplog, error):
    discord.side_effect = error

    assert send(WEBHOOK, "hello") is False
    assert "Discord webhook" in caplog.text
    assert "super-secret-token" not in caplog.text


@pytest.mark.django_db
def test_start_announced_once(discord, running_event):
    call_command("announce_events")
    call_command("announce_events")

    messages = sent_messages(discord)
    assert len(messages) == 1
    assert "Capture Flag CTF Unique" in messages[0] and "стартував" in messages[0]


@pytest.mark.django_db
def test_final_with_scoreboard(discord, make_event, make_user, challenge, organizer):
    event = make_event(-timedelta(hours=3), -timedelta(hours=1))
    event.challenges.add(challenge)
    solve = Submission.objects.create(user=make_user("neo"), challenge=challenge, event=event, is_correct=True)
    Submission.objects.filter(pk=solve.pk).update(created_at=event.start + timedelta(minutes=5))

    call_command("announce_events")
    call_command("announce_events")

    messages = sent_messages(discord)
    assert len(messages) == 1
    assert "завершено" in messages[0] and "1. neo" in messages[0]


@pytest.mark.django_db
def test_nothing_before_start_or_without_webhook(discord, make_event):
    make_event(timedelta(hours=1), timedelta(hours=2))
    make_event(-timedelta(hours=1), timedelta(hours=1), webhook="", title="Silent CTF")

    call_command("announce_events")

    assert discord.call_count == 0


@pytest.mark.django_db
def test_failed_announcement_is_retried(discord, running_event):
    discord.side_effect = urllib.error.URLError("discord is down")
    call_command("announce_events")
    assert not Announcement.objects.exists()

    discord.side_effect = None
    call_command("announce_events")

    assert Announcement.objects.filter(event=running_event, key="start").exists()


def submit(client, challenge, flag=FLAG):
    url = reverse("submissions:submission_list", kwargs={"pk": challenge.id})
    return client.post(url, {"flag": flag}, format="json")


@pytest.mark.django_db
def test_first_blood_announced_once(
    discord, running_event, challenge, make_user, client_for, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        submit(client_for(make_user("neo")), challenge)
        submit(client_for(make_user("trinity")), challenge)

    messages = sent_messages(discord)
    assert len(messages) == 1
    assert "First Blood" in messages[0] and "neo" in messages[0] and "Secret Live" in messages[0]


@pytest.mark.django_db
def test_wrong_flag_and_admin_do_not_trigger(
    discord, running_event, challenge, make_user, client_for, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        submit(client_for(make_user("neo")), challenge, flag="CTF{nope}")
        submit(client_for(make_user("admin", is_staff=True)), challenge)

    assert discord.call_count == 0


@pytest.mark.django_db
def test_no_first_blood_outside_event(
    discord, make_event, challenge, make_user, client_for, django_capture_on_commit_callbacks
):
    challenge.is_private = False
    challenge.save()
    make_event(-timedelta(hours=3), -timedelta(hours=1)).challenges.add(challenge)

    with django_capture_on_commit_callbacks(execute=True):
        submit(client_for(make_user("neo")), challenge)

    assert discord.call_count == 0


@pytest.mark.django_db
def test_discord_failure_does_not_break_submission(
    discord, running_event, challenge, make_user, client_for, django_capture_on_commit_callbacks
):
    discord.side_effect = urllib.error.URLError("discord is down")

    with django_capture_on_commit_callbacks(execute=True):
        response = submit(client_for(make_user("neo")), challenge)

    assert response.status_code == 201
    assert response.data["correct"] is True


@pytest.mark.django_db
def test_old_finished_event_not_announced(discord, make_event):
    make_event(-timedelta(days=3), -timedelta(days=2))

    call_command("announce_events")

    assert discord.call_count == 0


@pytest.mark.django_db
def test_unexpected_announcement_error_does_not_break_submission(
    running_event, challenge, make_user, client_for, django_capture_on_commit_callbacks, caplog
):
    with patch("submissions.views.announce_first_blood", side_effect=RuntimeError("boom")):
        with django_capture_on_commit_callbacks(execute=True):
            response = submit(client_for(make_user("neo")), challenge)

    assert response.status_code == 201
    assert "boom" in caplog.text
