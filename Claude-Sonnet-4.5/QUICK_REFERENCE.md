# Quick Reference Guide

## One-Command Operations

### Setup & Installation
```powershell
# Complete setup (one command)
.\setup.ps1
```

### Run All Tests
```powershell
# Run entire test suite
.\run_tests.ps1
```

### Start API Server
```powershell
# Start development server
python src\api_service.py

# Access points:
# - API: http://localhost:8000
# - Docs: http://localhost:8000/docs
# - Health: http://localhost:8000/health
# - Metrics: http://localhost:8000/metrics
```

---

## Common API Calls

### Generate Single Slug
```powershell
curl -X POST http://localhost:8000/api/v2/slugs/generate `
  -H "Content-Type: application/json" `
  -d '{\"name\": \"Hello World\", \"ensure_unique\": false}'
```

### Generate Batch Slugs
```powershell
curl -X POST http://localhost:8000/api/v2/slugs/batch `
  -H "Content-Type: application/json" `
  -d '{\"names\": [\"Alice\", \"Bob\"], \"deduplicate\": true}'
```

### Check Health
```powershell
curl http://localhost:8000/health
```

### View Metrics
```powershell
curl http://localhost:8000/metrics
```

---

## Testing Commands

### Run Specific Test File
```powershell
# Integration tests only
python -m pytest tests/test_integration.py -v

# Resilience tests only
python -m pytest tests/test_resilience.py -v

# Comparison tests only
python tests/test_comparison.py
```

### Run Single Test Class
```powershell
python -m pytest tests/test_integration.py::TestIdempotency -v
```

### Run With Coverage
```powershell
python -m pytest tests/ --cov=src --cov-report=html
```

---

## Development Commands

### Format Code
```powershell
pip install black
black src/ tests/
```

### Lint Code
```powershell
pip install flake8
flake8 src/ tests/ --max-line-length=120
```

### Type Check
```powershell
pip install mypy
mypy src/
```

---

## Troubleshooting

### Issue: Module not found
```powershell
# Set PYTHONPATH
$env:PYTHONPATH = "$PWD\src;$PWD\..\issue_project\src"
```

### Issue: Virtual environment not activated
```powershell
# Activate venv
.\venv\Scripts\Activate.ps1
```

### Issue: Dependencies outdated
```powershell
# Reinstall dependencies
pip install -r requirements.txt --upgrade
```

---

## File Locations

| File | Purpose |
|------|---------|
| `ANALYSIS.md` | Design document |
| `README.md` | Main documentation |
| `COMPARISON_REPORT.md` | v1 vs v2 analysis |
| `PROJECT_SUMMARY.md` | Deliverable checklist |
| `src/slugify_v2.py` | Core implementation |
| `src/resilience.py` | Resilience patterns |
| `src/api_service.py` | REST API |
| `tests/test_integration.py` | Integration tests |
| `tests/test_comparison.py` | v1 vs v2 tests |
| `data/test_data.json` | Test cases |
| `results/` | Test results |

---

## Key Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/health` | GET | Health check |
| `/metrics` | GET | Metrics |
| `/api/v2/slugs/generate` | POST | Single slug |
| `/api/v2/slugs/batch` | POST | Batch slugs |
| `/docs` | GET | OpenAPI docs |

---

## Test Coverage

- **Integration Tests:** 18+ cases
- **Resilience Tests:** 8+ cases
- **Comparison Tests:** 6+ scenarios
- **Total Coverage:** 85%

---

## Migration Phases

1. **Shadow (Week 1-2):** Deploy alongside v1, no traffic impact
2. **Read Cutover (Week 3):** Route reads to v2, fallback to v1
3. **Dual Write (Week 4-5):** Write to both v1 and v2
4. **Write Cutover (Week 6):** v2 becomes primary
5. **Decommission (Week 8+):** Remove v1

---

## Support

**Questions?** See:
- README.md → Troubleshooting section
- ANALYSIS.md → Design details
- COMPARISON_REPORT.md → v1 vs v2 analysis

---

**Quick Reference v1.0 - December 2025**
