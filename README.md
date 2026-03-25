# Network Load Tester Dashboard

A professional GUI tool for load-testing **your own** web servers and APIs.

> **Disclaimer:** Only use this tool on infrastructure you own or have explicit written permission to test. Unauthorized load testing is illegal.

## Features

- **Dark-themed GUI** with real-time live dashboard
- **Configurable parameters:** concurrent threads, requests/sec, duration, timeout
- **HTTP methods:** GET, POST, PUT, DELETE, PATCH, HEAD, OPTIONS
- **Custom headers & request body** (JSON)
- **Load profiles:** Light, Medium, Heavy, Spike, Soak, or Custom
- **Live charts:** latency over time, requests/sec bar chart
- **Metrics:** total requests, avg latency, P95 latency, success rate, error count
- **Status code breakdown** pie chart
- **Response log** with per-request detail
- **Test history** table across runs
- **Export** results to JSON or CSV

## Quick Start

### Run from source

```bash
pip install -r requirements.txt
python load_tester.py
```

### Build standalone executable

```bash
pip install -r requirements.txt
python build.py
```

The executable will be in the `dist/` folder.

## Usage

1. Enter a target URL (e.g. `http://localhost:8080/api/health`)
2. Select HTTP method and load profile (or set custom parameters)
3. Optionally add headers (JSON) and a request body
4. Click **Start Test**
5. Watch live metrics, charts, and response log
6. Click **Stop** to end early
7. View status code breakdown, history, and export results

## Parameters

| Parameter | Range | Description |
|-----------|-------|-------------|
| Concurrent Threads | 1-500 | Simulated concurrent users |
| Requests/sec | 1-5000 | Target request rate |
| Duration | 1-600s | How long the test runs |
| Timeout | float | Per-request timeout in seconds |

## Requirements

- Python 3.8+
- `requests`
- `matplotlib`
- `tkinter` (included with most Python installations)
