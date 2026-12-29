"""Imports every module's models so they are registered on Base.metadata.

Alembic autogenerate and the migration tests only see models that have been
imported. When you add a module with a models.py, import it here.
"""

from app.modules.audit import models as audit_models  # noqa: F401
from app.modules.cases import models as cases_models  # noqa: F401
from app.modules.clients import models as clients_models  # noqa: F401
from app.modules.identity import models as identity_models  # noqa: F401
