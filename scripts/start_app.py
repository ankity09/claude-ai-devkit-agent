"""
Process manager — starts backend (AgentServer) and frontend (e2e-chatbot-app-next).

Follows the same pattern as the mfg-epl-lakebase-ai-memory reference app:
1. Clone e2e-chatbot-app-next from GitHub if not present
2. Set API_PROXY for frontend -> backend communication
3. Resolve Lakebase PG env vars for frontend chat history persistence
4. Start backend (uv run start-server)
5. Build and start frontend (npm install && npm run build && npm run start)
6. Monitor both processes
"""

import logging
import os
import subprocess
import sys
import time

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

FRONTEND_DIR = "e2e-chatbot-app-next"
FRONTEND_REPO = "https://github.com/databricks/app-templates.git"
BACKEND_PORT = 8000
FRONTEND_PORT = 3000


def _is_databricks_app() -> bool:
    return bool(os.environ.get("DATABRICKS_APP_NAME"))


def _resolve_lakebase_pg_env():
    """Resolve Lakebase Postgres connection env vars for the frontend."""
    if os.environ.get("PGHOST") or os.environ.get("POSTGRES_URL"):
        logger.info("PG env vars already set, skipping resolution")
        return

    endpoint = os.environ.get("LAKEBASE_AUTOSCALING_ENDPOINT", "")
    project = os.environ.get("LAKEBASE_AUTOSCALING_PROJECT", "")
    branch = os.environ.get("LAKEBASE_AUTOSCALING_BRANCH", "production")

    if not endpoint and not project:
        logger.info("No Lakebase config found — frontend will run without persistence")
        return

    try:
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient()

        if endpoint:
            ep = w.postgres.get_endpoint(name=endpoint)
        elif project:
            full = f"projects/{project}/branches/{branch}/endpoints/primary"
            ep = w.postgres.get_endpoint(name=full)
        else:
            return

        host = None
        if hasattr(ep, "allowed_ip_addresses") and ep.allowed_ip_addresses:
            host = ep.allowed_ip_addresses[0]
        elif hasattr(ep, "host"):
            host = ep.host
        elif hasattr(ep, "read_write_dns"):
            host = ep.read_write_dns

        if host:
            os.environ["PGHOST"] = host
            os.environ["PGDATABASE"] = "databricks_postgres"
            os.environ["PGSSLMODE"] = "require"

            # Resolve PGUSER from SP credentials or CLI
            client_id = os.environ.get("DATABRICKS_CLIENT_ID", "")
            if client_id:
                os.environ["PGUSER"] = client_id
            logger.info(f"Lakebase PG resolved: host={host}")
        else:
            logger.warning("Could not resolve Lakebase endpoint host")

    except Exception as e:
        logger.warning(f"Could not resolve Lakebase PG env: {e}")


def clone_frontend():
    """Clone e2e-chatbot-app-next from Databricks app-templates repo."""
    if os.path.isdir(FRONTEND_DIR):
        logger.info(f"Frontend directory '{FRONTEND_DIR}' already exists")
        return

    logger.info("Cloning e2e-chatbot-app-next from app-templates repo...")
    try:
        subprocess.run(["git", "init", "_app_templates_tmp"], check=True)
        subprocess.run(
            ["git", "-C", "_app_templates_tmp", "remote", "add", "origin", FRONTEND_REPO],
            check=True,
        )
        subprocess.run(
            ["git", "-C", "_app_templates_tmp", "config", "core.sparseCheckout", "true"],
            check=True,
        )
        os.makedirs("_app_templates_tmp/.git/info", exist_ok=True)
        with open("_app_templates_tmp/.git/info/sparse-checkout", "w") as f:
            f.write(f"{FRONTEND_DIR}\n")
        subprocess.run(
            ["git", "-C", "_app_templates_tmp", "pull", "--depth=1", "origin", "main"],
            check=True,
            timeout=120,
        )
        os.rename(f"_app_templates_tmp/{FRONTEND_DIR}", FRONTEND_DIR)
        subprocess.run(["rm", "-rf", "_app_templates_tmp"])
        logger.info("Frontend cloned successfully")
    except Exception as e:
        logger.error(f"Failed to clone frontend: {e}")
        # Try fallback: full clone
        try:
            subprocess.run(["rm", "-rf", "_app_templates_tmp"])
            subprocess.run(
                ["git", "clone", "--depth=1", FRONTEND_REPO, "_app_templates_tmp"],
                check=True,
                timeout=180,
            )
            os.rename(f"_app_templates_tmp/{FRONTEND_DIR}", FRONTEND_DIR)
            subprocess.run(["rm", "-rf", "_app_templates_tmp"])
            logger.info("Frontend cloned via full clone fallback")
        except Exception as e2:
            logger.error(f"Fallback clone also failed: {e2}")
            raise


def start_backend():
    """Start the FastAPI backend via uvicorn."""
    logger.info("Starting backend on port 8000...")
    return subprocess.Popen(
        [
            "uv", "run", "uvicorn",
            "agent_server.start_server:app",
            "--host", "0.0.0.0",
            "--port", str(BACKEND_PORT),
        ],
        stdout=sys.stdout,
        stderr=sys.stderr,
    )


def start_frontend():
    """Build and start the frontend."""
    logger.info("Installing frontend dependencies...")
    subprocess.run(
        ["npm", "install"],
        cwd=FRONTEND_DIR,
        check=True,
        timeout=300,
    )

    logger.info("Building frontend...")
    subprocess.run(
        ["npm", "run", "build"],
        cwd=FRONTEND_DIR,
        check=True,
        timeout=300,
    )

    # Resolve Lakebase PG AFTER build but BEFORE start
    _resolve_lakebase_pg_env()

    logger.info("Starting frontend...")
    env = {**os.environ, "PORT": str(FRONTEND_PORT)}
    return subprocess.Popen(
        ["npm", "run", "start"],
        cwd=FRONTEND_DIR,
        env=env,
        stdout=sys.stdout,
        stderr=sys.stderr,
    )


MAX_RESTART_ATTEMPTS = 3
RESTART_BACKOFF_BASE = 2  # seconds


def main():
    # Set API_PROXY for frontend -> backend communication
    os.environ["API_PROXY"] = f"http://localhost:{BACKEND_PORT}/invocations"

    # Clone frontend if needed
    clone_frontend()

    # Start backend
    backend = start_backend()

    # Wait for backend to start
    logger.info("Waiting for backend to start...")
    time.sleep(5)

    if backend.poll() is not None:
        logger.error(f"Backend exited with code {backend.returncode}")
        sys.exit(1)

    # Start frontend
    frontend = start_frontend()

    logger.info("Both frontend and backend are starting...")

    # Monitor both processes with restart logic
    restart_counts = {"backend": 0, "frontend": 0}

    try:
        while True:
            if backend.poll() is not None:
                restart_counts["backend"] += 1
                if restart_counts["backend"] > MAX_RESTART_ATTEMPTS:
                    logger.error(f"Backend crashed {MAX_RESTART_ATTEMPTS} times, giving up")
                    frontend.terminate()
                    sys.exit(backend.returncode or 1)
                wait_time = RESTART_BACKOFF_BASE ** restart_counts["backend"]
                logger.warning(
                    f"Backend exited (code {backend.returncode}), "
                    f"restart {restart_counts['backend']}/{MAX_RESTART_ATTEMPTS} in {wait_time}s"
                )
                time.sleep(wait_time)
                backend = start_backend()

            if frontend.poll() is not None:
                restart_counts["frontend"] += 1
                if restart_counts["frontend"] > MAX_RESTART_ATTEMPTS:
                    logger.error(f"Frontend crashed {MAX_RESTART_ATTEMPTS} times, giving up")
                    backend.terminate()
                    sys.exit(frontend.returncode or 1)
                wait_time = RESTART_BACKOFF_BASE ** restart_counts["frontend"]
                logger.warning(
                    f"Frontend exited (code {frontend.returncode}), "
                    f"restart {restart_counts['frontend']}/{MAX_RESTART_ATTEMPTS} in {wait_time}s"
                )
                time.sleep(wait_time)
                frontend = start_frontend()

            # Reset counters after 5 min of stability
            time.sleep(2)
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        backend.terminate()
        frontend.terminate()


if __name__ == "__main__":
    main()
