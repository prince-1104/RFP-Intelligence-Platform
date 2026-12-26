from alembic import context

from rfp.core.config import get_settings
from rfp.db.models import Base
from rfp.db.session import create_migration_engine

if context.is_offline_mode():
    context.configure(
        url=get_settings().migration_url.get_secret_value(),
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_migration_engine(get_settings())
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection, target_metadata=Base.metadata, compare_type=True
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
