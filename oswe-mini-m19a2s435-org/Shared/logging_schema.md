# Structured Logging Schema

Each log entry JSON fields:
- timestamp: ISO8601
- level: INFO/WARN/ERROR
- request_id: UUID (correlates API call)
- appointment_id: UUID (if applicable)
- idempotency_key: string (if provided)
- message: human-readable message
- component: service name
- error: optional error structure:
  - type
  - message
  - stack

Example:
{
  "timestamp": "2025-12-01T12:34:56Z",
  "level": "INFO",
  "request_id": "...",
  "appointment_id": "...",
  "idempotency_key": "...",
  "message": "Appointment created",
  "component": "appointment_service"
}
