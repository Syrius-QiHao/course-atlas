"""Compatibility entry point; central registry/shared sources own generated outputs."""
from pathlib import Path
import argparse,subprocess,sys
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--check',action='store_true',help='Only detect generated-file drift')
parser.add_argument('--report')
args=parser.parse_args()
command=[sys.executable,str(Path(__file__).with_name('platform.py')),'registry-build']
if not args.check:command.append('--write')
if args.report:command+=['--report',args.report]
raise SystemExit(subprocess.run(command).returncode)
