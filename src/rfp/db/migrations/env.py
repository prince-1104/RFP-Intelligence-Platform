from alembic import context

from rfp.core.config import get_settings
from rfp.db.platform_models import Tenant
from rfp.db.session import create_migration_engine

# Importing a platform model also registers the platform tables on the shared Base.
metadata = Tenant.metadata

if context.is_offline_mode():
    context.configure(
        url=get_settings().migration_url.get_secret_value(),
        target_metadata=metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_migration_engine(get_settings())
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=metadata, compare_type=True)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
