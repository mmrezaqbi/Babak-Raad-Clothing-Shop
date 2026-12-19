from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from sms.models import SmsMessage
from sms.services import deliver

Status = SmsMessage.Status


class Command(BaseCommand):
    help = "Send messages still in the queue (cron, every few minutes). Messages stuck in 'sending' are marked failed."

    def handle(self, *args, **options):
        now = timezone.now()
        stuck = SmsMessage.objects.filter(status=Status.SENDING, created_at__lt=now - timedelta(minutes=10))
        stuck.update(status=Status.FAILED, error="نتیجهٔ ارسال نامشخص (برنامه حین ارسال متوقف شد)؛ پیش از ارسال دوباره گزارش ملی‌پیامک را ببینید.")
        sent = 0
        for pk in SmsMessage.objects.filter(status=Status.QUEUED, created_at__lt=now - timedelta(minutes=1)
                                            ).values_list("pk", flat=True):
            if deliver(pk):
                sent += 1
        self.stdout.write(self.style.SUCCESS(f"{sent} message(s) processed."))
