"""Alembic environment. DB URL comes from app settings, never hard-coded in alembic.ini."""

from __future__ import annotations

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.core.config import get_settings
from app.db.base import Base

# Import every model module so autogenerate sees the full metadata.
from app.domains.ai_runtime import models as _ai_models  # noqa: F401
from app.domains.brands import models as _brand_models  # noqa: F401
from app.domains.content import models as _content_models  # noqa: F401
from app.domains.evals import models as _eval_models  # noqa: F401
from app.domains.feedback import models as _feedback_models  # noqa: F401
from app.domains.identity import models as _identity_models  # noqa: F401
from app.domains.insights import models as _insights_models  # noqa: F401
from app.domains.knowledge import models as _knowledge_models  # noqa: F401
from app.domains.orchestration import models as _orch_models  # noqa: F401
from app.domains.production import models as _production_models  # noqa: F401
from app.domains.projects import models as _project_models  # noqa: F401
from app.domains.publishing import models as _publishing_models  # noqa: F401
from app.domains.skills import models as _skills_models  # noqa: F401
from app.domains.staleness import models as _staleness_models  # noqa: F401
from app.domains.connectors import config as _connector_models  # noqa: F401
from app.domains.topics import models as _topic_models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", get_settings().database_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
