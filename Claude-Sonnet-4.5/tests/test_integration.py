"""
Integration Tests for Slugification Service v2

Tests cover all resilience patterns and edge cases identified in analysis.
"""
import pytest
import re
from datetime import datetime

from slugify_v2 import (
    slugify_name,
    batch_slugify,
    validate_name,
    normalize_unicode,
    generate_idempotency_key,
    SlugValidationError,
    SlugGenerationError
)
from resilience import (
    idempotency_store,
    metrics,
    CompensationContext
)


class TestIdempotency:
    """Test 1: Idempotency Validation"""
    
    def setup_method(self):
        """Reset state before each test"""
        idempotency_store.clear()
        metrics.reset()
    
    def test_same_input_produces_same_slug(self):
        """Same input should always produce same slug when ensure_unique=False"""
        name = "Test User"
        
        # Generate slug 3 times
        slug1 = slugify_name(name, ensure_unique=False, request_id="test-1")
        slug2 = slugify_name(name, ensure_unique=False, request_id="test-1")
        slug3 = slugify_name(name, ensure_unique=False, request_id="test-1")
        
        # All should be identical
        assert slug1 == slug2 == slug3 == "test-user"
        print(f"✓ Idempotency validated: {slug1}")
    
    def test_idempotency_key_generation(self):
        """Idempotency keys should be deterministic"""
        key1 = generate_idempotency_key("req-123", "Test Name", False)
        key2 = generate_idempotency_key("req-123", "Test Name", False)
        key3 = generate_idempotency_key("req-456", "Test Name", False)
        
        assert key1 == key2
        assert key1 != key3
        print(f"✓ Idempotency key consistent: {key1[:16]}...")
    
    def test_batch_slugify_deterministic(self):
        """Batch processing should be deterministic"""
        names = ["Alice", "Bob", "Alice"]
        
        batch1 = batch_slugify(names, ensure_unique=False, deduplicate=True)
        batch2 = batch_slugify(names, ensure_unique=False, deduplicate=True)
        
        assert batch1 == batch2
        assert batch1["Alice"] == "alice"
        assert len(set(batch1.values())) == 2  # Only 2 unique slugs
        print(f"✓ Batch idempotency validated: {batch1}")


class TestUnicodeNormalization:
    """Test 6: Unicode Normalization and Character Set Validation"""
    
    def test_nfc_nfd_equivalence(self):
        """NFC and NFD forms should produce same slug"""
        # Café in NFC (composed form)
        nfc = "Café"
        # Café in NFD (decomposed form)
        nfd = "Cafe\u0301"
        
        slug_nfc = slugify_name(nfc, ensure_unique=False)
        slug_nfd = slugify_name(nfd, ensure_unique=False)
        
        assert slug_nfc == slug_nfd == "cafe"
        print(f"✓ Unicode normalization: NFC='{nfc}' NFD='{nfd}' → '{slug_nfc}'")
    
    def test_mathematical_alphanumeric(self):
        """Mathematical alphanumeric symbols should normalize to ASCII"""
        fancy = "𝓗𝓮𝓵𝓵𝓸"
        slug = slugify_name(fancy, ensure_unique=False)
        
        # Should normalize to plain ASCII
        assert slug == "hello"
        print(f"✓ Math symbols normalized: '{fancy}' → '{slug}'")
    
    def test_zero_width_space_rejected(self):
        """Zero-width spaces should be rejected"""
        with pytest.raises(SlugValidationError, match="invalid control characters"):
            slugify_name("\u200BHello", ensure_unique=False)
        print("✓ Zero-width space rejected")
    
    def test_control_characters_rejected(self):
        """Control characters should be rejected"""
        with pytest.raises(SlugValidationError, match="invalid control characters"):
            slugify_name("Test\x00Name", ensure_unique=False)
        print("✓ Control characters rejected")


class TestInputValidation:
    """Test input validation edge cases"""
    
    def test_empty_name_rejected(self):
        """Empty names should be rejected"""
        with pytest.raises(SlugValidationError, match="empty"):
            slugify_name("", ensure_unique=False)
        print("✓ Empty name rejected")
    
    def test_whitespace_only_rejected(self):
        """Whitespace-only names should be rejected"""
        with pytest.raises(SlugValidationError, match="empty or whitespace"):
            slugify_name("   ", ensure_unique=False)
        print("✓ Whitespace-only rejected")
    
    def test_max_length_validation(self):
        """Names exceeding 255 characters should be rejected"""
        long_name = "a" * 256
        with pytest.raises(SlugValidationError, match="maximum length"):
            slugify_name(long_name, ensure_unique=False)
        print("✓ Max length validation working")
    
    def test_special_characters_sanitized(self):
        """Special characters should be converted to hyphens"""
        slug = slugify_name("Test!!!User@@@Name###", ensure_unique=False)
        assert slug == "test-user-name"
        print(f"✓ Special chars sanitized: 'Test!!!User@@@Name###' → '{slug}'")


class TestBatchProcessing:
    """Test batch processing with deduplication"""
    
    def setup_method(self):
        """Reset state before each test"""
        idempotency_store.clear()
        metrics.reset()
    
    def test_batch_deduplication(self):
        """Duplicate names in batch should get same slug"""
        names = ["Hello World", "Hello World", "Another Name"]
        results = batch_slugify(names, ensure_unique=False, deduplicate=True)
        
        # Results is a dict with name -> slug mapping
        # With deduplication, duplicate input names map to same slug
        assert "Hello World" in results
        assert "Another Name" in results
        assert results["Hello World"] == "hello-world"
        assert results["Another Name"] == "another-name"
        
        # Should have 2 unique slugs (Hello World appears twice but same slug)
        assert len(set(results.values())) == 2
        print(f"✓ Batch deduplication: {results}")
    
    def test_batch_without_deduplication(self):
        """Without deduplication, duplicates processed independently"""
        names = ["Test", "Test"]
        results = batch_slugify(names, ensure_unique=False, deduplicate=False)
        
        # Returns list of tuples when deduplicate=False
        assert len(results) == 2
        assert all(slug == "test" for name, slug in results)
        print(f"✓ Batch without dedup: {results}")
    
    def test_batch_with_unique_slugs(self):
        """Batch with ensure_unique should generate different suffixes"""
        names = ["User", "User", "User"]
        results = batch_slugify(names, ensure_unique=True, deduplicate=False)
        
        # Returns list of tuples when deduplicate=False
        assert len(results) == 3
        slugs = [slug for name, slug in results]
        
        # All should have different suffixes
        assert len(set(slugs)) == 3, f"Expected 3 unique slugs, got {len(set(slugs))}: {slugs}"
        
        # All should start with "user-"
        for slug in slugs:
            assert slug.startswith("user-")
            assert re.match(r"user-\d{3}", slug)
        
        print(f"✓ Batch unique slugs: {slugs}")


class TestCompensation:
    """Test 4: Saga Compensation (Batch Partial Failure)"""
    
    def test_compensation_on_validation_failure(self):
        """Compensation should rollback on validation error"""
        executed_operations = []
        
        with pytest.raises(SlugValidationError):
            with CompensationContext() as saga:
                # Operation 1: Success
                slug1 = slugify_name("Valid1", ensure_unique=False)
                executed_operations.append(slug1)
                saga.add_compensation(lambda: executed_operations.remove(slug1))
                
                # Operation 2: Success
                slug2 = slugify_name("Valid2", ensure_unique=False)
                executed_operations.append(slug2)
                saga.add_compensation(lambda: executed_operations.remove(slug2))
                
                # Operation 3: Failure (validation error)
                slugify_name("", ensure_unique=False)  # Empty name fails
        
        # After exception, compensations should have run
        assert len(executed_operations) == 0  # All rolled back
        print("✓ Compensation executed on failure")
    
    def test_compensation_execution_order(self):
        """Compensations should execute in reverse order"""
        execution_log = []
        
        with pytest.raises(Exception):
            with CompensationContext() as saga:
                saga.add_compensation(lambda: execution_log.append("rollback-1"))
                saga.add_compensation(lambda: execution_log.append("rollback-2"))
                saga.add_compensation(lambda: execution_log.append("rollback-3"))
                raise Exception("Test failure")
        
        # Should execute in reverse: 3, 2, 1
        assert execution_log == ["rollback-3", "rollback-2", "rollback-1"]
        print(f"✓ Compensation order: {execution_log}")


class TestDeterministicBehavior:
    """Test deterministic behavior across edge cases"""
    
    def test_multiple_spaces_collapsed(self):
        """Multiple spaces should collapse to single hyphen"""
        slug = slugify_name("Multiple   Spaces   Between", ensure_unique=False)
        assert slug == "multiple-spaces-between"
        print(f"✓ Spaces collapsed: '{slug}'")
    
    def test_leading_trailing_whitespace(self):
        """Leading/trailing whitespace should be trimmed"""
        slug = slugify_name("  Leading and Trailing  ", ensure_unique=False)
        assert slug == "leading-and-trailing"
        print(f"✓ Whitespace trimmed: '{slug}'")
    
    def test_camelcase_conversion(self):
        """CamelCase should convert to lowercase"""
        slug = slugify_name("CamelCaseExample", ensure_unique=False)
        assert slug == "camelcaseexample"
        print(f"✓ CamelCase converted: '{slug}'")
    
    def test_unique_suffix_pattern(self):
        """Unique slugs should match expected pattern"""
        slug = slugify_name("Test", ensure_unique=True, suffix="abc12345")
        assert re.match(r"test-[a-f0-9]{8}", slug)
        print(f"✓ Unique slug pattern: '{slug}'")


class TestMetrics:
    """Test metrics collection"""
    
    def setup_method(self):
        """Reset metrics before each test"""
        metrics.reset()
    
    def test_metrics_tracking(self):
        """Metrics should be tracked correctly"""
        # Generate some slugs
        slugify_name("Test1", ensure_unique=False)
        slugify_name("Test2", ensure_unique=False)
        batch_slugify(["A", "B", "C"], ensure_unique=False)
        
        # Metrics should be recorded
        assert metrics.counters.get("slugs_generated", 0) > 0
        print(f"✓ Metrics tracked: {metrics.counters}")


# Test runner with detailed output
if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short", "-s"])
