#!/bin/bash
# Deploy the Claude AI Dev Kit Agent app.
# Handles: bundle deploy → source deploy → set user auth scopes (in that order)
#
# Usage: ./scripts/deploy.sh [--profile PROFILE]

set -e

PROFILE="${2:-stable-trvrmk}"
APP_NAME="claude-ai-devkit-agent"

echo "=== Deploying $APP_NAME (profile: $PROFILE) ==="

# Step 1: Bundle deploy (uploads files, manages app resource)
echo "[1/3] Bundle deploy..."
databricks bundle deploy --profile "$PROFILE"

# Step 2: Source code deploy (doesn't reset app config)
echo "[2/3] Source deploy..."
WORKSPACE_PATH=$(databricks apps get "$APP_NAME" --profile "$PROFILE" --output json | python3 -c "import json,sys; print(json.load(sys.stdin).get('default_source_code_path',''))")
if [ -z "$WORKSPACE_PATH" ]; then
    WORKSPACE_PATH="/Workspace/Users/ankit.yadav@databricks.com/.bundle/claude_ai_devkit_agent/dev/files"
fi
databricks apps deploy "$APP_NAME" --source-code-path "$WORKSPACE_PATH" --profile "$PROFILE"

# Step 3: Set user auth scopes (bundle deploy wipes these)
echo "[3/3] Setting user auth scopes..."
databricks apps update "$APP_NAME" --profile "$PROFILE" --json '{
  "user_api_scopes": [
    "sql",
    "catalog.catalogs:read",
    "catalog.schemas:read",
    "catalog.tables:read",
    "catalog.connections",
    "dashboards.genie",
    "serving.serving-endpoints",
    "vectorsearch.vector-search-indexes",
    "files.files"
  ]
}'

# Verify
SCOPES=$(databricks apps get "$APP_NAME" --profile "$PROFILE" --output json | python3 -c "import json,sys; print(len(json.load(sys.stdin).get('user_api_scopes',[])))")
echo ""
echo "=== Deploy complete ==="
echo "  App: $APP_NAME"
echo "  Scopes: $SCOPES user_api_scopes"
echo "  URL: $(databricks apps get "$APP_NAME" --profile "$PROFILE" --output json | python3 -c "import json,sys; print(json.load(sys.stdin).get('url',''))")"
