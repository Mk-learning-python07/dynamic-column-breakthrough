"""Used by run_all_windows.bat: copy stdin to the screen as it arrives and to the log file given as argv[1];
with --summary LOG, print the last result lines of a finished log instead."""
import re
import sys

if sys.argv[1] == '--summary':
    pat = re.compile(r'checks passed|\[FAIL\]|: PASS|: FAIL| passed \(|PASS \(|FAIL \(')
    lines = [l.rstrip('\n') for l in open(sys.argv[2], encoding='utf-8', errors='replace') if pat.search(l)]
    print('\n'.join(lines[-4:]) if lines else '(no result line found - see the log)')
else:
    with open(sys.argv[1], 'w', encoding='utf-8') as fh:
        for line in sys.stdin:
            sys.stdout.write(line)
            sys.stdout.flush()
            fh.write(line)
            fh.flush()
