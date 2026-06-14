#!/usr/bin/env python3
import sys
import json
import subprocess
from datetime import datetime

def run_team_db(sql):
    result = subprocess.run(["team-db", sql], capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error running team-db: {result.stderr}", file=sys.stderr)
        sys.exit(1)
    return json.loads(result.stdout)

def show_new():
    print("=== NEW INQUIRIES ===")
    sql = "SELECT id, name, email_or_phone, message, machine, type, created_at FROM inquiries WHERE status = 'new' ORDER BY created_at DESC"
    rows = run_team_db(sql)
    if not rows:
        print("No new inquiries found.")
        return
    for r in rows:
        print(f"ID: {r['id']}")
        print(f"Received: {r['created_at']}")
        print(f"From: {r['name']} ({r['email_or_phone']})")
        print(f"Type: {r['type'].upper()} | Machine: {r['machine'] or 'N/A'}")
        print(f"Message: {r['message']}")
        print("-" * 40)

def mark_replied(inquiry_id):
    # Verify it exists
    check_sql = f"SELECT id, status FROM inquiries WHERE id = {int(inquiry_id)}"
    try:
        rows = run_team_db(check_sql)
    except ValueError:
        print("Error: ID must be an integer.")
        return
    if not rows:
        print(f"Error: No inquiry found with ID {inquiry_id}.")
        return
    
    inquiry = rows[0]
    if inquiry['status'] == 'replied':
        print(f"Inquiry {inquiry_id} is already marked as replied.")
        return

    sql = f"UPDATE inquiries SET status = 'replied', replied_at = datetime('now') WHERE id = {int(inquiry_id)}"
    run_team_db(sql)
    print(f"Successfully marked inquiry {inquiry_id} as replied.")

def show_metrics():
    print("=== INQUIRY RESPONSE METRICS ===")
    # Get all inquiries
    sql = "SELECT id, created_at, replied_at, status FROM inquiries"
    rows = run_team_db(sql)
    if not rows:
        print("No inquiries recorded yet.")
        return

    total = len(rows)
    new_count = sum(1 for r in rows if r['status'] == 'new')
    replied_count = sum(1 for r in rows if r['status'] == 'replied')
    
    within_24h = 0
    over_24h = 0
    no_reply_timestamp = 0

    for r in rows:
        if r['replied_at'] and r['created_at']:
            try:
                created = datetime.strptime(r['created_at'], "%Y-%m-%d %H:%M:%S")
                replied = datetime.strptime(r['replied_at'], "%Y-%m-%d %H:%M:%S")
                diff = replied - created
                hours = diff.total_seconds() / 3600.0
                if hours <= 24.0:
                    within_24h += 1
                else:
                    over_24h += 1
            except Exception as e:
                # Fallback to general parsing if format differs
                try:
                    created = datetime.fromisoformat(r['created_at'].replace(' ', 'T'))
                    replied = datetime.fromisoformat(r['replied_at'].replace(' ', 'T'))
                    diff = replied - created
                    hours = diff.total_seconds() / 3600.0
                    if hours <= 24.0:
                        within_24h += 1
                    else:
                        over_24h += 1
                except Exception:
                    no_reply_timestamp += 1
        elif r['status'] == 'replied':
            no_reply_timestamp += 1

    print(f"Total Inquiries: {total}")
    print(f"New Inquiries (Unanswered): {new_count}")
    print(f"Replied Inquiries: {replied_count}")
    print(f"  - Answered within 24h: {within_24h}")
    print(f"  - Answered after 24h: {over_24h}")
    if no_reply_timestamp > 0:
        print(f"  - Answered (missing timestamps): {no_reply_timestamp}")

    # Calculate rates
    if replied_count > 0:
        replied_with_time = within_24h + over_24h
        if replied_with_time > 0:
            rate_replied = (within_24h / replied_with_time) * 100
            print(f"Response rate within 24h (of timed replies): {rate_replied:.1f}%")
    if total > 0:
        rate_overall = (within_24h / total) * 100
        print(f"Overall 24h Target Response Rate (within 24h / total): {rate_overall:.1f}%")
        print(f"Target response rate KPI (>95%): {'MET' if rate_overall >= 95 else 'NOT MET'}")

def show_help():
    print("Inquiry Tracker CLI")
    print("Usage:")
    print("  python3 inquiry-tracker.py show           Show all new (unanswered) inquiries")
    print("  python3 inquiry-tracker.py mark <id>      Mark an inquiry as replied")
    print("  python3 inquiry-tracker.py metrics       Show response time and performance metrics")
    print("  python3 inquiry-tracker.py help          Show this help message")

def main():
    if len(sys.argv) < 2:
        show_help()
        sys.exit(1)

    cmd = sys.argv[1].lower()
    if cmd == 'show':
        show_new()
    elif cmd == 'mark':
        if len(sys.argv) < 3:
            print("Error: Please provide an inquiry ID to mark as replied.")
            sys.exit(1)
        mark_replied(sys.argv[2])
    elif cmd == 'metrics':
        show_metrics()
    elif cmd in ('help', '--help', '-h'):
        show_help()
    else:
        print(f"Unknown command: {cmd}")
        show_help()
        sys.exit(1)

if __name__ == '__main__':
    main()
