"""
Integrated Upload Pipeline
Connects all components: monitoring, compression, chunking, upload, and metrics
"""

import os
import time
import shutil
import zipfile
import tarfile
import logging
from typing import Optional, Dict, Callable
from pathlib import Path
import sys

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

from compression_engine import get_compression_engine, CompressionEngine
from chunked_uploader import ChunkedUploader
from performance_monitor import get_performance_monitor, PerformanceMonitor
from network_monitor import get_network_monitor, NetworkMonitor, NetworkStatus
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileCreatedEvent

try:
    import py7zr
    HAS_7Z = True
except ImportError:
    HAS_7Z = False

logger = logging.getLogger(__name__)


class UploadPipeline:
    """
    Integrated upload pipeline that automates:
    1. File monitoring
    2. Compression decision
    3. File compression
    4. Chunked upload with resume
    5. Performance tracking
    """
    
    def __init__(
        self,
        upload_url: str,
        watch_directories: list[str],
        chunk_size: int = 5 * 1024 * 1024,
        enable_monitoring: bool = True
    ):
        """
        Initialize upload pipeline
        
        Args:
            upload_url: Upload API endpoint
            watch_directories: Directories to monitor
            chunk_size: Chunk size for uploads
            enable_monitoring: Enable performance monitoring
        """
        self.upload_url = upload_url
        self.watch_directories = watch_directories
        self.chunk_size = chunk_size
        
        # Initialize components
        self.compression_engine = get_compression_engine()
        self.uploader = ChunkedUploader(upload_url, chunk_size)
        self.performance_monitor = get_performance_monitor()
        self.network_monitor = get_network_monitor()
        
        # Setup network callbacks
        self.network_monitor.on_disconnected = self._on_network_disconnected
        self.network_monitor.on_connected = self._on_network_connected
        
        # File system monitoring
        self.observers: list[Observer] = []
        
        # State
        self.running = False
        self.paused_uploads: Dict[str, str] = {}  # file_path -> session_id
        
        # Statistics
        self.stats = {
            'files_processed': 0,
            'files_compressed': 0,
            'files_uploaded': 0,
            'files_failed': 0,
            'total_bytes_processed': 0
        }
        
        # Start monitoring if enabled
        if enable_monitoring:
            self.performance_monitor.start_monitoring()
            self.network_monitor.start_monitoring()
    
    def _on_network_disconnected(self) -> None:
        """Handle network disconnection"""
        logger.warning("Network disconnected - pausing uploads")
        # Uploads will automatically pause due to network errors
        # Resume will be handled when network reconnects
    
    def _on_network_connected(self) -> None:
        """Handle network reconnection"""
        logger.info("Network reconnected - resuming uploads")
        self._resume_pending_uploads()
    
    def _resume_pending_uploads(self) -> None:
        """Resume all pending uploads, skipping stale sessions for missing files"""
        pending_sessions = self.uploader.list_pending_uploads()
        
        for session in pending_sessions:
            # --- FIX: Skip stale checkpoints where the source file no longer exists ---
            if not os.path.exists(session.file_path):
                logger.warning(
                    f"Skipping stale checkpoint for '{session.file_name}' "
                    f"(file no longer exists at: {session.file_path})"
                )
                # Clean up the stale checkpoint so it doesn't appear again
                self.uploader._delete_checkpoint(session.session_id)
                continue

            logger.info(f"Resuming upload: {session.file_name}")
            try:
                result = self.uploader.resume_upload(session.session_id)
                if result['success']:
                    logger.info(f"Successfully resumed: {session.file_name}")
                else:
                    logger.error(f"Failed to resume: {session.file_name}")
            except Exception as e:
                logger.error(f"Error resuming upload: {e}")
    
    def process_file(
        self,
        file_path: str,
        force_compress: bool = False,
        progress_callback: Optional[Callable] = None
    ) -> Dict:
        """
        Process a single file through the complete pipeline
        
        Args:
            file_path: Path to file to process
            force_compress: Force compression even if not recommended
            progress_callback: Upload progress callback
            
        Returns:
            Processing result dictionary
        """
        self.stats['files_processed'] += 1
        
        logger.info(f"Processing file: {file_path}")
        
        try:
            # Step 1: Analyze file and decide compression
            network_speed = self.network_monitor.measure_bandwidth()
            should_compress, compression_format, reasoning = \
                self.compression_engine.decide_compression(
                    file_path,
                    network_speed_mbps=network_speed,
                    force_compress=force_compress
                )
            
            logger.info(
                f"Compression decision: {'compress' if should_compress else 'skip'} "
                f"(format: {compression_format})"
            )
            
            upload_file_path = file_path
            original_size = os.path.getsize(file_path)
            compressed_size = original_size
            compression_time = 0
            
            # Step 2: Compress if recommended
            if should_compress and compression_format:
                logger.info(f"Compressing with {compression_format}...")
                
                compression_start = time.time()
                cpu_before = self.performance_monitor.get_cpu_usage()
                
                # --- FIX: Use built-in compression (no external helper needed) ---
                compressed_path = self._compress_file(file_path, compression_format)
                
                if compressed_path and os.path.exists(compressed_path):
                    compression_time = time.time() - compression_start
                    cpu_after = self.performance_monitor.get_cpu_usage()
                    compressed_size = os.path.getsize(compressed_path)
                    upload_file_path = compressed_path
                    
                    # Record compression metrics
                    self.performance_monitor.record_compression(
                        file_path=file_path,
                        original_size=original_size,
                        compressed_size=compressed_size,
                        compression_format=compression_format,
                        compression_time=compression_time,
                        cpu_usage=(cpu_before + cpu_after) / 2
                    )
                    
                    self.stats['files_compressed'] += 1
                    
                    logger.info(
                        f"Compressed: {original_size / 1024 / 1024:.2f} MB -> "
                        f"{compressed_size / 1024 / 1024:.2f} MB "
                        f"({compressed_size / original_size * 100:.1f}%) "
                        f"in {compression_time:.2f}s"
                    )
                else:
                    logger.warning("Compression failed, uploading original file.")
                    upload_file_path = file_path
            
            # Step 3: Wait for network if disconnected
            if not self.network_monitor.is_connected():
                logger.info("Waiting for network connection...")
                if not self.network_monitor.wait_for_connection(timeout=300):
                    raise Exception("Network connection timeout")
            
            # Step 4: Upload file with chunking
            logger.info(f"Uploading {upload_file_path}...")
            
            upload_start = time.time()
            
            result = self.uploader.upload_file(
                upload_file_path,
                progress_callback=progress_callback
            )
            
            upload_time = time.time() - upload_start
            
            if result['success']:
                # Record upload metrics
                self.performance_monitor.record_upload(
                    session_id=result['session_id'],
                    file_name=result['file_name'],
                    file_size=result['file_size'],
                    total_chunks=result['total_chunks'],
                    uploaded_chunks=result['total_chunks'],
                    upload_time=upload_time,
                    average_speed_mbps=result.get('average_speed_mbps', 0),
                    success=True
                )
                
                self.stats['files_uploaded'] += 1
                self.stats['total_bytes_processed'] += original_size
                
                logger.info(f"Upload completed: {result['file_name']}")
                
                # Cleanup compressed file if created
                if upload_file_path != file_path and os.path.exists(upload_file_path):
                    os.remove(upload_file_path)
                    logger.debug(f"Cleaned up compressed file: {upload_file_path}")
                
                return {
                    'success': True,
                    'file_path': file_path,
                    'compressed': should_compress,
                    'compression_format': compression_format,
                    'original_size': original_size,
                    'compressed_size': compressed_size,
                    'compression_ratio': compressed_size / original_size if should_compress else 1.0,
                    'compression_time': compression_time,
                    'upload_time': upload_time,
                    'total_time': compression_time + upload_time,
                    'session_id': result['session_id']
                }
            else:
                self.stats['files_failed'] += 1
                logger.error(f"Upload failed: {result.get('error', 'Unknown error')}")
                
                return {
                    'success': False,
                    'file_path': file_path,
                    'error': result.get('error', 'Unknown error')
                }
                
        except Exception as e:
            self.stats['files_failed'] += 1
            logger.error(f"Error processing file: {e}", exc_info=True)
            
            return {
                'success': False,
                'file_path': file_path,
                'error': str(e)
            }
    
    def _compress_file(self, file_path: str, fmt: str) -> Optional[str]:
        """
        Compress a file OR folder using built-in Python libraries.
        Returns path to the compressed archive, or None on failure.
        """
        is_dir = os.path.isdir(file_path)
        base_name = os.path.basename(file_path.rstrip('/\\'))

        try:
            if fmt in ('zip', '7z') or (fmt == '7z' and not HAS_7Z):
                # Use zip for both 'zip' and '7z' fallback
                if fmt == '7z' and HAS_7Z:
                    out_path = file_path + '.7z'
                    with py7zr.SevenZipFile(out_path, 'w') as sz:
                        if is_dir:
                            sz.writeall(file_path, base_name)
                        else:
                            sz.write(file_path, base_name)
                    return out_path
                else:
                    if fmt == '7z':
                        logger.warning("py7zr not installed, falling back to zip")
                    out_path = file_path + '.zip'
                    if is_dir:
                        # ── SPEED DECISION ──────────────────────────────────
                        # Use ZIP_STORED (no compression) for folder packaging.
                        # Reason: large folders almost always contain images,
                        # videos, existing zips etc. that are already compressed.
                        # ZIP_DEFLATED wastes hours of CPU with near-zero size
                        # savings. ZIP_STORED runs at disk speed (~200-500 MB/s)
                        # so 8GB takes ~30s instead of 30+ minutes.
                        # The chunked uploader then handles the transfer.
                        # ────────────────────────────────────────────────────
                        all_files = [
                            os.path.join(root, fname)
                            for root, _, files in os.walk(file_path)
                            for fname in files
                        ]
                        total_files = len(all_files)
                        log_every = max(1, total_files // 20)  # log ~every 5%
                        logger.info(
                            f"  🗜️  Packaging {total_files} files (no compression "
                            f"— runs at disk speed for large folders)..."
                        )
                        pkg_start = time.time()
                        with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_STORED) as zf:
                            for i, abs_path in enumerate(all_files):
                                arc_name = os.path.join(
                                    base_name,
                                    os.path.relpath(abs_path, file_path)
                                )
                                try:
                                    zf.write(abs_path, arc_name)
                                except (PermissionError, OSError) as e:
                                    logger.warning(f"  Skipping locked file: {abs_path} ({e})")
                                    continue
                                if (i + 1) % log_every == 0 or (i + 1) == total_files:
                                    pct = (i + 1) / total_files * 100
                                    elapsed = time.time() - pkg_start
                                    rate = (i + 1) / max(elapsed, 0.1)
                                    eta = (total_files - i - 1) / max(rate, 0.1)
                                    logger.info(
                                        f"  🗜️  Packaging: {i+1}/{total_files} files "
                                        f"({pct:.0f}%) "
                                        f"— {elapsed:.0f}s elapsed, ~{eta:.0f}s remaining"
                                    )
                    else:
                        with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                            zf.write(file_path, base_name)
                    return out_path

            elif fmt == 'tar.gz':
                out_path = file_path + '.tar.gz'
                with tarfile.open(out_path, 'w:gz') as tf:
                    tf.add(file_path, arcname=base_name)
                return out_path

            elif fmt == 'gz':
                if is_dir:
                    # gz doesn't support directories — fall back to tar.gz
                    return self._compress_file(file_path, 'tar.gz')
                import gzip
                out_path = file_path + '.gz'
                with open(file_path, 'rb') as f_in:
                    with gzip.open(out_path, 'wb') as f_out:
                        shutil.copyfileobj(f_in, f_out)
                return out_path

            else:
                logger.warning(f"Unknown compression format '{fmt}', using zip")
                return self._compress_file(file_path, 'zip')

        except Exception as e:
            logger.error(f"Compression error ({fmt}) for '{file_path}': {e}")
            return None

    def _wait_for_folder_ready(self, folder_path: str) -> bool:
        """
        Wait until ALL files inside a folder have finished being written.
        Polls the total byte-size of every file in the folder every 2 seconds.
        Only proceeds when the total size has been stable for 3 consecutive
        checks (~6 seconds of no change).

        NOTE: This is a LOCAL TESTING helper for copy-paste scenarios.
        In production (Dropbox/Drive style), files are always fully written
        before the sync engine picks them up — this wait is instant there.
        """
        folder_name = os.path.basename(folder_path)
        logger.info(f"⏳ Waiting for folder to finish copying: {folder_name}")
        logger.info("   (Local copy-paste detected. In real Dropbox/Drive env this is instant.)")

        last_total = -1
        stable_count = 0
        check_interval = 2   # seconds between checks
        max_wait = 30 * 60   # 30 minutes absolute maximum
        elapsed = 0

        while elapsed < max_wait:
            try:
                total_size = sum(
                    os.path.getsize(os.path.join(root, fname))
                    for root, _, files in os.walk(folder_path)
                    for fname in files
                    if os.path.exists(os.path.join(root, fname))
                )
                file_count = sum(len(files) for _, _, files in os.walk(folder_path))
            except OSError:
                time.sleep(check_interval)
                elapsed += check_interval
                continue

            size_mb = total_size / (1024 * 1024)

            if total_size == last_total and total_size > 0:
                stable_count += 1
                logger.info(
                    f"   📁 {folder_name}: {size_mb:.1f} MB / {file_count} files "
                    f"— stable ({stable_count}/3)..."
                )
                if stable_count >= 3:   # 6 seconds of no change = copy done
                    logger.info(f"✅ Folder ready: {folder_name} ({size_mb:.1f} MB, {file_count} files)")
                    return True
            else:
                stable_count = 0
                logger.info(
                    f"   📁 {folder_name}: {size_mb:.1f} MB / {file_count} files "
                    f"— still copying..."
                )

            last_total = total_size
            time.sleep(check_interval)
            elapsed += check_interval

        logger.warning(f"Folder did not stabilize within 30 minutes: {folder_path}")
        return False

    def _wait_for_file_ready(self, file_path: str, timeout: int = None) -> bool:
        """
        Wait until a file is fully written AND the OS has released its lock.

        Two-phase check:
          1. Poll file size every 0.5s until it stops growing.
          2. Try to open the file exclusively — confirms Windows has released
             the write lock (Explorer holds it until copy finishes).

        Timeout scales automatically: 30s base + 60s per GB.
        In Dropbox/Drive production env files are pre-written so this is instant.
        """
        # Dynamic timeout: 30s base + 60s per GB
        if timeout is None:
            try:
                size_gb = os.path.getsize(file_path) / (1024 ** 3)
            except OSError:
                size_gb = 0
            timeout = max(30, int(size_gb * 60) + 30)

        stable_count = 0
        last_size = -1
        deadline = time.time() + timeout

        # Phase 1: wait for file size to stop growing
        while time.time() < deadline:
            try:
                current_size = os.path.getsize(file_path)
            except OSError:
                time.sleep(0.5)
                continue

            if current_size == last_size and current_size > 0:
                stable_count += 1
                if stable_count >= 4:   # stable for 2 seconds
                    break
            else:
                stable_count = 0
                # Dynamically extend deadline for large growing files
                size_gb = current_size / (1024 ** 3)
                new_deadline = time.time() + max(30, int(size_gb * 60) + 30)
                if new_deadline > deadline:
                    deadline = new_deadline

            last_size = current_size
            time.sleep(0.5)
        else:
            logger.warning(f"File size did not stabilize in time: {file_path}")
            return False

        # Phase 2: confirm Windows has released its write lock
        for _ in range(10):
            try:
                with open(file_path, 'rb+'):
                    pass
                return True     # lock released — file is ready
            except (PermissionError, OSError):
                time.sleep(1)

        logger.warning(f"File still locked by OS after size stabilized: {file_path}")
        return False

    def process_folder(self, folder_path: str) -> Dict:
        """
        Process a folder: zip it entirely, then upload the archive.
        """
        self.stats['files_processed'] += 1
        folder_name = os.path.basename(folder_path.rstrip('/\\'))
        logger.info(f"📁 Folder detected: {folder_name} — zipping before upload...")

        try:
            # Always zip folders (regardless of compression engine decision)
            logger.info(f"  ⏳ Starting compression of {folder_name}...")
            compression_start = time.time()
            compressed_path = self._compress_file(folder_path, 'zip')
            compression_time = time.time() - compression_start

            if not compressed_path or not os.path.exists(compressed_path):
                raise Exception("Folder compression failed")

            original_size = sum(
                os.path.getsize(os.path.join(r, f))
                for r, _, files in os.walk(folder_path)
                for f in files
            )
            compressed_size = os.path.getsize(compressed_path)

            logger.info(
                f"Folder zipped: {original_size / 1024 / 1024:.2f} MB -> "
                f"{compressed_size / 1024 / 1024:.2f} MB "
                f"({compressed_size / max(original_size, 1) * 100:.1f}%) "
                f"in {compression_time:.2f}s"
            )

            # Upload the zip
            upload_start = time.time()
            result = self.uploader.upload_file(compressed_path)
            upload_time = time.time() - upload_start

            # Cleanup the temporary zip
            if os.path.exists(compressed_path):
                os.remove(compressed_path)

            if result['success']:
                self.stats['files_uploaded'] += 1
                self.stats['files_compressed'] += 1
                self.stats['total_bytes_processed'] += original_size
                logger.info(f"✅ Folder upload complete: {folder_name}")
            else:
                self.stats['files_failed'] += 1
                logger.error(f"❌ Folder upload failed: {result.get('error')}")

            return result

        except Exception as e:
            self.stats['files_failed'] += 1
            logger.error(f"Error processing folder '{folder_name}': {e}", exc_info=True)
            return {'success': False, 'error': str(e)}

    def start_watching(self) -> None:
        """Start watching directories for new files and folders"""
        if self.running:
            logger.warning("Pipeline already running")
            return

        self.running = True
        # Track already-seen paths to avoid double-processing
        seen_paths: set = set()

        pipeline_ref = self  # capture for inner class

        class FileHandler(FileSystemEventHandler):

            def _handle(self, path: str) -> None:
                """Central handler for any new file or folder path."""
                path = os.path.abspath(path)

                # Skip temp/system files
                name = os.path.basename(path)
                if name.startswith('.') or name.endswith('.tmp') or name.endswith('.part'):
                    return

                # Deduplicate — watchdog can fire multiple events for one paste
                if path in seen_paths:
                    return
                seen_paths.add(path)

                if os.path.isdir(path):
                    logger.info(f"📁 New folder detected: {path}")
                    # Wait for ALL files inside the folder to finish copying
                    # (handles large local copy-paste; instant in real env)
                    if pipeline_ref._wait_for_folder_ready(path):
                        pipeline_ref.process_folder(path)
                    else:
                        logger.error(f"Folder copy timed out, skipping: {path}")
                        seen_paths.discard(path)
                elif os.path.isfile(path):
                    if not pipeline_ref._wait_for_file_ready(path):
                        logger.warning(f"Skipping unstable file: {path}")
                        seen_paths.discard(path)
                        return
                    logger.info(f"📄 New file detected: {path}")
                    pipeline_ref.process_file(path)
                else:
                    logger.debug(f"Path no longer exists (skipping): {path}")

            def on_created(self, event):
                self._handle(event.src_path)

            def on_moved(self, event):
                # Windows paste fires as a move from a temp location
                self._handle(event.dest_path)

        handler = FileHandler()

        for directory in self.watch_directories:
            directory = os.path.abspath(directory)
            if not os.path.exists(directory):
                os.makedirs(directory, exist_ok=True)
                logger.info(f"Created watch directory: {directory}")

            observer = Observer()
            # recursive=False so we only react to TOP-LEVEL drops, not every
            # sub-file inside a pasted folder triggering individual events
            observer.schedule(handler, directory, recursive=False)
            observer.start()
            self.observers.append(observer)

            logger.info(f"👀 Watching: {directory}")
            logger.info(f"   → Drop files OR folders here to upload them automatically.")

        logger.info("✅ Upload pipeline started — ready for files and folders!")
    
    def stop_watching(self) -> None:
        """Stop watching directories"""
        self.running = False
        
        for observer in self.observers:
            observer.stop()
            observer.join()
        
        self.observers.clear()
        
        logger.info("Upload pipeline stopped")
    
    def get_statistics(self) -> Dict:
        """Get comprehensive pipeline statistics"""
        return {
            'pipeline': self.stats,
            'compression': self.compression_engine.get_statistics(),
            'upload': self.uploader.get_statistics(),
            'performance': self.performance_monitor.get_statistics(),
            'network': self.network_monitor.get_statistics()
        }
    
    def export_report(self, output_file: str) -> None:
        """Export comprehensive report"""
        import json
        
        report = {
            'timestamp': time.time(),
            'statistics': self.get_statistics()
        }
        
        with open(output_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        logger.info(f"Report exported to {output_file}")


def main():
    """Example usage"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Configuration — use absolute path so it always resolves correctly
    UPLOAD_URL = "http://localhost:8000/api/upload"
    SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    WATCH_DIRS = [os.path.join(SCRIPT_DIR, "watch_folder")]
    
    # Create watch directory if it doesn't exist
    os.makedirs(WATCH_DIRS[0], exist_ok=True)
    logger.info(f"Watch folder: {WATCH_DIRS[0]}")
    
    # Initialize pipeline
    pipeline = UploadPipeline(
        upload_url=UPLOAD_URL,
        watch_directories=WATCH_DIRS,
        enable_monitoring=True
    )
    
    # Start watching
    pipeline.start_watching()
    
    try:
        logger.info("Pipeline running. Press Ctrl+C to stop.")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Stopping pipeline...")
        pipeline.stop_watching()
        pipeline.export_report("pipeline_report.json")


if __name__ == "__main__":
    main()
