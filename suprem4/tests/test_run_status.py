#!/usr/bin/env python3
"""A finished run's status from its log: a Genius step that diverged and was recovered is not a failure."""
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
os.environ['XDG_CONFIG_HOME'] = tempfile.mkdtemp()   # before tcad_paths is imported
sys.path[:0] = [str(ROOT / 'workbench')]
import runner  # noqa: E402

FINISHED = 'Genius finished. Simulation time is 24 min 53.932 second. Memory usage 338 MB. Good bye.\n'
RECOVERED = ('DC Scan: V(base) = 7.400000e-01 V\n'
             '------> nonlinear solver DIVERGED_MAX_IT, do recovery...\n'
             'DC Scan: V(base) = 7.300000e-01 V\n'
             '      CONVERGED_SNORM_RELATIVE, total linear iteration 9\n' + FINISHED)
FAILED = ('      DIVERGED_MAX_IT, total linear iteration 80\n'
          'ERROR: SOLVE failed; the remaining cards are skipped.\n' + FINISHED)
GAVE_UP = '------> Too many failed steps, give up tring.\n' + FINISHED
SUPREM = 'etch oxide isotropic thick=0.03\nERROR: isotropic etch failed or needs the geometry core\n'


def main():
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / 'run.log'
        for text, failed in ((RECOVERED, False), (FINISHED, False), (FAILED, True), (GAVE_UP, True),
                             (SUPREM, True)):
            log.write_text(text)
            assert runner.has_failure(log) is failed, text
    print('PASS run status: recovered Genius divergence completes; SOLVE failed, give up and ERROR fail')


if __name__ == '__main__':
    main()
