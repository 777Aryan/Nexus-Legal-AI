"""Initialize the private checkpoint schema using a server-side database URL."""

import os

from dotenv import load_dotenv
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import connect
from psycopg.rows import dict_row


def main():
    load_dotenv()
    with connect(
        os.environ["NEXUS_DATABASE_URL"], sslmode="require", connect_timeout=10,
        autocommit=True, prepare_threshold=None, row_factory=dict_row,
    ) as connection:
        connection.execute("CREATE SCHEMA IF NOT EXISTS nexus_memory")
        connection.execute("REVOKE ALL ON SCHEMA nexus_memory FROM PUBLIC")
        connection.execute("SET search_path TO nexus_memory")
        PostgresSaver(connection).setup()


if __name__ == "__main__":
    main()
