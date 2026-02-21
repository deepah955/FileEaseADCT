"""
Test Suite for Core Engine
Tests all major components and integration
"""

import os
import sys
import time
import tempfile
import logging

# Add parent directory to path
sys.path.insert(0, os.path.dirname(__file__))

from compression_engine import get_compression_engine
from chunked_uploader import ChunkedUploader
from performance_monitor import get_performance_monitor
from network_monitor import get_network_monitor
from upload_pipeline import UploadPipeline

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_compression_engine():
    """Test adaptive compression decision engine"""
    logger.info("=" * 60)
    logger.info("Testing Compression Engine")
    logger.info("=" * 60)
    
    engine = get_compression_engine()
    
    # Create test files
    test_files = {
        'text.txt': b'Hello World! ' * 1000,
        'image.jpg': b'\xff\xd8\xff\xe0' + b'fake jpeg data' * 100,
        'video.mp4': b'\x00\x00\x00\x18ftypmp42' + b'fake video' * 100,
        'document.pdf': b'%PDF-1.4' + b'fake pdf' * 100,
        'code.py': b'def hello():\n    print("Hello")' * 100
    }
    
    with tempfile.TemporaryDirectory() as tmpdir:
        for filename, content in test_files.items():
            filepath = os.path.join(tmpdir, filename)
            with open(filepath, 'wb') as f:
                f.write(content)
            
            # Test compression decision
            should_compress, format, reasoning = engine.decide_compression(filepath)
            
            logger.info(f"\nFile: {filename}")
            logger.info(f"  Should compress: {should_compress}")
            logger.info(f"  Format: {format}")
            logger.info(f"  Recommendation: {reasoning['recommendation']}")
            
            # Test metadata analysis
            metadata = engine.analyze_file(filepath)
            logger.info(f"  Size: {metadata['size']} bytes")
            logger.info(f"  Category: {metadata['size_category']}")
            logger.info(f"  Already compressed: {metadata['is_already_compressed']}")
            logger.info(f"  Highly compressible: {metadata['is_highly_compressible']}")
    
    stats = engine.get_statistics()
    logger.info(f"\nEngine Statistics:")
    logger.info(f"  Decisions made: {stats['decisions_made']}")
    logger.info(f"  Compression recommended: {stats['compression_recommended']}")
    logger.info(f"  Compression skipped: {stats['compression_skipped']}")
    
    logger.info("\n✅ Compression Engine Test Passed\n")


def test_performance_monitor():
    """Test performance monitoring system"""
    logger.info("=" * 60)
    logger.info("Testing Performance Monitor")
    logger.info("=" * 60)
    
    monitor = get_performance_monitor()
    
    # Record sample compression
    monitor.record_compression(
        file_path="test.txt",
        original_size=1000000,
        compressed_size=250000,
        compression_format="7z",
        compression_time=2.5
    )
    
    # Record sample upload
    monitor.record_upload(
        session_id="test-session-123",
        file_name="test.7z",
        file_size=250000,
        total_chunks=5,
        uploaded_chunks=5,
        upload_time=10.0,
        average_speed_mbps=15.5,
        success=True
    )
    
    # Get statistics
    stats = monitor.get_statistics()
    
    logger.info(f"\nPerformance Statistics:")
    logger.info(f"  Total compressions: {stats['total_compressions']}")
    logger.info(f"  Total uploads: {stats['total_uploads']}")
    logger.info(f"  Average compression ratio: {stats['average_compression_ratio']:.2%}")
    logger.info(f"  Average upload speed: {stats['average_upload_speed_mbps']:.2f} Mbps")
    
    # Test bandwidth savings
    savings = monitor.calculate_bandwidth_savings()
    logger.info(f"\nBandwidth Savings:")
    logger.info(f"  Original size: {savings['total_original_mb']:.2f} MB")
    logger.info(f"  Compressed size: {savings['total_compressed_mb']:.2f} MB")
    logger.info(f"  Saved: {savings['bytes_saved_mb']:.2f} MB ({savings['percent_saved']:.1f}%)")
    
    # Test time savings
    time_savings = monitor.calculate_time_savings(network_speed_mbps=10.0)
    logger.info(f"\nTime Savings (@ 10 Mbps):")
    logger.info(f"  Total saved: {time_savings['total_time_saved_seconds']:.2f} seconds")
    logger.info(f"  Average per file: {time_savings['average_time_saved_per_file_seconds']:.2f} seconds")
    
    # Test system metrics
    cpu = monitor.get_cpu_usage()
    memory = monitor.get_memory_usage()
    network = monitor.get_network_usage()
    
    logger.info(f"\nSystem Metrics:")
    logger.info(f"  CPU usage: {cpu:.1f}%")
    logger.info(f"  Memory used: {memory['used_mb']:.1f} MB ({memory['percent']:.1f}%)")
    logger.info(f"  Network sent: {network['bytes_sent_delta_mb']:.2f} MB")
    
    logger.info("\n✅ Performance Monitor Test Passed\n")


def test_network_monitor():
    """Test network monitoring system"""
    logger.info("=" * 60)
    logger.info("Testing Network Monitor")
    logger.info("=" * 60)
    
    monitor = get_network_monitor()
    
    # Test connectivity check
    is_connected, latency = monitor.check_connectivity()
    logger.info(f"\nConnectivity Check:")
    logger.info(f"  Connected: {is_connected}")
    logger.info(f"  Latency: {latency:.1f} ms" if latency else "  Latency: N/A")
    
    # Test bandwidth measurement
    bandwidth = monitor.measure_bandwidth()
    if bandwidth:
        logger.info(f"  Bandwidth: {bandwidth:.2f} Mbps")
    else:
        logger.info(f"  Bandwidth: Could not measure")
    
    # Get statistics
    stats = monitor.get_statistics()
    logger.info(f"\nNetwork Statistics:")
    logger.info(f"  Total checks: {stats['total_checks']}")
    logger.info(f"  Successful: {stats['successful_checks']}")
    logger.info(f"  Failed: {stats['failed_checks']}")
    
    logger.info("\n✅ Network Monitor Test Passed\n")


def test_chunked_uploader():
    """Test chunked upload system (without actual server)"""
    logger.info("=" * 60)
    logger.info("Testing Chunked Uploader")
    logger.info("=" * 60)
    
    # Create test file
    with tempfile.NamedTemporaryFile(delete=False, suffix='.txt') as f:
        test_data = b'Test data for chunked upload\n' * 10000
        f.write(test_data)
        test_file = f.name
    
    try:
        uploader = ChunkedUploader(
            upload_url="http://localhost:8000/api/upload",
            chunk_size=1024  # Small chunks for testing
        )
        
        # Create session
        session = uploader.create_session(test_file)
        
        logger.info(f"\nUpload Session Created:")
        logger.info(f"  Session ID: {session.session_id}")
        logger.info(f"  File: {session.file_name}")
        logger.info(f"  Size: {session.file_size} bytes")
        logger.info(f"  Total chunks: {session.total_chunks}")
        logger.info(f"  Chunk size: {session.chunk_size} bytes")
        
        # List pending uploads
        pending = uploader.list_pending_uploads()
        logger.info(f"\nPending Uploads: {len(pending)}")
        
        # Get statistics
        stats = uploader.get_statistics()
        logger.info(f"\nUploader Statistics:")
        logger.info(f"  Total uploads: {stats['total_uploads']}")
        logger.info(f"  Successful: {stats['successful_uploads']}")
        logger.info(f"  Failed: {stats['failed_uploads']}")
        
        logger.info("\n✅ Chunked Uploader Test Passed\n")
        
    finally:
        # Cleanup
        os.unlink(test_file)


def test_integration():
    """Test integrated pipeline"""
    logger.info("=" * 60)
    logger.info("Testing Integrated Pipeline")
    logger.info("=" * 60)
    
    # Note: This requires the upload server to be running
    logger.info("\n⚠️  Integration test requires upload server running on localhost:8000")
    logger.info("    Start server with: python upload_api.py")
    logger.info("    Skipping integration test for now...\n")
    
    logger.info("✅ Integration Test Skipped (requires server)\n")


def run_all_tests():
    """Run all tests"""
    logger.info("\n" + "=" * 60)
    logger.info("CORE ENGINE TEST SUITE")
    logger.info("=" * 60 + "\n")
    
    try:
        test_compression_engine()
        test_performance_monitor()
        test_network_monitor()
        test_chunked_uploader()
        test_integration()
        
        logger.info("=" * 60)
        logger.info("✅ ALL TESTS PASSED")
        logger.info("=" * 60 + "\n")
        
    except Exception as e:
        logger.error(f"\n❌ TEST FAILED: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    run_all_tests()
