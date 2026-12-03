from django.core.management.base import BaseCommand

from integrations.announcements import announce_due_events


class Command(BaseCommand):
    help = "надсилає в Discord анонси старту і фіналу змагань, повторно нічого не надсилає"

    def handle(self, *args, **options):
        sent = announce_due_events()
        self.stdout.write(f"Надіслано анонсів: {sent}")
