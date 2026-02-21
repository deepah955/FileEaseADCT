"""
Network Monitoring and Recovery System
Detects network interruptions and manages automatic recovery
"""

import time
import socket
import threading
import logging
from typing import Optional, Callable, Dict
from dataclasses import dataclass
from enum import Enum
import requests

logger = logging.getLogger(__name__)


class NetworkStatus(Enum):
    """Network connection status"""
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    UNSTABLE = "unstable"
    UNKNOWN = "unknown"


@dataclass
class NetworkEvent:
    """Network status change event"""
    timestamp: float
    previous_status: NetworkStatus
    current_status: NetworkStatus
    latency_ms: Optional[float] = None
    packet_loss_percent: Optional[float] = None


class NetworkMonitor:
    """Monitors network connectivity and detects interruptions"""
    
    CHECK_INTERVAL = 5.0  # seconds
    TIMEOUT = 3.0  # seconds
    MAX_RETRIES = 3
    
    # Test endpoints
    TEST_HOSTS = [
        ("8.8.8.8", 53),  # Google DNS
        ("1.1.1.1", 53),  # Cloudflare DNS
    ]
    
    TEST_URLS = [
        "https://www.google.com",
        "https://www.cloudflare.com"
    ]
    
    def __init__(
        self,
        on_connected: Optional[Callable] = None,
        on_disconnected: Optional[Callable] = None,
        on_unstable: Optional[Callable] = None
    ):
        """
        Initialize network monitor
        
        Args:
            on_connected: Callback when network connects
            on_disconnected: Callback when network disconnects
            on_unstable: Callback when network becomes unstable
        """
        self.on_connected = on_connected
        self.on_disconnected = on_disconnected
        self.on_unstable = on_unstable
        
        self.current_status = NetworkStatus.UNKNOWN
        self.monitoring = False
        self.monitor_thread: Optional[threading.Thread] = None
        
        # Statistics
        self.stats = {
            'total_checks': 0,
            'successful_checks': 0,
            'failed_checks': 0,
            'disconnection_events': 0,
            'reconnection_events': 0,
            'unstable_events': 0,
            'total_downtime_seconds': 0,
            'last_check_time': 0,
            'average_latency_ms': 0
        }
        
        # Event history
        self.events: list[NetworkEvent] = []
        self.last_disconnect_time: Optional[float] = None
    
    def check_connectivity(self) -> tuple[bool, Optional[float]]:
        """
        Check network connectivity
        
        Returns:
            Tuple of (is_connected, latency_ms)
        """
        # Try socket connection first (faster)
        for host, port in self.TEST_HOSTS:
            try:
                start_time = time.time()
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(self.TIMEOUT)
                sock.connect((host, port))
                sock.close()
                
                latency_ms = (time.time() - start_time) * 1000
                return True, latency_ms
                
            except (socket.timeout, socket.error):
                continue
        
        # Try HTTP requests as fallback
        for url in self.TEST_URLS:
            try:
                start_time = time.time()
                response = requests.head(url, timeout=self.TIMEOUT)
                
                if response.status_code < 500:
                    latency_ms = (time.time() - start_time) * 1000
                    return True, latency_ms
                    
            except requests.RequestException:
                continue
        
        return False, None
    
    def measure_bandwidth(self, test_url: str = "https://www.google.com") -> Optional[float]:
        """
        Estimate network bandwidth
        
        Args:
            test_url: URL to test with
            
        Returns:
            Estimated bandwidth in Mbps or None if failed
        """
        try:
            start_time = time.time()
            response = requests.get(test_url, timeout=10)
            elapsed_time = time.time() - start_time
            
            # Calculate bandwidth
            bytes_received = len(response.content)
            bits_received = bytes_received * 8
            mbps = (bits_received / elapsed_time) / (1024 * 1024)
            
            return mbps
            
        except Exception as e:
            logger.debug(f"Bandwidth measurement failed: {e}")
            return None
    
    def start_monitoring(self) -> None:
        """Start continuous network monitoring"""
        if self.monitoring:
            logger.warning("Network monitoring already started")
            return
        
        self.monitoring = True
        self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.monitor_thread.start()
        logger.info("Network monitoring started")
    
    def stop_monitoring(self) -> None:
        """Stop network monitoring"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=10)
        logger.info("Network monitoring stopped")
    
    def _monitor_loop(self) -> None:
        """Continuous monitoring loop"""
        consecutive_failures = 0
        latency_samples = []
        
        while self.monitoring:
            try:
                self.stats['total_checks'] += 1
                self.stats['last_check_time'] = time.time()
                
                is_connected, latency_ms = self.check_connectivity()
                
                if is_connected:
                    self.stats['successful_checks'] += 1
                    consecutive_failures = 0
                    
                    if latency_ms:
                        latency_samples.append(latency_ms)
                        if len(latency_samples) > 10:
                            latency_samples.pop(0)
                        self.stats['average_latency_ms'] = sum(latency_samples) / len(latency_samples)
                    
                    # Check if we just reconnected
                    if self.current_status == NetworkStatus.DISCONNECTED:
                        self._handle_reconnection(latency_ms)
                    elif self.current_status == NetworkStatus.UNSTABLE:
                        # Became stable again
                        self._update_status(NetworkStatus.CONNECTED, latency_ms)
                    elif self.current_status == NetworkStatus.UNKNOWN:
                        self._update_status(NetworkStatus.CONNECTED, latency_ms)
                else:
                    self.stats['failed_checks'] += 1
                    consecutive_failures += 1
                    
                    # Determine if disconnected or unstable
                    if consecutive_failures >= self.MAX_RETRIES:
                        if self.current_status != NetworkStatus.DISCONNECTED:
                            self._handle_disconnection()
                    elif consecutive_failures > 0:
                        if self.current_status == NetworkStatus.CONNECTED:
                            self._update_status(NetworkStatus.UNSTABLE)
                
                time.sleep(self.CHECK_INTERVAL)
                
            except Exception as e:
                logger.error(f"Error in network monitoring loop: {e}")
                time.sleep(self.CHECK_INTERVAL)
    
    def _update_status(
        self,
        new_status: NetworkStatus,
        latency_ms: Optional[float] = None
    ) -> None:
        """Update network status and trigger callbacks"""
        if new_status == self.current_status:
            return
        
        event = NetworkEvent(
            timestamp=time.time(),
            previous_status=self.current_status,
            current_status=new_status,
            latency_ms=latency_ms
        )
        
        self.events.append(event)
        
        logger.info(
            f"Network status changed: {self.current_status.value} -> {new_status.value}"
        )
        
        previous_status = self.current_status
        self.current_status = new_status
        
        # Trigger callbacks
        if new_status == NetworkStatus.CONNECTED and self.on_connected:
            self.on_connected()
        elif new_status == NetworkStatus.DISCONNECTED and self.on_disconnected:
            self.on_disconnected()
        elif new_status == NetworkStatus.UNSTABLE and self.on_unstable:
            self.on_unstable()
    
    def _handle_disconnection(self) -> None:
        """Handle network disconnection"""
        self.stats['disconnection_events'] += 1
        self.last_disconnect_time = time.time()
        self._update_status(NetworkStatus.DISCONNECTED)
        logger.warning("Network disconnected")
    
    def _handle_reconnection(self, latency_ms: Optional[float] = None) -> None:
        """Handle network reconnection"""
        self.stats['reconnection_events'] += 1
        
        # Calculate downtime
        if self.last_disconnect_time:
            downtime = time.time() - self.last_disconnect_time
            self.stats['total_downtime_seconds'] += downtime
            logger.info(f"Network reconnected after {downtime:.1f}s downtime")
            self.last_disconnect_time = None
        
        self._update_status(NetworkStatus.CONNECTED, latency_ms)
    
    def is_connected(self) -> bool:
        """Check if currently connected"""
        return self.current_status == NetworkStatus.CONNECTED
    
    def get_status(self) -> NetworkStatus:
        """Get current network status"""
        return self.current_status
    
    def get_statistics(self) -> Dict:
        """Get network monitoring statistics"""
        stats = self.stats.copy()
        
        if stats['total_checks'] > 0:
            stats['success_rate'] = (stats['successful_checks'] / stats['total_checks']) * 100
        else:
            stats['success_rate'] = 0
        
        return stats
    
    def wait_for_connection(self, timeout: Optional[float] = None) -> bool:
        """
        Wait for network connection
        
        Args:
            timeout: Maximum time to wait in seconds (None = wait forever)
            
        Returns:
            True if connected, False if timeout
        """
        start_time = time.time()
        
        while True:
            if self.is_connected():
                return True
            
            if timeout and (time.time() - start_time) > timeout:
                return False
            
            time.sleep(1)


class RetryManager:
    """Manages retry logic with exponential backoff"""
    
    def __init__(
        self,
        max_retries: int = 5,
        initial_delay: float = 1.0,
        max_delay: float = 60.0,
        backoff_factor: float = 2.0
    ):
        """
        Initialize retry manager
        
        Args:
            max_retries: Maximum number of retries
            initial_delay: Initial delay in seconds
            max_delay: Maximum delay in seconds
            backoff_factor: Exponential backoff multiplier
        """
        self.max_retries = max_retries
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.backoff_factor = backoff_factor
        
        self.retry_count = 0
        self.current_delay = initial_delay
    
    def should_retry(self) -> bool:
        """Check if should retry"""
        return self.retry_count < self.max_retries
    
    def wait(self) -> None:
        """Wait with exponential backoff"""
        if self.retry_count > 0:
            logger.info(f"Waiting {self.current_delay:.1f}s before retry {self.retry_count + 1}/{self.max_retries}")
            time.sleep(self.current_delay)
        
        self.retry_count += 1
        self.current_delay = min(
            self.current_delay * self.backoff_factor,
            self.max_delay
        )
    
    def reset(self) -> None:
        """Reset retry counter"""
        self.retry_count = 0
        self.current_delay = self.initial_delay


# Singleton instance
_network_monitor = None

def get_network_monitor() -> NetworkMonitor:
    """Get singleton network monitor instance"""
    global _network_monitor
    if _network_monitor is None:
        _network_monitor = NetworkMonitor()
    return _network_monitor
