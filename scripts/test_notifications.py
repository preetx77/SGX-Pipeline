"""Quick test of notification system with historical data."""
import sys
import time
sys.path.insert(0, '.')

from watchers.sgx_watcher import SGXWatcher
import logging

logging.basicConfig(level=logging.INFO)

print("=" * 80)
print("NOTIFICATION SYSTEM TEST")
print("=" * 80)
print("\nResetting state to process historical announcements...")
print("This will trigger alerts for recent high-priority announcements.\n")

watcher = SGXWatcher()

print("Running watcher cycle...")
try:
    watcher.run_once()
    print("\n✅ Watcher cycle completed")
except Exception as e:
    print(f"\n❌ Error: {e}")
    import traceback
    traceback.print_exc()

print("\nCheck Telegram chat for notifications.")
print("=" * 80)
