#!/usr/bin/env bash
# Setup script for local development (Linux/WSL; on Windows use the equivalent powershell)
python -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
