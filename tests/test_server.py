"""Tests for PolicyEngine MCP server."""

import json
import pytest
from unittest.mock import MagicMock, patch, AsyncMock
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "policyengine.py" / "src"))


@pytest.mark.asyncio
async def test_server_initialization():
    """Test that server initializes correctly."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    assert server.server is not None
    assert server.db is None  # Not connected initially


@pytest.mark.asyncio
async def test_connect_database_live():
    """Test connecting to live database."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    
    with patch("policyengine_mcp.server.Database") as mock_db:
        mock_db_instance = MagicMock()
        mock_db.return_value = mock_db_instance
        
        result = await server._connect_database({
            "connection": "live",
            "country": "uk"
        })
        
        assert len(result) == 1
        assert "Connected to live PolicyEngine database" in result[0].text
        assert server.db is not None


@pytest.mark.asyncio
async def test_connect_database_custom():
    """Test connecting to custom database."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    
    with patch("policyengine_mcp.server.Database") as mock_db:
        mock_db_instance = MagicMock()
        mock_db.return_value = mock_db_instance
        
        result = await server._connect_database({
            "connection": "sqlite:///test.db"
        })
        
        assert len(result) == 1
        assert "Connected to database: sqlite:///test.db" in result[0].text


@pytest.mark.asyncio
async def test_list_variables():
    """Test listing variables from database."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    
    # Mock database and session
    with patch("policyengine_mcp.server.Database") as mock_db:
        mock_db_instance = MagicMock()
        server.db = mock_db_instance
        
        # Mock session and query results
        mock_session = MagicMock()
        mock_db_instance.session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_db_instance.session.return_value.__exit__ = MagicMock(return_value=None)
        
        # Mock variable rows
        mock_row = MagicMock()
        mock_row.name = "income"
        mock_row.label = "Income"
        mock_row.description = "Total income"
        mock_row.entity = "person"
        mock_row.data_type = "float"
        mock_row.country = "uk"
        
        mock_session.exec.return_value.all.return_value = [mock_row]
        
        result = await server._list_variables({
            "country": "uk",
            "limit": 10
        })
        
        assert len(result) == 1
        data = json.loads(result[0].text)
        assert len(data) == 1
        assert data[0]["name"] == "income"


@pytest.mark.asyncio
async def test_get_variable():
    """Test getting a specific variable."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    
    with patch("policyengine_mcp.server.Database") as mock_db:
        mock_db_instance = MagicMock()
        server.db = mock_db_instance
        
        # Mock variable
        mock_var = MagicMock()
        mock_var.name = "universal_credit"
        mock_var.label = "Universal Credit"
        mock_var.description = "Universal Credit benefit"
        mock_var.unit = "GBP"
        mock_var.entity = "benunit"
        mock_var.definition_period = "month"
        mock_var.data_type = float
        mock_var.country = "uk"
        
        mock_db_instance.get.return_value = mock_var
        
        result = await server._get_variable({
            "name": "universal_credit",
            "country": "uk"
        })
        
        assert len(result) == 1
        data = json.loads(result[0].text)
        assert data["name"] == "universal_credit"
        assert data["entity"] == "benunit"


@pytest.mark.asyncio
async def test_run_simulation():
    """Test running a simulation."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    
    with patch("policyengine_mcp.server.Database") as mock_db:
        mock_db_instance = MagicMock()
        server.db = mock_db_instance
        
        # Mock the Simulation model import for the existing check
        with patch("policyengine.tables.SimulationTable") as mock_sim_table:
            # Mock session and query for existing simulations
            mock_session = MagicMock()
            mock_db_instance.session.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_db_instance.session.return_value.__exit__ = MagicMock(return_value=None)
            
            # Mock the query result - no existing simulation
            mock_session.exec.return_value.first.return_value = None
            
            # Mock dataset, policy, dynamic
            mock_dataset = MagicMock()
            mock_dataset.name = "test_dataset"
            
            mock_policy = MagicMock()
            mock_policy.name = "Current law"
            
            mock_dynamic = MagicMock()
            mock_dynamic.name = "Static"
            
            mock_db_instance.get.side_effect = [
                mock_dataset,  # First call for dataset
                mock_policy,   # Second call for policy
                mock_dynamic   # Third call for dynamic
            ]
            
            # Mock simulation
            with patch("policyengine_mcp.server.Simulation") as mock_sim_class:
                mock_sim = MagicMock()
                mock_sim.status = MagicMock(value="completed")
                mock_sim.country = "uk"
                mock_sim.model_version = "1.0.0"
                mock_sim.created_at = MagicMock(isoformat=lambda: "2024-01-01T00:00:00")
                mock_sim.completed_at = MagicMock(isoformat=lambda: "2024-01-01T00:01:00")
                mock_sim_class.return_value = mock_sim
                
                # Mock database add
                mock_row = MagicMock()
                mock_row.id = "sim-123"
                mock_db_instance.add.return_value = mock_row
                
                result = await server._run_simulation({
                    "dataset_name": "test_dataset",
                    "policy_name": "Current law",
                    "dynamic_name": "Static",
                    "country": "uk"
                })
                
                assert len(result) == 1
                data = json.loads(result[0].text)
                assert data["simulation_id"] == "sim-123"
                assert data["status"] == "completed"
                
                # Verify simulation.run() was called
                mock_sim.run.assert_called_once()


@pytest.mark.asyncio
async def test_run_simulation_existing():
    """Test running a simulation when one already exists."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    
    with patch("policyengine_mcp.server.Database") as mock_db:
        mock_db_instance = MagicMock()
        server.db = mock_db_instance
        
        # Mock the Simulation model import
        with patch("policyengine.tables.SimulationTable") as mock_sim_model:
            # Mock existing simulation
            mock_existing_sim = MagicMock()
            mock_existing_sim.id = "existing-sim-123"
            mock_existing_sim.status = MagicMock(value="completed")
            mock_existing_sim.created_at = MagicMock(isoformat=lambda: "2024-01-01T00:00:00")
            mock_existing_sim.country = "uk"
            mock_existing_sim.dataset_name = "test_dataset"
            mock_existing_sim.policy_name = "Current law"
            mock_existing_sim.dynamic_name = "Static"
            
            # Mock session and query for existing simulations
            mock_session = MagicMock()
            mock_db_instance.session.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_db_instance.session.return_value.__exit__ = MagicMock(return_value=None)
            
            # Mock the query result - found existing simulation
            mock_session.exec.return_value.first.return_value = mock_existing_sim
            
            result = await server._run_simulation({
                "dataset_name": "test_dataset",
                "policy_name": "Current law",
                "dynamic_name": "Static",
                "country": "uk"
            })
            
            assert len(result) == 1
            data = json.loads(result[0].text)
            assert "warning" in data
            assert "already exists" in data["warning"]
            assert data["simulation_id"] == "existing-sim-123"
            assert "tip" in data

@pytest.mark.asyncio
async def test_calculate_aggregate():
    """Test calculating aggregate statistics."""
    from policyengine_mcp.server import PolicyEngineServer
    from uuid import uuid4
    
    server = PolicyEngineServer()
    
    with patch("policyengine_mcp.server.Database") as mock_db:
        mock_db_instance = MagicMock()
        server.db = mock_db_instance
        
        # Mock simulation
        mock_sim = MagicMock()
        mock_sim.country = "uk"
        mock_db_instance.get.return_value = mock_sim
        
        # Mock Aggregate.run
        with patch("policyengine_mcp.server.Aggregate") as mock_agg_class:
            mock_result = MagicMock()
            mock_result.variable = "income"
            mock_result.metric = MagicMock(value="mean")
            mock_result.value = 45000.0
            mock_result.entity_level = "person"
            mock_result.time_period = "2024"
            
            mock_agg_class.run.return_value = [mock_result]
            
            # Use a valid UUID string
            test_uuid = str(uuid4())
            result = await server._calculate_aggregate({
                "simulation_id": test_uuid,
                "variable": "income",
                "metric": "mean",
                "entity_level": "person"
            })
            
            assert len(result) == 1
            data = json.loads(result[0].text)
            assert data["variable"] == "income"
            assert data["metric"] == "mean"
            assert data["value"] == 45000.0


@pytest.mark.asyncio
async def test_query_raw():
    """Test executing raw SQL query."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    
    with patch("policyengine_mcp.server.Database") as mock_db:
        mock_db_instance = MagicMock()
        server.db = mock_db_instance
        
        # Mock session and query results
        mock_session = MagicMock()
        mock_db_instance.session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_db_instance.session.return_value.__exit__ = MagicMock(return_value=None)
        
        # Mock query result
        mock_row = MagicMock()
        mock_row.__dict__ = {"id": 1, "name": "test", "_internal": "ignore"}
        mock_session.exec.return_value.all.return_value = [mock_row]
        
        result = await server._query_raw({
            "query": "SELECT * FROM test_table"
        })
        
        assert len(result) == 1
        data = json.loads(result[0].text)
        assert len(data) == 1
        assert data[0]["id"] == "1"
        assert data[0]["name"] == "test"
        assert "_internal" not in data[0]


@pytest.mark.asyncio
async def test_query_raw_reject_non_select():
    """Test that non-SELECT queries are rejected."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    server.db = MagicMock()  # Database is connected
    
    result = await server._query_raw({
        "query": "DROP TABLE users"
    })
    
    assert len(result) == 1
    assert "Only SELECT queries are allowed" in result[0].text


@pytest.mark.asyncio
async def test_list_simulations():
    """Test listing simulations."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    
    with patch("policyengine_mcp.server.Database") as mock_db:
        mock_db_instance = MagicMock()
        server.db = mock_db_instance
        
        # Mock the imports inside the function
        with patch("policyengine.tables.SimulationTable") as mock_sim_table, \
             patch("policyengine.tables.DatasetTable") as mock_dataset_table, \
             patch("policyengine.tables.PolicyTable") as mock_policy_table, \
             patch("policyengine.tables.DynamicTable") as mock_dynamic_table:
            # Mock session
            mock_session = MagicMock()
            mock_db_instance.session.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_db_instance.session.return_value.__exit__ = MagicMock(return_value=None)
            
            # Mock simulation results - now returns a tuple (sim, dataset_name, policy_name, dynamic_name)
            mock_sim = MagicMock()
            mock_sim.id = "sim-123"
            mock_sim.country = "uk"
            mock_sim.created_at = MagicMock(isoformat=lambda: "2024-01-01T00:00:00")
            mock_sim.status = MagicMock(value="completed")
            mock_sim.model_version = "1.0.0"
            
            # Mock the query result as a tuple
            mock_row = (mock_sim, "test_dataset", "Current law", "Static")
            mock_session.exec.return_value.all.return_value = [mock_row]
            
            result = await server._list_simulations({
                "country": "uk",
                "limit": 10
            })
            
            assert len(result) == 1
            data = json.loads(result[0].text)
            assert len(data) == 1
            assert data[0]["id"] == "sim-123"
            assert data[0]["country"] == "uk"


@pytest.mark.asyncio
async def test_get_simulation():
    """Test getting a specific simulation."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    
    with patch("policyengine_mcp.server.Database") as mock_db:
        mock_db_instance = MagicMock()
        server.db = mock_db_instance
        
        # Mock the imports inside the function
        with patch("policyengine.tables.SimulationTable") as mock_sim_table, \
             patch("policyengine.tables.DatasetTable") as mock_dataset_table, \
             patch("policyengine.tables.PolicyTable") as mock_policy_table, \
             patch("policyengine.tables.DynamicTable") as mock_dynamic_table:
            # Mock session
            mock_session = MagicMock()
            mock_db_instance.session.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_db_instance.session.return_value.__exit__ = MagicMock(return_value=None)
            
            # Mock simulation result - now returns a tuple
            mock_sim = MagicMock()
            mock_sim.id = "sim-123"
            mock_sim.country = "uk"
            mock_sim.dataset_id = "dataset-123"
            mock_sim.policy_id = "policy-123"
            mock_sim.dynamic_id = "dynamic-123"
            mock_sim.created_at = MagicMock(isoformat=lambda: "2024-01-01T00:00:00")
            mock_sim.completed_at = None
            mock_sim.status = MagicMock(value="completed")
            mock_sim.model_version = "1.0.0"
            
            # Mock the query result as a tuple
            mock_row = (mock_sim, "test_dataset", "Current law", "Static")
            mock_session.exec.return_value.first.return_value = mock_row
            
            result = await server._get_simulation({
                "simulation_id": "sim-123"
            })
            
            assert len(result) == 1
            data = json.loads(result[0].text)
            assert data["id"] == "sim-123"
            assert data["country"] == "uk"
            assert data["dataset_name"] == "test_dataset"
            assert data["policy_name"] == "Current law"


@pytest.mark.asyncio
async def test_get_simulation_not_found():
    """Test getting a non-existent simulation."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    
    with patch("policyengine_mcp.server.Database") as mock_db:
        mock_db_instance = MagicMock()
        server.db = mock_db_instance
        
        # Mock the imports inside the function
        with patch("policyengine.tables.SimulationTable") as mock_sim_table, \
             patch("policyengine.tables.DatasetTable") as mock_dataset_table, \
             patch("policyengine.tables.PolicyTable") as mock_policy_table, \
             patch("policyengine.tables.DynamicTable") as mock_dynamic_table:
            # Mock session
            mock_session = MagicMock()
            mock_db_instance.session.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_db_instance.session.return_value.__exit__ = MagicMock(return_value=None)
            
            # Mock query returning None
            mock_session.exec.return_value.first.return_value = None
            
            result = await server._get_simulation({
                "simulation_id": "nonexistent"
            })
            
            assert len(result) == 1
            assert "Simulation not found" in result[0].text


@pytest.mark.asyncio
async def test_error_handling():
    """Test error handling in various methods."""
    from policyengine_mcp.server import PolicyEngineServer
    
    server = PolicyEngineServer()
    
    # Test database connection error
    with patch("policyengine_mcp.server.Database") as mock_db:
        mock_db.side_effect = Exception("Connection failed")
        
        result = await server._connect_database({
            "connection": "live"
        })
        
        assert len(result) == 1
        assert "Error connecting to database" in result[0].text
        assert "Connection failed" in result[0].text
    
    # Test variable not found
    server.db = MagicMock()
    server.db.get.return_value = None
    
    result = await server._get_variable({
        "name": "nonexistent",
        "country": "uk"
    })
    
    assert len(result) == 1
    assert "Variable not found" in result[0].text