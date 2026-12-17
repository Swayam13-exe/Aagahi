"""Download raw data into data/raw. Safe to re-run: cached files are skipped."""

import argparse
from datetime import date

from aagahi.data.download import download_all

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--end", type=date.fromisoformat, help="last date to request (default: yesterday)")
download_all(parser.parse_args().end)
