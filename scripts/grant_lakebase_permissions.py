"""
Grant Lakebase permissions to the app's service principal.

Usage:
    uv run python scripts/grant_lakebase_permissions.py <SP_CLIENT_ID> \
        --project <lakebase-project> --branch production
"""

import argparse
import logging
import sys

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description="Grant Lakebase permissions to app SP")
    parser.add_argument("sp_client_id", help="Service Principal client ID")
    parser.add_argument("--project", required=True, help="Lakebase project ID")
    parser.add_argument("--branch", default="production", help="Lakebase branch")
    args = parser.parse_args()

    try:
        from databricks.sdk import WorkspaceClient

        w = WorkspaceClient()
        endpoint = f"projects/{args.project}/branches/{args.branch}/endpoints/primary"

        logger.info(f"Granting permissions to SP {args.sp_client_id}")

        # Create OAuth role for the service principal
        try:
            cred = w.postgres.generate_database_credential(endpoint=endpoint)
            logger.info("Generated database credential successfully")
        except Exception as e:
            logger.warning(f"Credential generation: {e}")

        # Grant PostgreSQL permissions via SQL
        try:
            from databricks_ai_bridge.lakebase import LakebaseClient

            lb = LakebaseClient(endpoint)
            schemas = ["ai_chatbot", "drizzle", "public"]
            for schema in schemas:
                try:
                    lb.grant(
                        principal=args.sp_client_id,
                        principal_type="SERVICE_PRINCIPAL",
                        securable_type="schema",
                        securable_name=schema,
                        privileges=["ALL"],
                    )
                    logger.info(f"Granted ALL on schema {schema}")
                except Exception as e:
                    logger.warning(f"Grant on {schema}: {e}")
        except ImportError:
            logger.info("databricks_ai_bridge not available — grant permissions manually")
            logger.info(
                f"Run in Lakebase SQL:\n"
                f"  SELECT databricks_create_role('{args.sp_client_id}', 'SERVICE_PRINCIPAL');\n"
                f"  GRANT CREATE ON DATABASE databricks_postgres TO \"{args.sp_client_id}\";\n"
                f"  CREATE SCHEMA IF NOT EXISTS ai_chatbot;\n"
                f"  GRANT ALL PRIVILEGES ON SCHEMA ai_chatbot TO \"{args.sp_client_id}\";\n"
            )

    except Exception as e:
        logger.error(f"Failed to grant permissions: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
