"""Pytest configuration and fixtures for PolicyEngine MCP tests."""

import os
import sys
from pathlib import Path
import pytest
from unittest.mock import MagicMock, patch

# Add policyengine.py to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "policyengine.py" / "src"))


@pytest.fixture
def mock_database():
    """Mock database for testing."""
    with patch("policyengine_mcp.server.Database") as mock_db:
        db_instance = MagicMock()
        mock_db.return_value = db_instance
        
        # Mock session context manager
        session_mock = MagicMock()
        db_instance.session.return_value.__enter__ = MagicMock(return_value=session_mock)
        db_instance.session.return_value.__exit__ = MagicMock(return_value=None)
        
        yield db_instance


@pytest.fixture
def mock_simulation():
    """Mock simulation object."""
    from unittest.mock import MagicMock
    
    sim = MagicMock()
    sim.id = "test-sim-id"
    sim.country = "uk"
    sim.status = "completed"
    sim.model_version = "1.0.0"
    sim.created_at = MagicMock(isoformat=lambda: "2024-01-01T00:00:00")
    sim.completed_at = MagicMock(isoformat=lambda: "2024-01-01T00:01:00")
    
    # Mock result with data
    sim.result = MagicMock()
    sim.result.data = MagicMock()
    
    # Create mock pandas DataFrame
    import pandas as pd
    test_df = pd.DataFrame({
        "person_id": [1, 2, 3],
        "income": [30000, 45000, 60000],
        "weight_value": [1.0, 1.0, 1.0]
    })
    
    sim.result.data.tables = {
        "person": test_df,
        "household": pd.DataFrame({
            "household_id": [1],
            "income": [135000],
            "weight_value": [1.0]
        })
    }
    
    return sim


@pytest.fixture
def server_instance():
    """Create a PolicyEngine server instance for testing."""
    from policyengine_mcp.server import PolicyEngineServer
    return PolicyEngineServer()


@pytest.fixture
def mock_policyengine_imports():
    """Mock PolicyEngine imports to avoid import errors."""
    import sys
    from unittest.mock import MagicMock
    
    # Mock the policyengine modules
    mock_modules = [
        "policyengine",
        "policyengine.database",
        "policyengine.models",
        "policyengine.models.user",
        "policyengine.models.policy",
        "policyengine.models.dataset",
        "policyengine.models.simulation",
        "policyengine.models.parameter",
        "policyengine.models.variable",
        "policyengine.models.enums",
        "policyengine.models.report_items",
        "policyengine.models.report_items.aggregate",
        "policyengine.models.report_items.count",
        "policyengine.tables",
    ]
    
    for module_name in mock_modules:
        if module_name not in sys.modules:
            sys.modules[module_name] = MagicMock()
    
    yield
    
    # Clean up
    for module_name in mock_modules:
        if module_name in sys.modules and isinstance(sys.modules[module_name], MagicMock):
            del sys.modules[module_name]