#!/usr/bin/env python3
"""
Test runner script for Algo Trading MVP.

Provides easy test execution with different configurations.
"""

import subprocess
import sys
import os


def run_pytest_command(args):
    """Run pytest with given arguments."""
    cmd = ['python', '-m', 'pytest'] + args
    print(f"Running: {' '.join(cmd)}")
    print("=" * 60)

    result = subprocess.run(cmd, cwd=os.getcwd())

    return result.returncode


def main():
    """Main test runner."""
    if len(sys.argv) < 2:
        print("Algo Trading MVP Test Runner")
        print("=" * 40)
        print("Usage:")
        print("  python run_tests.py all          # Run all tests")
        print("  python run_tests.py models       # Test models only")
        print("  python run_tests.py market_data  # Test market data")
        print("  python run_tests.py risk         # Test risk management")
        print("  python run_tests.py coverage     # Run with coverage")
        print("  python run_tests.py fast         # Skip slow tests")
        print("  python run_tests.py verbose      # Verbose output")
        sys.exit(1)

    command = sys.argv[1].lower()

    if command == 'all':
        return run_pytest_command(['tests/', '-v'])

    elif command == 'models':
        return run_pytest_command(['tests/test_models.py', '-v'])

    elif command == 'market_data':
        return run_pytest_command(['tests/test_market_data.py', '-v'])

    elif command == 'risk':
        return run_pytest_command(['-m', 'risk', '-v'])

    elif command == 'coverage':
        return run_pytest_command([
            'tests/',
            '--cov=core',
            '--cov-report=html',
            '--cov-report=term-missing',
            '-v'
        ])

    elif command == 'fast':
        return run_pytest_command(['tests/', '-v', '-m', 'not slow'])

    elif command == 'verbose':
        return run_pytest_command(['tests/', '-vv', '-s'])

    else:
        print(f"❌ Unknown command: {command}")
        return 1


if __name__ == '__main__':
    exit_code = main()

    # Force cleanup and exit
    try:
        from core.database import db_manager
        db_manager.cleanup()
        print("Database cleanup completed")
    except Exception as e:
        print(f"Warning: Error during cleanup: {e}")

    # Clean up any remaining threads
    try:
        import threading
        import time

        # Get all active threads except main thread
        active_threads = [t for t in threading.enumerate() if t != threading.main_thread()]

        if active_threads:
            print(f"Found {len(active_threads)} active threads:")
            for thread in active_threads:
                print(f"  - {thread.name}: daemon={thread.daemon}, alive={thread.is_alive()}")

            # Wait briefly for threads to finish
            time.sleep(0.5)

            # Force cleanup of any remaining non-daemon threads
            remaining_threads = [t for t in threading.enumerate()
                               if t != threading.main_thread() and t.is_alive() and not t.daemon]

            if remaining_threads:
                print(f"Force terminating {len(remaining_threads)} non-daemon threads")
                # Daemon threads will be terminated when main process exits

        print("Thread cleanup completed")

    except Exception as e:
        print(f"Warning: Error during thread cleanup: {e}")

    print("Forcing process exit...")
    import os
    os._exit(exit_code)