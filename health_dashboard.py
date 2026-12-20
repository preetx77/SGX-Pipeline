#!/usr/bin/env python3
"""Real-time health dashboard for SGX Pipeline."""

import sys
import time
import os
sys.path.insert(0, '.')

from utils.health_monitor import HealthMonitor, format_health_display


def clear_screen():
    """Clear terminal screen."""
    os.system('cls' if os.name == 'nt' else 'clear')


def main():
    """Display real-time health dashboard."""
    monitor = HealthMonitor()
    
    print("Starting real-time health dashboard...")
    print("Press Ctrl+C to exit\n")
    time.sleep(2)
    
    try:
        while True:
            clear_screen()
            stats = monitor.get_realtime_stats()
            print(format_health_display(stats))
            print("\n[Refreshing every 5 seconds... Press Ctrl+C to exit]\n")
            time.sleep(5)
    
    except KeyboardInterrupt:
        print("\n\nDashboard stopped.")
        sys.exit(0)


if __name__ == "__main__":
    main()
