#!/usr/bin/env python3
"""Analyzer for web server access logs in Combined Log Format."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import re
import sys
from typing import Iterable, Optional

COMBINED_LOG_PATTERN = re.compile(
    r'^(?P<ip>\S+)\s+'
    r'(?P<ident>\S+)\s+'
    r'(?P<user>\S+)\s+'
    r'\[(?P<timestamp>[^\]]+)\]\s+'
    r'"(?P<request>[^"]*)"\s+'
    r'(?P<status>\d{3})\s+'
    r'(?P<size>\d+|-)'
    r'(?:\s+"(?P<referer>[^"]*)"\s+"(?P<user_agent>[^"]*)")?\s*$'
)


@dataclass(frozen=True)
class LogEntry:
    """Parsed representation of a single web server log line."""

    ip: str
    timestamp: datetime
    request: str
    status: int
    size: int
    referer: str = "-"
    user_agent: str = "-"


def parse_log_line(line: str) -> Optional[LogEntry]:
    """Parse a single Combined Log Format line.

    Returns LogEntry on success or None when the line is malformed.
    """
    if not line or not line.strip():
        return None

    match = COMBINED_LOG_PATTERN.match(line.strip())
    if not match:
        return None

    raw_ts = match.group("timestamp")
    try:
        parsed_ts = datetime.strptime(raw_ts, "%d/%b/%Y:%H:%M:%S %z")
    except ValueError:
        return None

    try:
        status_code = int(match.group("status"))
        size_val = 0 if match.group("size") == "-" else int(match.group("size"))
    except ValueError:
        return None

    return LogEntry(
        ip=match.group("ip"),
        timestamp=parsed_ts,
        request=match.group("request"),
        status=status_code,
        size=size_val,
        referer=match.group("referer") or "-",
        user_agent=match.group("user_agent") or "-",
    )


def status_class(status: int) -> str:
    """Map HTTP status code to its class bucket (2xx, 3xx, 4xx, 5xx, other)."""
    if 200 <= status <= 299:
        return "2xx"
    if 300 <= status <= 399:
        return "3xx"
    if 400 <= status <= 499:
        return "4xx"
    if 500 <= status <= 599:
        return "5xx"
    return "other"


def analyze_lines(lines: Iterable[str], top_n: int = 5) -> dict:
    """Analyze log lines and return aggregated metrics."""
    if top_n < 1:
        raise ValueError("top_n must be at least 1")

    ip_counts: Counter[str] = Counter()
    class_counts: Counter[str] = Counter({"2xx": 0, "3xx": 0, "4xx": 0, "5xx": 0, "other": 0})
    hour_counts: Counter[str] = Counter()
    total_lines = 0
    valid_lines = 0
    malformed_lines = 0

    for raw_line in lines:
        total_lines += 1
        entry = parse_log_line(raw_line)
        if entry is None:
            malformed_lines += 1
            continue

        valid_lines += 1
        ip_counts[entry.ip] += 1
        class_counts[status_class(entry.status)] += 1
        hour_key = f"{entry.timestamp.hour:02d}:00"
        hour_counts[hour_key] += 1

    top_ips = [
        {"ip": ip, "requests": count}
        for ip, count in ip_counts.most_common(top_n)
    ]

    max_hour_requests = max(hour_counts.values(), default=0)
    peak_hours = sorted(
        [
            {"hour": hour, "requests": count}
            for hour, count in hour_counts.items()
            if max_hour_requests > 0 and count == max_hour_requests
        ],
        key=lambda item: item["hour"],
    )

    return {
        "summary": {
            "total_lines": total_lines,
            "valid_requests": valid_lines,
            "malformed_lines": malformed_lines,
        },
        "top_ips": top_ips,
        "status_classes": dict(class_counts),
        "peak_hours": peak_hours,
    }


def format_text_report(report: dict, top_n: int) -> str:
    """Format analysis result as a human-readable text report."""
    summary = report["summary"]
    lines = [
        "=== Web Server Log Analysis Report ===",
        f"Total lines processed: {summary['total_lines']}",
        f"Valid requests: {summary['valid_requests']}",
        f"Malformed lines: {summary['malformed_lines']}",
        "",
        f"Top {top_n} IP addresses:",
    ]

    if report["top_ips"]:
        for idx, item in enumerate(report["top_ips"], start=1):
            lines.append(f"  {idx}. {item['ip']} - {item['requests']} requests")
    else:
        lines.append("  No valid IP entries found.")

    lines.extend(["", "Status code classes:"])
    for bucket in ("2xx", "3xx", "4xx", "5xx", "other"):
        lines.append(f"  {bucket}: {report['status_classes'].get(bucket, 0)}")

    lines.extend(["", "Peak load hours:"])
    if report["peak_hours"]:
        for peak in report["peak_hours"]:
            lines.append(f"  {peak['hour']} - {peak['requests']} requests")
    else:
        lines.append("  No peak hours detected.")

    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Analyze Combined Log Format access logs."
    )
    parser.add_argument(
        "-i", "--input",
        required=True,
        help="Path to input web server log file",
    )
    parser.add_argument(
        "-o", "--output",
        required=False,
        help="Path to output report file (defaults to stdout)",
    )
    parser.add_argument(
        "-f", "--format",
        choices=("text", "json"),
        default="text",
        help="Output report format: text or json (default: text)",
    )
    parser.add_argument(
        "-n", "--top",
        type=int,
        default=5,
        help="Number of top IP addresses to include (default: 5)",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point for CLI execution."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.top < 1:
        print("Error: --top must be greater than or equal to 1.", file=sys.stderr)
        return 2

    input_path = Path(args.input)
    if not input_path.is_file():
        print(f"Error: Input file not found: {input_path}", file=sys.stderr)
        return 2

    with input_path.open("r", encoding="utf-8", errors="replace") as handle:
        report = analyze_lines(handle, top_n=args.top)

    if args.format == "json":
        rendered = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    else:
        rendered = format_text_report(report, top_n=args.top)

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())