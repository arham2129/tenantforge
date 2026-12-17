from alembic import context
from sqlalchemy import create_engine
from app.settings import url

with create_engine(url(True)).connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
