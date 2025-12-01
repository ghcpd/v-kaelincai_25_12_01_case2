"""
Resilience Patterns Integration Tests

Tests for retry, circuit breaker, timeout, and other resilience patterns.
"""
import pytest
import asyncio
import time
from unittest.mock import Mock, patch

from resilience import (
    with_retry,
    with_timeout,
    with_circuit_breaker,
    db_circuit_breaker,
    idempotent,
    idempotency_store,
    CompensationContext,
    TimeoutError,
    metrics
)


class TestRetryPattern:
    """Test 2: Retry with Exponential Backoff"""
    
    def setup_method(self):
        """Reset state before each test"""
        metrics.reset()
    
    def test_retry_success_after_failures(self):
        """Should succeed after transient failures"""
        attempt_count = [0]
        
        @with_retry(max_attempts=3, min_wait=0.1, max_wait=1.0, exceptions=(ConnectionError,))
        def flaky_operation():
            attempt_count[0] += 1
            if attempt_count[0] < 3:
                raise ConnectionError("Transient failure")
            return "success"
        
        start = time.time()
        result = flaky_operation()
        duration = time.time() - start
        
        assert result == "success"
        assert attempt_count[0] == 3
        assert duration >= 0.1  # At least one retry delay
        print(f"✓ Retry succeeded after {attempt_count[0]} attempts in {duration:.2f}s")
    
    def test_retry_exhausted(self):
        """Should raise after max attempts exhausted"""
        from tenacity import RetryError
        attempt_count = [0]
        
        @with_retry(max_attempts=3, min_wait=0.01, max_wait=0.1, exceptions=(ValueError,))
        def always_fails():
            attempt_count[0] += 1
            raise ValueError("Permanent failure")
        
        with pytest.raises(RetryError):
            always_fails()
        
        assert attempt_count[0] == 3
        print(f"✓ Retry exhausted after {attempt_count[0]} attempts")


class TestTimeoutPattern:
    """Test 3: Timeout Propagation"""
    
    @pytest.mark.asyncio
    async def test_timeout_enforcement(self):
        """Operation should timeout after specified duration"""
        
        async def slow_operation():
            await asyncio.sleep(10)  # Sleeps for 10s
            return "completed"
        
        start = time.time()
        with pytest.raises(TimeoutError, match="exceeded"):
            await with_timeout(slow_operation, timeout_seconds=0.5)
        
        duration = time.time() - start
        assert duration < 1.0  # Should timeout well before 10s
        print(f"✓ Timeout enforced in {duration:.2f}s")
    
    @pytest.mark.asyncio
    async def test_operation_completes_before_timeout(self):
        """Fast operations should complete normally"""
        
        async def fast_operation():
            await asyncio.sleep(0.1)
            return "completed"
        
        result = await with_timeout(fast_operation, timeout_seconds=1.0)
        assert result == "completed"
        print("✓ Fast operation completed before timeout")


class TestCircuitBreakerPattern:
    """Test 3: Circuit Breaker"""
    
    def setup_method(self):
        """Reset circuit breaker state"""
        db_circuit_breaker._failure_count = 0
        db_circuit_breaker._opened = None
        # Close the circuit breaker (use method, not internal state)
        db_circuit_breaker.close()
    
    def test_circuit_opens_after_failures(self):
        """Circuit should open after threshold failures"""
        from pybreaker import CircuitBreakerError
        
        @with_circuit_breaker(db_circuit_breaker)
        def failing_db_call():
            raise ConnectionError("DB unavailable")
        
        # First 4 failures should pass through (circuit stays closed)
        for i in range(4):
            with pytest.raises(ConnectionError):
                failing_db_call()
        
        # 5th call trips the circuit (opens it and raises CircuitBreakerError)
        with pytest.raises(CircuitBreakerError):
            failing_db_call()
        
        # Subsequent calls should fail fast with circuit open
        with pytest.raises(CircuitBreakerError):
            failing_db_call()
        
        print(f"✓ Circuit opened after 5 failures, state: {db_circuit_breaker.current_state}")
    
    def test_circuit_allows_probe_after_timeout(self):
        """Circuit should enter half-open state after cooldown"""
        from pybreaker import CircuitBreakerError
        
        # Configure short timeout for testing
        db_circuit_breaker._reset_timeout = 0.5
        
        @with_circuit_breaker(db_circuit_breaker)
        def db_call(should_fail=True):
            if should_fail:
                raise ConnectionError("DB unavailable")
            return "success"
        
        # Trip the circuit (4 failures through, 5th opens it)
        for i in range(4):
            with pytest.raises(ConnectionError):
                db_call(should_fail=True)
        
        # 5th call opens the circuit
        with pytest.raises(CircuitBreakerError):
            db_call(should_fail=True)
        
        # Wait for cooldown
        time.sleep(0.6)
        
        # Next call should be allowed (half-open probe)
        result = db_call(should_fail=False)
        assert result == "success"
        print(f"✓ Circuit allowed probe after cooldown")


class TestIdempotencyPattern:
    """Test idempotent decorator"""
    
    def setup_method(self):
        """Reset idempotency store"""
        idempotency_store.clear()
    
    def test_idempotent_caches_result(self):
        """Idempotent function should return cached result"""
        execution_count = [0]
        
        @idempotent(lambda req_id: req_id)
        def expensive_operation(req_id):
            execution_count[0] += 1
            return f"result-{req_id}"
        
        # First call executes
        result1 = expensive_operation("req-123")
        assert result1 == "result-req-123"
        assert execution_count[0] == 1
        
        # Second call returns cached result
        result2 = expensive_operation("req-123")
        assert result2 == "result-req-123"
        assert execution_count[0] == 1  # Not executed again
        
        # Different request ID executes
        result3 = expensive_operation("req-456")
        assert result3 == "result-req-456"
        assert execution_count[0] == 2
        
        print(f"✓ Idempotency cache working, executions: {execution_count[0]}")


class TestCompensationPattern:
    """Test Saga compensation pattern"""
    
    def test_no_compensation_on_success(self):
        """Compensations should not run if no exception"""
        compensations_run = []
        
        with CompensationContext() as saga:
            saga.add_compensation(lambda: compensations_run.append(1))
            saga.add_compensation(lambda: compensations_run.append(2))
            # No exception raised
        
        assert len(compensations_run) == 0
        print("✓ No compensation on success")
    
    def test_partial_compensation_failure_handling(self):
        """Should log but continue if compensation fails"""
        compensations_run = []
        
        with pytest.raises(Exception):
            with CompensationContext() as saga:
                saga.add_compensation(lambda: compensations_run.append(1))
                saga.add_compensation(lambda: 1/0)  # This compensation will fail
                saga.add_compensation(lambda: compensations_run.append(3))
                raise Exception("Trigger compensation")
        
        # First and third compensations should run
        # Second fails but doesn't stop the rest
        assert 3 in compensations_run
        assert 1 in compensations_run
        print(f"✓ Partial compensation handled: {compensations_run}")


class TestMetricsCollection:
    """Test metrics collection"""
    
    def setup_method(self):
        """Reset metrics"""
        metrics.reset()
    
    def test_counter_increment(self):
        """Counters should increment correctly"""
        metrics.increment("test_counter")
        metrics.increment("test_counter")
        metrics.increment("test_counter", value=3)
        
        assert metrics.get_counter("test_counter") == 5
        print(f"✓ Counter: {metrics.get_counter('test_counter')}")
    
    def test_histogram_recording(self):
        """Histograms should record values"""
        metrics.observe("latency_ms", 10)
        metrics.observe("latency_ms", 20)
        metrics.observe("latency_ms", 15)
        metrics.observe("latency_ms", 50)
        metrics.observe("latency_ms", 100)
        
        stats = metrics.get_histogram_stats("latency_ms")
        assert stats["count"] == 5
        assert stats["min"] == 10
        assert stats["max"] == 100
        assert stats["p50"] == 20
        
        print(f"✓ Histogram stats: {stats}")


class TestCombinedPatterns:
    """Test combinations of resilience patterns"""
    
    def setup_method(self):
        """Reset state"""
        idempotency_store.clear()
        metrics.reset()
    
    def test_idempotent_with_retry(self):
        """Idempotency should work with retry"""
        execution_count = [0]
        
        @idempotent(lambda req_id: req_id)
        @with_retry(max_attempts=3, min_wait=0.01, max_wait=0.1, exceptions=(ValueError,))
        def operation(req_id):
            execution_count[0] += 1
            if execution_count[0] < 2:
                raise ValueError("Transient failure")
            return f"result-{req_id}"
        
        # First call: retries then succeeds
        result1 = operation("req-123")
        assert result1 == "result-req-123"
        first_execution_count = execution_count[0]
        
        # Second call: cached, no retry needed
        result2 = operation("req-123")
        assert result2 == "result-req-123"
        assert execution_count[0] == first_execution_count  # No additional executions
        
        print(f"✓ Idempotent + Retry: {execution_count[0]} executions")


# Test runner
if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short", "-s"])
