"""Run one plot in a child process and report its result to LibreOffice."""

from pathlib import Path
import subprocess
import sys


def render(script: Path, status: Path, output: Path, *, timeout: float = 120) -> bool:
    # Never accept an earlier run's files, even if this runner is called directly.
    status.unlink(missing_ok=True)
    output.unlink(missing_ok=True)
    log = status.with_suffix('.log')
    try:
        with log.open('wb') as stream:
            result = subprocess.run(
                [sys.executable, '-E', '-s', str(script)],
                stdout=stream, stderr=subprocess.STDOUT, timeout=timeout,
            )
        if result.returncode:
            detail = log.read_text(encoding='utf-8', errors='replace')[-16000:]
            raise RuntimeError(f'Python exited with code {result.returncode}.\n{detail}')
        if not output.is_file() or output.stat().st_size == 0:
            raise RuntimeError('Python did not create a nonempty output image.')
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        status.write_text(str(error), encoding='utf-8')
        return False
    status.write_text('SUCCESS', encoding='utf-8')
    return True


if __name__ == '__main__':
    raise SystemExit(0 if render(*(Path(arg) for arg in sys.argv[1:])) else 1)
