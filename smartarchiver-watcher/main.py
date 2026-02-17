
import argparse
import os
import sys
import threading
import time
import logging
from typing import Optional, List

try:
    from .monitor import DirectoryMonitor  # type: ignore
    from .extractor import extract_archive  # type: ignore
except Exception:  # When running as a standalone script (not a package)
    import os as _os
    import sys as _sys
    _sys.path.append(_os.path.dirname(__file__))
    from monitor import DirectoryMonitor  # type: ignore
    from extractor import extract_archive  # type: ignore


def setup_logging(log_file: Optional[str] = None) -> None:
    """Setup logging configuration."""
    log_format = '%(asctime)s - %(levelname)s - %(message)s'
    
    if log_file:
        logging.basicConfig(
            level=logging.INFO,
            format=log_format,
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler(sys.stdout)
            ]
        )
    else:
        logging.basicConfig(level=logging.INFO, format=log_format)


def wait_for_file_ready(file_path: str, timeout_seconds: int = 60, stable_checks: int = 3, check_interval: float = 0.5) -> bool:
    """Wait until file size stops changing for a few checks or until timeout."""
    end_time = time.time() + timeout_seconds
    last_size = -1
    stable_count = 0

    while time.time() < end_time:
        try:
            current_size = os.path.getsize(file_path)
        except OSError:
            time.sleep(check_interval)
            continue

        if current_size == last_size and current_size > 0:
            stable_count += 1
            if stable_count >= stable_checks:
                return True
        else:
            stable_count = 0
            last_size = current_size
        time.sleep(check_interval)

    return False


def handle_new_file(file_path: str, output_dir: Optional[str] = None) -> None:
    """Handle any new file by checking if it's an archive and extracting it."""
    try:
        from .extractor import detect_archive_format
    except Exception:
        import os as _os
        import sys as _sys
        _sys.path.append(_os.path.dirname(__file__))
        from extractor import detect_archive_format
    
    fmt = detect_archive_format(file_path)
    if not fmt:
        logging.debug(f"Ignoring non-archive file: {file_path}")
        return

    if not wait_for_file_ready(file_path):
        logging.warning(f"File did not become ready in time, skipping: {file_path}")
        return
    
    archive_name = os.path.basename(file_path)
    base_name, _ = os.path.splitext(archive_name)
    # Handle compound extensions like .tar.gz
    if archive_name.lower().endswith('.tar.gz'):
        base_name = archive_name[:-len('.tar.gz')]
    elif archive_name.lower().endswith('.tar.bz2'):
        base_name = archive_name[:-len('.tar.bz2')]
    elif archive_name.lower().endswith('.tar.xz'):
        base_name = archive_name[:-len('.tar.xz')]

    # Determine output directory (extract beside the archive unless overridden)
    if output_dir:
        extract_to = os.path.join(output_dir, base_name)
    else:
        extract_to = os.path.join(os.path.dirname(file_path), base_name)
    
    os.makedirs(extract_to, exist_ok=True)
    
    try:
        extracted = extract_archive(file_path, extract_to)
        logging.info(f"Extracted {archive_name} -> {extract_to} ({len(extracted)} items)")
    except Exception as exc:
        logging.error(f"Failed to extract {archive_name}: {exc}")


def get_fixed_drive_roots() -> List[str]:
    """Return a list of existing drive roots on Windows, e.g., ['C:\\', 'D:\\']."""
    roots: List[str] = []
    for letter in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
        root = f"{letter}:\\"
        if os.path.isdir(root):
            roots.append(root)
    return roots


def main() -> None:
    parser = argparse.ArgumentParser(description="Watch directories for new archive files and extract them automatically.")
    parser.add_argument("directory", nargs="?", help="Directory to watch (optional if --all-fixed-drives)")
    parser.add_argument("--output", "-o", help="Directory to extract into (defaults next to archive)")
    parser.add_argument("--recursive", "-r", action="store_true", help="Watch directories recursively")
    parser.add_argument("--log-file", "-l", help="Log file path (optional)")
    parser.add_argument("--daemon", "-d", action="store_true", help="Run as background daemon")
    parser.add_argument("--all-fixed-drives", action="store_true", help="Watch all available drive roots (Windows)")
    args = parser.parse_args()

    # Setup logging
    setup_logging(args.log_file)

    # Resolve watch paths
    watch_paths: List[str] = []
    if args.all_fixed_drives:
        watch_paths.extend(get_fixed_drive_roots())
    if args.directory:
        watch_paths.append(os.path.abspath(args.directory))

    # Validate watch paths
    if not watch_paths:
        print("You must specify a directory or use --all-fixed-drives", file=sys.stderr)
        sys.exit(1)

    for p in list(watch_paths):
        if not os.path.isdir(p):
            logging.warning(f"Skipping non-directory path: {p}")
            watch_paths.remove(p)

    if not watch_paths:
        print("No valid directories to watch.", file=sys.stderr)
        sys.exit(1)

    stop_event = threading.Event()

    def on_created(path: str) -> None:
        if os.path.isfile(path):  # Only process files, not directories
            handle_new_file(path, args.output)

    # Start monitors for each path
    monitors: List[DirectoryMonitor] = []
    try:
        for path in watch_paths:
            monitor = DirectoryMonitor(path, on_created=on_created, recursive=args.recursive)
            monitor.start()
            monitors.append(monitor)
            logging.info(f"Watching {path}")

        if args.daemon:
            logging.info("Running as background daemon. Use Ctrl+C to stop.")
            while True:
                time.sleep(1)
        else:
            print("Press Ctrl+C to stop.")
            stop_event.wait()

    except KeyboardInterrupt:
        logging.info("Stopping monitors...")
    finally:
        for m in monitors:
            try:
                m.stop()
            except Exception:
                pass
        logging.info("All monitors stopped")


if __name__ == "__main__":
    main()

