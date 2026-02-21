"""
Performance Metrics Collection System
Tracks CPU usage, bandwidth, compression ratios, and system performance
"""

import os
import time
import psutil
import json
import threading
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class CompressionMetrics:
    """Metrics for a compression operation"""
    timestamp: float
    file_path: str
    file_name: str
    original_size_bytes: int
    compressed_size_bytes: int
    compression_ratio: float
    compression_format: str
    compression_time_seconds: float
    cpu_usage_percent: float
    memory_usage_mb: float
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class UploadMetrics:
    """Metrics for an upload operation"""
    timestamp: float
    session_id: str
    file_name: str
    file_size_bytes: int
    total_chunks: int
    uploaded_chunks: int
    upload_time_seconds: float
    average_speed_mbps: float
    network_interruptions: int
    resume_count: int
    success: bool
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class NetworkMetrics:
    """Network performance metrics"""
    timestamp: float
    bytes_sent: int
    bytes_received: int
    packets_sent: int
    packets_received: int
    errors_in: int
    errors_out: int
    drops_in: int
    drops_out: int
    
    def to_dict(self) -> Dict:
        return asdict(self)


class PerformanceMonitor:
    """Monitors and collects system performance metrics"""
    
    METRICS_DIR = "performance_metrics"
    SAMPLE_INTERVAL = 1.0  # seconds
    
    def __init__(self, metrics_dir: Optional[str] = None):
        """
        Initialize performance monitor
        
        Args:
            metrics_dir: Directory to store metrics files
        """
        self.metrics_dir = metrics_dir or self.METRICS_DIR
        os.makedirs(self.metrics_dir, exist_ok=True)
        
        # Metrics storage
        self.compression_metrics: List[CompressionMetrics] = []
        self.upload_metrics: List[UploadMetrics] = []
        self.network_metrics: List[NetworkMetrics] = []
        
        # Real-time monitoring
        self.monitoring = False
        self.monitor_thread: Optional[threading.Thread] = None
        
        # System baseline
        self.baseline_cpu = psutil.cpu_percent(interval=1)
        self.baseline_memory = psutil.virtual_memory().percent
        self.baseline_network = psutil.net_io_counters()
        
        # Statistics
        self.stats = {
            'total_compressions': 0,
            'total_uploads': 0,
            'total_bytes_compressed': 0,
            'total_bytes_uploaded': 0,
            'total_compression_time': 0,
            'total_upload_time': 0,
            'average_compression_ratio': 0,
            'average_upload_speed_mbps': 0,
            'network_interruptions': 0,
            'successful_uploads': 0,
            'failed_uploads': 0
        }
    
    def record_compression(
        self,
        file_path: str,
        original_size: int,
        compressed_size: int,
        compression_format: str,
        compression_time: float,
        cpu_usage: Optional[float] = None,
        memory_usage: Optional[float] = None
    ) -> None:
        """
        Record compression operation metrics
        
        Args:
            file_path: Path to original file
            original_size: Original file size in bytes
            compressed_size: Compressed file size in bytes
            compression_format: Compression format used
            compression_time: Time taken to compress
            cpu_usage: CPU usage during compression
            memory_usage: Memory usage during compression
        """
        compression_ratio = compressed_size / original_size if original_size > 0 else 1.0
        
        # Get current system metrics if not provided
        if cpu_usage is None:
            cpu_usage = psutil.cpu_percent()
        if memory_usage is None:
            memory_usage = psutil.virtual_memory().used / (1024 * 1024)
        
        metric = CompressionMetrics(
            timestamp=time.time(),
            file_path=file_path,
            file_name=os.path.basename(file_path),
            original_size_bytes=original_size,
            compressed_size_bytes=compressed_size,
            compression_ratio=compression_ratio,
            compression_format=compression_format,
            compression_time_seconds=compression_time,
            cpu_usage_percent=cpu_usage,
            memory_usage_mb=memory_usage
        )
        
        self.compression_metrics.append(metric)
        
        # Update statistics
        self.stats['total_compressions'] += 1
        self.stats['total_bytes_compressed'] += original_size
        self.stats['total_compression_time'] += compression_time
        
        # Calculate average compression ratio
        total_ratio = sum(m.compression_ratio for m in self.compression_metrics)
        self.stats['average_compression_ratio'] = total_ratio / len(self.compression_metrics)
        
        logger.info(
            f"Compression recorded: {metric.file_name} "
            f"({original_size / 1024 / 1024:.2f} MB -> {compressed_size / 1024 / 1024:.2f} MB, "
            f"ratio: {compression_ratio:.2%})"
        )
        
        # Save to disk
        self._save_metric('compression', metric)
    
    def record_upload(
        self,
        session_id: str,
        file_name: str,
        file_size: int,
        total_chunks: int,
        uploaded_chunks: int,
        upload_time: float,
        average_speed_mbps: float,
        network_interruptions: int = 0,
        resume_count: int = 0,
        success: bool = True
    ) -> None:
        """
        Record upload operation metrics
        
        Args:
            session_id: Upload session ID
            file_name: Name of uploaded file
            file_size: File size in bytes
            total_chunks: Total number of chunks
            uploaded_chunks: Number of chunks uploaded
            upload_time: Time taken to upload
            average_speed_mbps: Average upload speed in Mbps
            network_interruptions: Number of network interruptions
            resume_count: Number of times upload was resumed
            success: Whether upload was successful
        """
        metric = UploadMetrics(
            timestamp=time.time(),
            session_id=session_id,
            file_name=file_name,
            file_size_bytes=file_size,
            total_chunks=total_chunks,
            uploaded_chunks=uploaded_chunks,
            upload_time_seconds=upload_time,
            average_speed_mbps=average_speed_mbps,
            network_interruptions=network_interruptions,
            resume_count=resume_count,
            success=success
        )
        
        self.upload_metrics.append(metric)
        
        # Update statistics
        self.stats['total_uploads'] += 1
        self.stats['total_bytes_uploaded'] += file_size
        self.stats['total_upload_time'] += upload_time
        self.stats['network_interruptions'] += network_interruptions
        
        if success:
            self.stats['successful_uploads'] += 1
        else:
            self.stats['failed_uploads'] += 1
        
        # Calculate average upload speed
        total_speed = sum(m.average_speed_mbps for m in self.upload_metrics)
        self.stats['average_upload_speed_mbps'] = total_speed / len(self.upload_metrics)
        
        logger.info(
            f"Upload recorded: {file_name} "
            f"({file_size / 1024 / 1024:.2f} MB in {upload_time:.2f}s, "
            f"speed: {average_speed_mbps:.2f} Mbps)"
        )
        
        # Save to disk
        self._save_metric('upload', metric)
    
    def record_network_snapshot(self) -> NetworkMetrics:
        """Record current network statistics"""
        net_io = psutil.net_io_counters()
        
        metric = NetworkMetrics(
            timestamp=time.time(),
            bytes_sent=net_io.bytes_sent,
            bytes_received=net_io.bytes_recv,
            packets_sent=net_io.packets_sent,
            packets_received=net_io.packets_recv,
            errors_in=net_io.errin,
            errors_out=net_io.errout,
            drops_in=net_io.dropin,
            drops_out=net_io.dropout
        )
        
        self.network_metrics.append(metric)
        return metric
    
    def start_monitoring(self) -> None:
        """Start continuous performance monitoring"""
        if self.monitoring:
            logger.warning("Monitoring already started")
            return
        
        self.monitoring = True
        self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.monitor_thread.start()
        logger.info("Performance monitoring started")
    
    def stop_monitoring(self) -> None:
        """Stop continuous performance monitoring"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=5)
        logger.info("Performance monitoring stopped")
    
    def _monitor_loop(self) -> None:
        """Continuous monitoring loop"""
        while self.monitoring:
            try:
                self.record_network_snapshot()
                time.sleep(self.SAMPLE_INTERVAL)
            except Exception as e:
                logger.error(f"Error in monitoring loop: {e}")
    
    def get_cpu_usage(self) -> float:
        """Get current CPU usage percentage"""
        return psutil.cpu_percent(interval=0.1)
    
    def get_memory_usage(self) -> Dict:
        """Get current memory usage"""
        mem = psutil.virtual_memory()
        return {
            'total_mb': mem.total / (1024 * 1024),
            'used_mb': mem.used / (1024 * 1024),
            'available_mb': mem.available / (1024 * 1024),
            'percent': mem.percent
        }
    
    def get_network_usage(self) -> Dict:
        """Get current network usage"""
        net_io = psutil.net_io_counters()
        
        # Calculate delta from baseline
        bytes_sent_delta = net_io.bytes_sent - self.baseline_network.bytes_sent
        bytes_recv_delta = net_io.bytes_recv - self.baseline_network.bytes_recv
        
        return {
            'bytes_sent': net_io.bytes_sent,
            'bytes_received': net_io.bytes_recv,
            'bytes_sent_delta_mb': bytes_sent_delta / (1024 * 1024),
            'bytes_received_delta_mb': bytes_recv_delta / (1024 * 1024),
            'packets_sent': net_io.packets_sent,
            'packets_received': net_io.packets_recv,
            'errors': net_io.errin + net_io.errout,
            'drops': net_io.dropin + net_io.dropout
        }
    
    def calculate_bandwidth_savings(self) -> Dict:
        """Calculate bandwidth savings from compression"""
        total_original = sum(m.original_size_bytes for m in self.compression_metrics)
        total_compressed = sum(m.compressed_size_bytes for m in self.compression_metrics)
        
        bytes_saved = total_original - total_compressed
        percent_saved = (bytes_saved / total_original * 100) if total_original > 0 else 0
        
        return {
            'total_original_mb': total_original / (1024 * 1024),
            'total_compressed_mb': total_compressed / (1024 * 1024),
            'bytes_saved_mb': bytes_saved / (1024 * 1024),
            'percent_saved': percent_saved
        }
    
    def calculate_time_savings(self, network_speed_mbps: float = 10.0) -> Dict:
        """
        Calculate time savings from compression
        
        Args:
            network_speed_mbps: Assumed network speed in Mbps
        """
        total_time_saved = 0
        
        for comp_metric in self.compression_metrics:
            # Time to upload original file
            original_upload_time = (comp_metric.original_size_bytes * 8) / (network_speed_mbps * 1024 * 1024)
            
            # Time to compress + upload compressed file
            compressed_upload_time = (comp_metric.compressed_size_bytes * 8) / (network_speed_mbps * 1024 * 1024)
            total_time_with_compression = comp_metric.compression_time_seconds + compressed_upload_time
            
            time_saved = original_upload_time - total_time_with_compression
            total_time_saved += time_saved
        
        return {
            'total_time_saved_seconds': total_time_saved,
            'total_time_saved_minutes': total_time_saved / 60,
            'average_time_saved_per_file_seconds': total_time_saved / len(self.compression_metrics) if self.compression_metrics else 0
        }
    
    def get_statistics(self) -> Dict:
        """Get comprehensive statistics"""
        stats = self.stats.copy()
        stats['bandwidth_savings'] = self.calculate_bandwidth_savings()
        stats['time_savings'] = self.calculate_time_savings()
        stats['current_cpu_percent'] = self.get_cpu_usage()
        stats['current_memory'] = self.get_memory_usage()
        stats['current_network'] = self.get_network_usage()
        
        return stats
    
    def _save_metric(self, metric_type: str, metric) -> None:
        """Save metric to disk"""
        try:
            date_str = datetime.now().strftime('%Y-%m-%d')
            filename = f"{metric_type}_{date_str}.jsonl"
            filepath = os.path.join(self.metrics_dir, filename)
            
            with open(filepath, 'a') as f:
                json.dump(metric.to_dict(), f)
                f.write('\n')
                
        except Exception as e:
            logger.error(f"Error saving metric: {e}")
    
    def export_report(self, output_file: str) -> None:
        """Export comprehensive performance report"""
        report = {
            'generated_at': datetime.now().isoformat(),
            'statistics': self.get_statistics(),
            'compression_summary': {
                'total_operations': len(self.compression_metrics),
                'total_original_size_mb': sum(m.original_size_bytes for m in self.compression_metrics) / (1024 * 1024),
                'total_compressed_size_mb': sum(m.compressed_size_bytes for m in self.compression_metrics) / (1024 * 1024),
                'average_compression_ratio': self.stats['average_compression_ratio'],
                'total_time_seconds': self.stats['total_compression_time']
            },
            'upload_summary': {
                'total_operations': len(self.upload_metrics),
                'successful': self.stats['successful_uploads'],
                'failed': self.stats['failed_uploads'],
                'total_size_mb': sum(m.file_size_bytes for m in self.upload_metrics) / (1024 * 1024),
                'average_speed_mbps': self.stats['average_upload_speed_mbps'],
                'total_interruptions': self.stats['network_interruptions']
            }
        }
        
        with open(output_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        logger.info(f"Performance report exported to {output_file}")


# Singleton instance
_monitor = None

def get_performance_monitor() -> PerformanceMonitor:
    """Get singleton performance monitor instance"""
    global _monitor
    if _monitor is None:
        _monitor = PerformanceMonitor()
    return _monitor
