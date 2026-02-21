"""
Adaptive Compression Decision Engine
Intelligently selects optimal compression format based on file characteristics
"""

import os
import mimetypes
import hashlib
from typing import Optional, Dict, Tuple
from pathlib import Path
try:
    import magic  # python-magic for better file type detection
except ImportError:
    magic = None
import logging

logger = logging.getLogger(__name__)


class CompressionEngine:
    """Intelligent compression decision engine"""
    
    # File size thresholds (in bytes)
    SMALL_FILE = 10 * 1024 * 1024  # 10 MB
    LARGE_FILE = 100 * 1024 * 1024  # 100 MB
    VERY_LARGE_FILE = 500 * 1024 * 1024  # 500 MB
    
    # Already compressed formats (skip compression)
    COMPRESSED_EXTENSIONS = {
        # Images
        '.jpg', '.jpeg', '.png', '.gif', '.webp', '.heic', '.heif',
        # Videos
        '.mp4', '.avi', '.mkv', '.mov', '.wmv', '.flv', '.webm', '.m4v',
        # Audio
        '.mp3', '.aac', '.ogg', '.m4a', '.wma', '.flac',
        # Archives
        '.zip', '.7z', '.rar', '.gz', '.bz2', '.xz', '.tar', '.tgz',
        # Documents (already compressed)
        '.docx', '.xlsx', '.pptx', '.odt', '.ods', '.odp',
        # Other
        '.pdf', '.apk', '.jar', '.war'
    }
    
    # Highly compressible formats
    HIGHLY_COMPRESSIBLE = {
        # Text files
        '.txt', '.log', '.csv', '.json', '.xml', '.yaml', '.yml',
        # Code files
        '.py', '.js', '.java', '.cpp', '.c', '.h', '.cs', '.go', '.rs',
        '.html', '.css', '.scss', '.sass', '.php', '.rb', '.swift',
        # Config files
        '.conf', '.config', '.ini', '.env', '.properties',
        # Documents (uncompressed)
        '.doc', '.rtf', '.tex', '.md', '.rst',
        # Data files
        '.sql', '.db', '.sqlite'
    }
    
    def __init__(self):
        """Initialize compression engine"""
        mimetypes.init()
        self.stats = {
            'decisions_made': 0,
            'compression_skipped': 0,
            'compression_recommended': 0
        }
    
    def analyze_file(self, file_path: str) -> Dict:
        """
        Analyze file and return comprehensive metadata
        
        Args:
            file_path: Path to file to analyze
            
        Returns:
            Dictionary with file metadata
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")
        
        file_size = os.path.getsize(file_path)
        file_ext = Path(file_path).suffix.lower()
        
        # Detect MIME type
        mime_type, _ = mimetypes.guess_type(file_path)
        
        # Try python-magic for better detection
        try:
            import magic
            # Check if magic has the from_file attribute (basic validation)
            if hasattr(magic, 'from_file'):
                mime_type_magic = magic.from_file(file_path, mime=True)
                if mime_type_magic:
                    mime_type = mime_type_magic
        except (ImportError, Exception) as e:
            # Fallback to simple mimetypes if magic fails
            pass
            # logger.debug(f"Magic detection failed (using fallback): {e}")
        
        return {
            'path': file_path,
            'name': os.path.basename(file_path),
            'size': file_size,
            'extension': file_ext,
            'mime_type': mime_type,
            'is_already_compressed': file_ext in self.COMPRESSED_EXTENSIONS,
            'is_highly_compressible': file_ext in self.HIGHLY_COMPRESSIBLE,
            'size_category': self._categorize_size(file_size)
        }
    
    def _categorize_size(self, size: int) -> str:
        """Categorize file size"""
        if size < self.SMALL_FILE:
            return 'small'
        elif size < self.LARGE_FILE:
            return 'medium'
        elif size < self.VERY_LARGE_FILE:
            return 'large'
        else:
            return 'very_large'
    
    def decide_compression(
        self, 
        file_path: str, 
        network_speed_mbps: Optional[float] = None,
        force_compress: bool = False
    ) -> Tuple[bool, Optional[str], Dict]:
        """
        Decide whether to compress and which format to use
        
        Args:
            file_path: Path to file
            network_speed_mbps: Estimated network speed in Mbps
            force_compress: Force compression even if not recommended
            
        Returns:
            Tuple of (should_compress, format, reasoning)
        """
        self.stats['decisions_made'] += 1
        
        metadata = self.analyze_file(file_path)
        reasoning = {
            'file_info': metadata,
            'decision_factors': []
        }
        
        # Decision logic
        should_compress = False
        compression_format = None
        
        # Rule 1: Skip already compressed files
        if metadata['is_already_compressed'] and not force_compress:
            reasoning['decision_factors'].append(
                "File is already compressed - skipping"
            )
            reasoning['recommendation'] = 'skip'
            self.stats['compression_skipped'] += 1
            return False, None, reasoning
        
        # Rule 2: Highly compressible files - always compress
        if metadata['is_highly_compressible']:
            should_compress = True
            reasoning['decision_factors'].append(
                "File type is highly compressible"
            )
            
            # Choose format based on size
            if metadata['size_category'] == 'small':
                compression_format = '7z'  # Maximum compression
                reasoning['decision_factors'].append(
                    "Small file - using 7z for maximum compression"
                )
            elif metadata['size_category'] in ['medium', 'large']:
                compression_format = 'tar.gz'  # Good balance
                reasoning['decision_factors'].append(
                    "Medium/large file - using tar.gz for balanced compression"
                )
            else:  # very_large
                compression_format = 'zip'  # Faster compression
                reasoning['decision_factors'].append(
                    "Very large file - using zip for faster compression"
                )
        
        # Rule 3: Large files with slow network - minimal compression
        elif metadata['size_category'] in ['large', 'very_large']:
            if network_speed_mbps and network_speed_mbps < 10:
                should_compress = True
                compression_format = 'zip'  # Fast compression
                reasoning['decision_factors'].append(
                    "Large file + slow network - using fast zip compression"
                )
            else:
                should_compress = False
                reasoning['decision_factors'].append(
                    "Large file with good network - skipping compression"
                )
        
        # Rule 4: Unknown file types - use conservative compression
        elif metadata['extension'] not in self.COMPRESSED_EXTENSIONS:
            should_compress = True
            compression_format = 'zip'
            reasoning['decision_factors'].append(
                "Unknown file type - using conservative zip compression"
            )
        
        # Rule 5: Force compress if requested
        if force_compress and not should_compress:
            should_compress = True
            compression_format = 'zip'
            reasoning['decision_factors'].append(
                "Compression forced by user"
            )
        
        if should_compress:
            self.stats['compression_recommended'] += 1
            reasoning['recommendation'] = f'compress_as_{compression_format}'
        else:
            self.stats['compression_skipped'] += 1
            reasoning['recommendation'] = 'skip'
        
        return should_compress, compression_format, reasoning
    
    def estimate_compression_ratio(self, file_path: str, format: str) -> float:
        """
        Estimate compression ratio based on file type
        
        Args:
            file_path: Path to file
            format: Compression format
            
        Returns:
            Estimated compression ratio (0.0 to 1.0)
        """
        metadata = self.analyze_file(file_path)
        
        # Already compressed - minimal gain
        if metadata['is_already_compressed']:
            return 0.95  # 5% reduction at best
        
        # Highly compressible files
        if metadata['is_highly_compressible']:
            if format == '7z':
                return 0.15  # 85% reduction
            elif format == 'tar.gz':
                return 0.25  # 75% reduction
            elif format == 'zip':
                return 0.35  # 65% reduction
        
        # Binary files - moderate compression
        return 0.70  # 30% reduction
    
    def calculate_time_savings(
        self,
        file_size: int,
        compression_ratio: float,
        network_speed_mbps: float,
        compression_time_seconds: float
    ) -> Dict:
        """
        Calculate time savings from compression
        
        Args:
            file_size: Original file size in bytes
            compression_ratio: Compression ratio (0.0 to 1.0)
            network_speed_mbps: Network speed in Mbps
            compression_time_seconds: Time taken to compress
            
        Returns:
            Dictionary with time analysis
        """
        compressed_size = file_size * compression_ratio
        
        # Convert network speed to bytes per second
        network_speed_bps = (network_speed_mbps * 1024 * 1024) / 8
        
        # Calculate upload times
        original_upload_time = file_size / network_speed_bps
        compressed_upload_time = compressed_size / network_speed_bps
        total_time_with_compression = compression_time_seconds + compressed_upload_time
        
        time_saved = original_upload_time - total_time_with_compression
        
        return {
            'original_size_mb': file_size / (1024 * 1024),
            'compressed_size_mb': compressed_size / (1024 * 1024),
            'compression_ratio': compression_ratio,
            'original_upload_time_sec': original_upload_time,
            'compressed_upload_time_sec': compressed_upload_time,
            'compression_time_sec': compression_time_seconds,
            'total_time_with_compression_sec': total_time_with_compression,
            'time_saved_sec': time_saved,
            'is_beneficial': time_saved > 0
        }
    
    def get_statistics(self) -> Dict:
        """Get engine statistics"""
        return self.stats.copy()


# Singleton instance
_engine = None

def get_compression_engine() -> CompressionEngine:
    """Get singleton compression engine instance"""
    global _engine
    if _engine is None:
        _engine = CompressionEngine()
    return _engine
