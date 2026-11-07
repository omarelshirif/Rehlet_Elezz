"""Runs the hourly sync and matching as a separate process, for deployments where
the web server shouldn't run them (set BACKGROUND_SYNC_ENABLED=False there).
Otherwise the web server starts the same scheduler by itself, and a shared lock
keeps the two from running at once."""
import os
import sys

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "Rehlet_Elezz.settings")
django.setup()

from listings.background import acquire_lock, run_forever  # noqa: E402

if not acquire_lock():
    sys.exit("The background scheduler is already running.")

print("Background sync is running. Keep this window open.")
run_forever()
