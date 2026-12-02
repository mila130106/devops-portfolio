import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent.parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

from log_analyzer import analyze_lines, parse_log_line


class TestLogLineParsing(unittest.TestCase):
    """Unit tests for single-line parsing and malformed input handling."""

    def test_parse_valid_combined_log_line(self) -> None:
        line = (
            '192.168.1.10 - frank [10/Oct/2026:14:22:05 +0200] '
            '"GET /api/items HTTP/1.1" 200 1024 '
            '"https://example.com/" "Mozilla/5.0"'
        )
        entry = parse_log_line(line)
        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertEqual(entry.ip, "192.168.1.10")
        self.assertEqual(entry.status, 200)
        self.assertEqual(entry.size, 1024)
        self.assertEqual(entry.timestamp.hour, 14)

    def test_parse_malformed_line_returns_none(self) -> None:
        broken_line = "not a valid apache or nginx combined log entry"
        self.assertIsNone(parse_log_line(broken_line))

    def test_analyze_lines_counts_malformed_and_aggregates_metrics(self) -> None:
        sample = [
            '10.0.0.1 - - [02/Dec/2026:09:15:00 +0200] "GET / HTTP/1.1" 200 512 "-" "curl/8.0"',
            '10.0.0.1 - - [02/Dec/2026:09:45:10 +0200] "POST /login HTTP/1.1" 401 128 "-" "curl/8.0"',
            '10.0.0.2 - - [02/Dec/2026:11:05:30 +0200] "GET /health HTTP/1.1" 503 64 "-" "Mozilla/5.0"',
            'CORRUPTED LINE WITHOUT TIMESTAMP OR STATUS',
        ]
        result = analyze_lines(sample, top_n=1)
        self.assertEqual(result["summary"]["total_lines"], 4)
        self.assertEqual(result["summary"]["valid_requests"], 3)
        self.assertEqual(result["summary"]["malformed_lines"], 1)
        self.assertEqual(result["top_ips"], [{"ip": "10.0.0.1", "requests": 2}])
        self.assertEqual(result["status_classes"]["2xx"], 1)
        self.assertEqual(result["status_classes"]["4xx"], 1)
        self.assertEqual(result["status_classes"]["5xx"], 1)
        self.assertEqual(result["peak_hours"], [{"hour": "09:00", "requests": 2}])


if __name__ == "__main__":
    unittest.main()