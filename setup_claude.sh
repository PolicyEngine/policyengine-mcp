#!/bin/bash
# Setup script for PolicyEngine MCP server with Claude Code

echo "PolicyEngine MCP Server Setup for Claude Code"
echo "============================================="
echo

# Get the absolute path to policyengine.py
POLICYENGINE_PATH="$(cd "$(dirname "$0")/../policyengine.py" && pwd)"

# Check if policyengine.py exists
if [ ! -d "$POLICYENGINE_PATH/src" ]; then
    echo "Error: policyengine.py not found at $POLICYENGINE_PATH"
    echo "Please ensure policyengine.py is in the parent directory"
    exit 1
fi

# Check if POLICYENGINE_DB_PASSWORD is set
if [ -z "$POLICYENGINE_DB_PASSWORD" ]; then
    echo "Enter your PolicyEngine database password:"
    read -s POLICYENGINE_DB_PASSWORD
    echo
fi

# Install the MCP server
echo "Installing PolicyEngine MCP server..."
pip install -e .

# Add to Claude Code
echo "Adding to Claude Code..."
claude mcp add policyengine \
  --env POLICYENGINE_DB_PASSWORD="$POLICYENGINE_DB_PASSWORD" \
  --env PYTHONPATH="$POLICYENGINE_PATH/src" \
  -- python -m policyengine_mcp.server

echo
echo "Setup complete! The PolicyEngine MCP server is now available in Claude Code."
echo "You can test it by asking Claude to 'connect to the PolicyEngine database'."