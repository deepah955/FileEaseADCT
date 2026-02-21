"""
Core Engine Package
Event-Driven Automated File Processing System
"""

__version__ = "1.0.0"
__author__ = "FileEase Team"

from .compression_engine import CompressionEngine, get_compression_engine
from .chunked_uploader import ChunkedUploader, UploadSession
from .performance_monitor import PerformanceMonitor, get_performance_monitor
from .network_monitor import NetworkMonitor, get_network_monitor, NetworkStatus, RetryManager
from .upload_pipeline import UploadPipeline

__all__ = [
    'CompressionEngine',
    'get_compression_engine',
    'ChunkedUploader',
    'UploadSession',
    'PerformanceMonitor',
    'get_performance_monitor',
    'NetworkMonitor',
    'get_network_monitor',
    'NetworkStatus',
    'RetryManager',
    'UploadPipeline'
]
