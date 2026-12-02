"""Internal GO-gated worker for Batch; not a standalone experiment launcher."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

if __name__ == '__main__':
    from backend.app.batch_supervision import worker_main
    if len(sys.argv)!=2:
        raise SystemExit('One supervisor descriptor path is required')
    worker_main(sys.argv[1])
