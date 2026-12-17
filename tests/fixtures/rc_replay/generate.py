"""Regenerate the offline reviews and real Qt previews, in dependency order."""
from pathlib import Path
import subprocess
import sys


if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    for stage in range(1, 7):
        subprocess.run(
            [sys.executable, '-B', '-X', 'utf8', str(here / f'k{stage}_replay.py')],
            cwd=here.parents[2], check=True,
        )
