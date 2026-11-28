"""Uses what is left of DealApp's daily numbers on the customers still without one, a few each hour.

The requests sync asks for a new request's number as the request arrives, and it runs before
this in each cycle. This pass then takes the newest requests that have no number yet: the
day's own that the sync could not ask about, then older ones. A few of the day's numbers are
kept free for the requests that arrive before the next cycle.
"""
from django.conf import settings

from .fill_customer_phones import Command as FillCommand

# Spread over the day rather than all at once: DealApp put the account under review after about
# a hundred asks in a row.
MOST_PER_RUN = 5
# A request that takes chat only costs a read and no number, and is not read again.
MOST_READ_PER_RUN = 30
KEPT_FOR_NEW_REQUESTS = 10


class Command(FillCommand):
    help = "يسحب أرقام عملاء ديل أب الذين لا رقم لهم بعد، الأحدث أولًا، بما تبقّى من الحد اليومي"

    def add_arguments(self, parser):
        pass

    def handle(self, *args, **options):
        if not settings.DEALAPP_PULL_PHONES:
            self.stdout.write("سحب أرقام ديل أب التلقائي متوقف من الإعدادات.")
            return
        super().handle(most=MOST_PER_RUN, read=MOST_READ_PER_RUN, reserve=KEPT_FOR_NEW_REQUESTS)
