"""
Failure-Resilient Chunk Upload Mechanism
Handles file segmentation, checkpointing, and resume capability
Supports parallel chunk uploads for maximum throughput.
"""

import os
import hashlib
import json
import time
import uuid
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional, Dict, List, Callable
from pathlib import Path
from dataclasses import dataclass, asdict
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


@dataclass
class UploadSession:
    """Upload session metadata"""
    session_id: str
    file_path: str
    file_name: str
    file_size: int
    total_chunks: int
    chunk_size: int
    uploaded_chunks: List[int]
    failed_chunks: List[int]
    checksums: Dict[str, str]
    created_at: float
    updated_at: float
    status: str  # 'pending', 'in_progress', 'completed', 'failed'
    upload_url: str
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'UploadSession':
        """Create from dictionary"""
        return cls(**data)


class ChunkedUploader:
    """Handles chunked file uploads with resume capability and parallel workers"""

    DEFAULT_CHUNK_SIZE = 10 * 1024 * 1024  # 10 MB — larger chunks = fewer round-trips
    MAX_RETRIES = 3
    RETRY_DELAY = 1  # seconds
    CHECKPOINT_DIR = ".upload_checkpoints"
    PARALLEL_WORKERS = 8  # number of concurrent chunk uploads
    
    def __init__(
        self,
        upload_url: str,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        checkpoint_dir: Optional[str] = None,
        parallel_workers: int = PARALLEL_WORKERS
    ):
        """
        Initialize chunked uploader

        Args:
            upload_url: Base URL for upload API
            chunk_size: Size of each chunk in bytes (default 10MB)
            checkpoint_dir: Directory to store checkpoint files
            parallel_workers: Number of concurrent chunk upload threads
        """
        self.upload_url = upload_url
        self.chunk_size = chunk_size
        self.checkpoint_dir = checkpoint_dir or self.CHECKPOINT_DIR
        self.parallel_workers = parallel_workers

        # Create checkpoint directory
        os.makedirs(self.checkpoint_dir, exist_ok=True)

        # Each worker thread gets its own HTTP session for true parallelism
        self._thread_local = threading.local()

        # Lock for thread-safe session/stats updates
        self._lock = threading.Lock()

        # Main session (used for non-chunk requests like /start, /finalize)
        self.session = self._create_session()

        # Statistics
        self.stats = {
            'total_uploads': 0,
            'successful_uploads': 0,
            'failed_uploads': 0,
            'resumed_uploads': 0,
            'total_bytes_uploaded': 0,
            'total_chunks_uploaded': 0,
            'network_errors': 0
        }
    
    def _create_session(self) -> requests.Session:
        """Create HTTP session with retry logic and connection pooling"""
        session = requests.Session()

        retry_strategy = Retry(
            total=self.MAX_RETRIES,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET", "POST", "PUT", "DELETE"]
        )

        # Increase pool size to match parallel workers
        adapter = HTTPAdapter(
            max_retries=retry_strategy,
            pool_connections=self.PARALLEL_WORKERS,
            pool_maxsize=self.PARALLEL_WORKERS * 2
        )
        session.mount("http://", adapter)
        session.mount("https://", adapter)

        return session

    def _get_worker_session(self) -> requests.Session:
        """Get or create a per-thread HTTP session (avoids sharing connections)"""
        if not hasattr(self._thread_local, 'session'):
            self._thread_local.session = self._create_session()
        return self._thread_local.session
    
    def _calculate_file_hash(self, file_path: str) -> str:
        """Calculate MD5 hash of entire file"""
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()
    
    def _calculate_chunk_hash(self, chunk_data: bytes) -> str:
        """Calculate MD5 hash of chunk"""
        return hashlib.md5(chunk_data).hexdigest()
    
    def _get_checkpoint_path(self, session_id: str) -> str:
        """Get checkpoint file path for session"""
        return os.path.join(self.checkpoint_dir, f"{session_id}.json")
    
    def _save_checkpoint(self, session: UploadSession) -> None:
        """Save upload session checkpoint"""
        session.updated_at = time.time()
        checkpoint_path = self._get_checkpoint_path(session.session_id)
        
        with open(checkpoint_path, 'w') as f:
            json.dump(session.to_dict(), f, indent=2)
        
        logger.debug(f"Checkpoint saved: {checkpoint_path}")
    
    def _load_checkpoint(self, session_id: str) -> Optional[UploadSession]:
        """Load upload session from checkpoint"""
        checkpoint_path = self._get_checkpoint_path(session_id)
        
        if not os.path.exists(checkpoint_path):
            return None
        
        try:
            with open(checkpoint_path, 'r') as f:
                data = json.load(f)
            return UploadSession.from_dict(data)
        except Exception as e:
            logger.error(f"Failed to load checkpoint: {e}")
            return None
    
    def _delete_checkpoint(self, session_id: str) -> None:
        """Delete checkpoint file"""
        checkpoint_path = self._get_checkpoint_path(session_id)
        if os.path.exists(checkpoint_path):
            os.remove(checkpoint_path)
            logger.debug(f"Checkpoint deleted: {checkpoint_path}")
    
    def create_session(self, file_path: str) -> UploadSession:
        """
        Create new upload session
        
        Args:
            file_path: Path to file to upload
            
        Returns:
            UploadSession object
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")
        
        file_size = os.path.getsize(file_path)
        total_chunks = (file_size + self.chunk_size - 1) // self.chunk_size
        
        session = UploadSession(
            session_id=str(uuid.uuid4()),
            file_path=file_path,
            file_name=os.path.basename(file_path),
            file_size=file_size,
            total_chunks=total_chunks,
            chunk_size=self.chunk_size,
            uploaded_chunks=[],
            failed_chunks=[],
            checksums={},
            created_at=time.time(),
            updated_at=time.time(),
            status='pending',
            upload_url=self.upload_url
        )
        
        self._save_checkpoint(session)
        logger.info(f"Created upload session: {session.session_id}")
        
        return session
    
    def upload_chunk(
        self,
        session: UploadSession,
        chunk_index: int,
        chunk_data: bytes
    ) -> bool:
        """
        Upload a single chunk
        
        Args:
            session: Upload session
            chunk_index: Index of chunk
            chunk_data: Chunk data bytes
            
        Returns:
            True if successful, False otherwise
        """
        chunk_hash = self._calculate_chunk_hash(chunk_data)
        
        # Prepare upload request
        url = f"{self.upload_url}/chunk"
        
        files = {
            'chunk': (f'chunk_{chunk_index}', chunk_data)
        }
        
        data = {
            'session_id': session.session_id,
            'chunk_index': chunk_index,
            'total_chunks': session.total_chunks,
            'chunk_hash': chunk_hash,
            'file_name': session.file_name
        }
        
        # Upload with retries
        for attempt in range(self.MAX_RETRIES):
            try:
                response = self.session.post(
                    url,
                    files=files,
                    data=data,
                    timeout=60
                )
                
                if response.status_code == 200:
                    # Store checksum
                    session.checksums[str(chunk_index)] = chunk_hash
                    
                    # Update uploaded chunks
                    if chunk_index not in session.uploaded_chunks:
                        session.uploaded_chunks.append(chunk_index)
                    
                    # Remove from failed chunks if present
                    if chunk_index in session.failed_chunks:
                        session.failed_chunks.remove(chunk_index)
                    
                    self.stats['total_chunks_uploaded'] += 1
                    self.stats['total_bytes_uploaded'] += len(chunk_data)
                    
                    logger.info(
                        f"Chunk {chunk_index + 1}/{session.total_chunks} uploaded "
                        f"({len(chunk_data)} bytes)"
                    )
                    
                    return True
                else:
                    logger.warning(
                        f"Chunk upload failed (attempt {attempt + 1}): "
                        f"HTTP {response.status_code}"
                    )
                    
            except requests.exceptions.RequestException as e:
                self.stats['network_errors'] += 1
                logger.warning(
                    f"Network error uploading chunk (attempt {attempt + 1}): {e}"
                )
            
            # Wait before retry
            if attempt < self.MAX_RETRIES - 1:
                time.sleep(self.RETRY_DELAY * (2 ** attempt))  # Exponential backoff
        
        # All retries failed
        if chunk_index not in session.failed_chunks:
            session.failed_chunks.append(chunk_index)
        
        return False
    
    def _register_session_on_server(self, session: 'UploadSession') -> bool:
        """
        Register the upload session with the API server by calling /start.
        This must happen before any chunks are sent, otherwise the server
        returns 404 because it has no record of the session.
        """
        url = f"{self.upload_url}/start"
        payload = {
            "file_name": session.file_name,
            "file_size": session.file_size,
            "total_chunks": session.total_chunks,
            "chunk_size": session.chunk_size,
        }
        try:
            response = self.session.post(url, json=payload, timeout=30)
            if response.status_code == 200:
                # The server creates its own session_id; we override ours to match
                server_session_id = response.json().get("session_id")
                if server_session_id:
                    # Remove old checkpoint, update session_id to server's value
                    self._delete_checkpoint(session.session_id)
                    session.session_id = server_session_id
                    self._save_checkpoint(session)
                logger.info(f"Session registered on server: {session.session_id}")
                return True
            else:
                logger.error(
                    f"Failed to register session on server: HTTP {response.status_code} "
                    f"— {response.text}"
                )
                return False
        except Exception as e:
            logger.error(f"Could not reach upload server to register session: {e}")
            return False

    def upload_file(
        self,
        file_path: str,
        progress_callback: Optional[Callable[[int, int, int], None]] = None,
        resume_session_id: Optional[str] = None
    ) -> Dict:
        """
        Upload file with chunking and resume capability

        Args:
            file_path: Path to file to upload
            progress_callback: Callback function(uploaded_chunks, total_chunks, bytes_uploaded)
            resume_session_id: Session ID to resume (if any)

        Returns:
            Upload result dictionary
        """
        self.stats['total_uploads'] += 1

        # Try to resume existing session
        if resume_session_id:
            session = self._load_checkpoint(resume_session_id)
            if session:
                logger.info(f"Resuming upload session: {resume_session_id}")
                self.stats['resumed_uploads'] += 1
            else:
                logger.warning(f"Could not resume session {resume_session_id}, creating new")
                session = self.create_session(file_path)
        else:
            session = self.create_session(file_path)

        # ── KEY FIX: register session on the server BEFORE sending any chunks ──
        # Without this the server returns HTTP 404 for every chunk because it
        # has no record of the session.
        if not self._register_session_on_server(session):
            self.stats['failed_uploads'] += 1
            return {
                'success': False,
                'session_id': session.session_id,
                'error': 'Could not register upload session with server. '
                         'Is the API server running on http://localhost:8000?'
            }

        session.status = 'in_progress'
        self._save_checkpoint(session)

        start_time = time.time()

        # Determine which chunks still need uploading
        pending_chunks = [
            i for i in range(session.total_chunks)
            if i not in session.uploaded_chunks
        ]

        if not pending_chunks:
            logger.info("All chunks already uploaded, finalizing...")
        else:
            logger.info(
                f"⚡ Uploading {len(pending_chunks)}/{session.total_chunks} chunks "
                f"with {self.parallel_workers} parallel workers "
                f"(chunk size: {session.chunk_size // (1024*1024)}MB)..."
            )

        failed_chunks: List[int] = []

        def upload_one_chunk(chunk_index: int) -> bool:
            """
            Worker function: reads chunk from disk and uploads it.
            Each thread uses its own HTTP session.
            """
            worker_session = self._get_worker_session()
            try:
                # Read the chunk — each thread opens the file independently
                with open(file_path, 'rb') as f:
                    f.seek(chunk_index * session.chunk_size)
                    chunk_data = f.read(session.chunk_size)

                chunk_hash = self._calculate_chunk_hash(chunk_data)
                url = f"{self.upload_url}/chunk"

                files = {'chunk': (f'chunk_{chunk_index}', chunk_data)}
                data = {
                    'session_id': session.session_id,
                    'chunk_index': chunk_index,
                    'total_chunks': session.total_chunks,
                    'chunk_hash': chunk_hash,
                    'file_name': session.file_name
                }

                for attempt in range(self.MAX_RETRIES):
                    try:
                        resp = worker_session.post(url, files=files, data=data, timeout=120)
                        if resp.status_code == 200:
                            with self._lock:
                                session.checksums[str(chunk_index)] = chunk_hash
                                if chunk_index not in session.uploaded_chunks:
                                    session.uploaded_chunks.append(chunk_index)
                                self.stats['total_chunks_uploaded'] += 1
                                self.stats['total_bytes_uploaded'] += len(chunk_data)
                                done = len(session.uploaded_chunks)
                                total = session.total_chunks
                                pct = done / total * 100
                            logger.info(
                                f"Chunk {chunk_index + 1}/{total} ✓  "
                                f"[{pct:.1f}%]  ({len(chunk_data) // 1024}KB)"
                            )
                            if progress_callback:
                                progress_callback(done, total,
                                                  self.stats['total_bytes_uploaded'])
                            return True
                        else:
                            logger.warning(
                                f"Chunk {chunk_index} attempt {attempt+1} failed: "
                                f"HTTP {resp.status_code}"
                            )
                    except requests.exceptions.RequestException as e:
                        with self._lock:
                            self.stats['network_errors'] += 1
                        logger.warning(f"Chunk {chunk_index} network error (attempt {attempt+1}): {e}")

                    if attempt < self.MAX_RETRIES - 1:
                        time.sleep(self.RETRY_DELAY * (2 ** attempt))

                return False  # all retries exhausted

            except Exception as e:
                logger.error(f"Chunk {chunk_index} worker error: {e}")
                return False

        # ── PARALLEL UPLOAD ──────────────────────────────────────────────────
        try:
            with ThreadPoolExecutor(max_workers=self.parallel_workers) as executor:
                future_to_chunk = {
                    executor.submit(upload_one_chunk, idx): idx
                    for idx in pending_chunks
                }

                for future in as_completed(future_to_chunk):
                    chunk_idx = future_to_chunk[future]
                    try:
                        success = future.result()
                        if not success:
                            failed_chunks.append(chunk_idx)
                    except Exception as e:
                        logger.error(f"Chunk {chunk_idx} raised exception: {e}")
                        failed_chunks.append(chunk_idx)

            # Save checkpoint once after all workers finish
            self._save_checkpoint(session)

            if failed_chunks:
                session.status = 'failed'
                session.failed_chunks = failed_chunks
                self._save_checkpoint(session)
                self.stats['failed_uploads'] += 1
                return {
                    'success': False,
                    'session_id': session.session_id,
                    'uploaded_chunks': len(session.uploaded_chunks),
                    'total_chunks': session.total_chunks,
                    'failed_chunks': failed_chunks,
                    'error': f'{len(failed_chunks)} chunk(s) failed to upload'
                }

            # ── All chunks done — finalize ───────────────────────────────────
            session.status = 'completed'
            self._save_checkpoint(session)
            self._finalize_upload(session)
            self._delete_checkpoint(session.session_id)

            elapsed = time.time() - start_time
            speed_mbps = (session.file_size * 8) / (elapsed * 1024 * 1024)
            self.stats['successful_uploads'] += 1

            logger.info(
                f"✅ Upload complete: {session.file_name}  "
                f"{session.file_size / (1024*1024):.1f} MB  "
                f"in {elapsed:.1f}s  ({speed_mbps:.1f} Mbps)"
            )

            return {
                'success': True,
                'session_id': session.session_id,
                'file_name': session.file_name,
                'file_size': session.file_size,
                'total_chunks': session.total_chunks,
                'upload_time_seconds': elapsed,
                'average_speed_mbps': speed_mbps
            }

        except Exception as e:
            logger.error(f"Upload failed: {e}")
            session.status = 'failed'
            self._save_checkpoint(session)
            self.stats['failed_uploads'] += 1
            return {
                'success': False,
                'session_id': session.session_id,
                'error': str(e)
            }
    
    def _finalize_upload(self, session: UploadSession) -> None:
        """Notify server that upload is complete"""
        try:
            url = f"{self.upload_url}/finalize"
            data = {
                'session_id': session.session_id,
                'file_name': session.file_name,
                'file_size': session.file_size,
                'total_chunks': session.total_chunks,
                'checksums': session.checksums
            }
            
            response = self.session.post(url, json=data, timeout=30)
            
            if response.status_code == 200:
                logger.info(f"Upload finalized: {session.session_id}")
            else:
                logger.warning(
                    f"Failed to finalize upload: HTTP {response.status_code}"
                )
                
        except Exception as e:
            logger.error(f"Error finalizing upload: {e}")
    
    def list_pending_uploads(self) -> List[UploadSession]:
        """List all pending/incomplete uploads"""
        pending = []
        
        for filename in os.listdir(self.checkpoint_dir):
            if filename.endswith('.json'):
                session_id = filename[:-5]
                session = self._load_checkpoint(session_id)
                
                if session and session.status in ['pending', 'in_progress', 'failed']:
                    pending.append(session)
        
        return pending
    
    def resume_upload(self, session_id: str) -> Dict:
        """Resume a pending upload"""
        session = self._load_checkpoint(session_id)
        
        if not session:
            return {
                'success': False,
                'error': f'Session not found: {session_id}'
            }
        
        return self.upload_file(
            session.file_path,
            resume_session_id=session_id
        )
    
    def get_statistics(self) -> Dict:
        """Get uploader statistics"""
        return self.stats.copy()
