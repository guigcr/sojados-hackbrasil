from alembic import context

from sojarag.db import Base

connection = context.config.attributes.get("connection")
if connection is None:
    from sojarag.config import Settings
    from sojarag.db import engine

    with engine(Settings()).connect() as connection:
        context.configure(
            connection=connection, target_metadata=Base.metadata, render_as_batch=True
        )
        with context.begin_transaction():
            context.run_migrations()
else:
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
