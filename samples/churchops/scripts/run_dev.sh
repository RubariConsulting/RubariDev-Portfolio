#!/usr/bin/env bash

# Simple dev runner for ChurchOps backend

cd "$(dirname "$0")/../backend" || exit 1

# Activate venv if it exists
if [ -d ".venv" ]; then
  source .venv/bin/activate
fi

export FLASK_ENV=development
export SECRET_KEY="change-this-in-prod"

python app.py
