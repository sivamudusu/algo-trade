#!/bin/bash
# Clear Risk Tables - Simple Shell Script
# Clears only daily_risk_summary and risk_events tables

echo "🧹 Clearing risk tables..."

# Get script directory
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Activate virtual environment and run cleanup
cd "$PROJECT_ROOT"
source alogenv/bin/activate
python scripts/clear_risk_tables.py

echo "✅ Done!"
