"""PolicyEngine MCP server implementation."""

import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import click
from mcp.server import Server
import mcp.server.models
import mcp.server.stdio
from mcp.types import Tool, TextContent
from pydantic import BaseModel

# Add parent directory to path to import policyengine
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "policyengine.py" / "src"))

from policyengine.database import Database, POLICYENGINE_DB
from policyengine.models import (
    Variable, Parameter, Policy, Dataset, Simulation, 
    ParameterValue, BaselineParameterValue
)
from policyengine.models.report_items.aggregate import Aggregate, AggregateMetric
from policyengine.models.report_items.count import Count
from policyengine.models.enums import DatasetType, OperationStatus


class PolicyEngineServer:
    """MCP server for PolicyEngine database and simulation operations."""
    
    def __init__(self):
        self.server = Server("policyengine-mcp")
        self.db: Optional[Database] = None
        self.setup_handlers()
    
    def setup_handlers(self):
        """Set up MCP server handlers."""
        
        @self.server.list_tools()
        async def handle_list_tools() -> List[Tool]:
            """List all available tools."""
            return [
                Tool(
                    name="connect_database",
                    description="Connect to PolicyEngine database. Use 'live' for production DB or a connection string.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "connection": {
                                "type": "string",
                                "description": "Connection string or 'live' for production DB"
                            },
                            "country": {
                                "type": "string",
                                "description": "Optional country filter (uk/us)",
                                "enum": ["uk", "us"]
                            }
                        },
                        "required": ["connection"]
                    }
                ),
                Tool(
                    name="list_variables",
                    description="List variables from the database",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "country": {
                                "type": "string",
                                "description": "Country filter",
                                "enum": ["uk", "us"]
                            },
                            "search": {
                                "type": "string",
                                "description": "Search term for variable name"
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum number of results",
                                "default": 100
                            }
                        }
                    }
                ),
                Tool(
                    name="list_parameters",
                    description="List parameters from the database",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "country": {
                                "type": "string",
                                "description": "Country filter",
                                "enum": ["uk", "us"]
                            },
                            "search": {
                                "type": "string",
                                "description": "Search term for parameter name"
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum number of results",
                                "default": 100
                            }
                        }
                    }
                ),
                Tool(
                    name="list_policies",
                    description="List policies from the database",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "country": {
                                "type": "string",
                                "description": "Country filter",
                                "enum": ["uk", "us"]
                            }
                        }
                    }
                ),
                Tool(
                    name="list_datasets",
                    description="List available datasets",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "dataset_type": {
                                "type": "string",
                                "description": "Dataset type filter",
                                "enum": ["uk_single_year", "us_single_year"]
                            }
                        }
                    }
                ),
                Tool(
                    name="get_variable",
                    description="Get details of a specific variable",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": "string",
                                "description": "Variable name"
                            },
                            "country": {
                                "type": "string",
                                "description": "Country",
                                "enum": ["uk", "us"]
                            }
                        },
                        "required": ["name"]
                    }
                ),
                Tool(
                    name="get_parameter",
                    description="Get details of a specific parameter",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": "string",
                                "description": "Parameter name"
                            },
                            "country": {
                                "type": "string",
                                "description": "Country",
                                "enum": ["uk", "us"]
                            }
                        },
                        "required": ["name"]
                    }
                ),
                Tool(
                    name="run_simulation",
                    description="Run a simulation with specified dataset and policy. NOTE: Check existing simulations with list_simulations first to avoid duplicates - simulations are expensive to compute!",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "dataset_name": {
                                "type": "string",
                                "description": "Name of the dataset to use"
                            },
                            "policy_name": {
                                "type": "string",
                                "description": "Name of the policy to apply",
                                "default": "Current law"
                            },
                            "dynamic_name": {
                                "type": "string",
                                "description": "Name of the dynamic to apply",
                                "default": "Static"
                            },
                            "country": {
                                "type": "string",
                                "description": "Country for the simulation",
                                "enum": ["uk", "us"]
                            }
                        },
                        "required": ["dataset_name", "country"]
                    }
                ),
                Tool(
                    name="calculate_aggregate",
                    description="Calculate aggregate statistics from a simulation (supports batch processing)",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "simulation_id": {
                                "type": "string",
                                "description": "ID of the simulation to use"
                            },
                            "aggregates": {
                                "type": "array",
                                "description": "List of aggregates to calculate (for batch processing)",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "variable": {
                                            "type": "string",
                                            "description": "Variable to aggregate"
                                        },
                                        "metric": {
                                            "type": "string",
                                            "description": "Aggregation metric",
                                            "enum": ["mean", "median", "sum"]
                                        },
                                        "entity_level": {
                                            "type": "string",
                                            "description": "Entity level for aggregation",
                                            "default": "person"
                                        },
                                        "filter_variable": {
                                            "type": "string",
                                            "description": "Optional variable to filter by"
                                        },
                                        "filter_value": {
                                            "description": "Value to filter by"
                                        },
                                        "filter_min": {
                                            "type": "number",
                                            "description": "Minimum value for filter"
                                        },
                                        "filter_max": {
                                            "type": "number",
                                            "description": "Maximum value for filter"
                                        }
                                    },
                                    "required": ["variable", "metric"]
                                }
                            },
                            "variable": {
                                "type": "string",
                                "description": "Variable to aggregate (single aggregate)"
                            },
                            "metric": {
                                "type": "string",
                                "description": "Aggregation metric (single aggregate)",
                                "enum": ["mean", "median", "sum"]
                            },
                            "entity_level": {
                                "type": "string",
                                "description": "Entity level for aggregation (single aggregate)",
                                "default": "person"
                            },
                            "filter_variable": {
                                "type": "string",
                                "description": "Optional variable to filter by (single aggregate)"
                            },
                            "filter_value": {
                                "description": "Value to filter by (single aggregate)"
                            },
                            "filter_min": {
                                "type": "number",
                                "description": "Minimum value for filter (single aggregate)"
                            },
                            "filter_max": {
                                "type": "number",
                                "description": "Maximum value for filter (single aggregate)"
                            }
                        },
                        "required": ["simulation_id"]
                    }
                ),
                Tool(
                    name="calculate_count",
                    description="Count entities matching conditions in a simulation (supports batch processing)",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "simulation_id": {
                                "type": "string",
                                "description": "ID of the simulation to use"
                            },
                            "counts": {
                                "type": "array",
                                "description": "List of counts to calculate (for batch processing)",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "variable": {
                                            "type": "string",
                                            "description": "Variable to count"
                                        },
                                        "entity_level": {
                                            "type": "string",
                                            "description": "Entity level for counting",
                                            "default": "person"
                                        },
                                        "equals_value": {
                                            "description": "Count where variable equals this value"
                                        },
                                        "min_value": {
                                            "type": "number",
                                            "description": "Count where variable >= this value"
                                        },
                                        "max_value": {
                                            "type": "number",
                                            "description": "Count where variable < this value"
                                        }
                                    },
                                    "required": ["variable"]
                                }
                            },
                            "variable": {
                                "type": "string",
                                "description": "Variable to count (single count)"
                            },
                            "entity_level": {
                                "type": "string",
                                "description": "Entity level for counting (single count)",
                                "default": "person"
                            },
                            "equals_value": {
                                "description": "Count where variable equals this value (single count)"
                            },
                            "min_value": {
                                "type": "number",
                                "description": "Count where variable >= this value (single count)"
                            },
                            "max_value": {
                                "type": "number",
                                "description": "Count where variable < this value (single count)"
                            }
                        },
                        "required": ["simulation_id"]
                    }
                ),
                Tool(
                    name="list_simulations",
                    description="List existing simulations from the database",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "country": {
                                "type": "string",
                                "description": "Country filter",
                                "enum": ["uk", "us"]
                            },
                            "policy_name": {
                                "type": "string",
                                "description": "Filter by policy name"
                            },
                            "dataset_name": {
                                "type": "string",
                                "description": "Filter by dataset name"
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum number of results",
                                "default": 100
                            }
                        }
                    }
                ),
                Tool(
                    name="get_simulation",
                    description="Get details of a specific simulation",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "simulation_id": {
                                "type": "string",
                                "description": "Simulation ID"
                            }
                        },
                        "required": ["simulation_id"]
                    }
                ),
                Tool(
                    name="query_raw",
                    description="Execute a raw SQL query on the database (read-only)",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "SQL query to execute (SELECT only)"
                            }
                        },
                        "required": ["query"]
                    }
                )
            ]
        
        @self.server.call_tool()
        async def handle_call_tool(name: str, arguments: Dict[str, Any]) -> List[TextContent]:
            """Handle tool calls."""
            
            if name == "connect_database":
                return await self._connect_database(arguments)
            
            # Check database connection for other tools
            if self.db is None:
                return [TextContent(
                    type="text",
                    text="Error: Database not connected. Use connect_database first."
                )]
            
            if name == "list_variables":
                return await self._list_variables(arguments)
            elif name == "list_parameters":
                return await self._list_parameters(arguments)
            elif name == "list_policies":
                return await self._list_policies(arguments)
            elif name == "list_datasets":
                return await self._list_datasets(arguments)
            elif name == "get_variable":
                return await self._get_variable(arguments)
            elif name == "get_parameter":
                return await self._get_parameter(arguments)
            elif name == "run_simulation":
                return await self._run_simulation(arguments)
            elif name == "calculate_aggregate":
                return await self._calculate_aggregate(arguments)
            elif name == "calculate_count":
                return await self._calculate_count(arguments)
            elif name == "list_simulations":
                return await self._list_simulations(arguments)
            elif name == "get_simulation":
                return await self._get_simulation(arguments)
            elif name == "query_raw":
                return await self._query_raw(arguments)
            else:
                return [TextContent(
                    type="text",
                    text=f"Unknown tool: {name}"
                )]
    
    async def _connect_database(self, args: Dict[str, Any]) -> List[TextContent]:
        """Connect to PolicyEngine database."""
        try:
            connection = args["connection"]
            country = args.get("country")
            
            if connection == "live":
                self.db = Database(POLICYENGINE_DB, country=country)
                return [TextContent(
                    type="text",
                    text=f"Connected to live PolicyEngine database{f' (country: {country})' if country else ''}"
                )]
            else:
                self.db = Database(connection, country=country)
                return [TextContent(
                    type="text",
                    text=f"Connected to database: {connection}{f' (country: {country})' if country else ''}"
                )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error connecting to database: {str(e)}"
            )]
    
    async def _list_variables(self, args: Dict[str, Any]) -> List[TextContent]:
        """List variables from database."""
        try:
            from policyengine.tables import VariableTable
            from sqlmodel import select
            
            with self.db.session() as s:
                stmt = select(VariableTable)
                
                if country := args.get("country"):
                    stmt = stmt.where(VariableTable.country == country)
                elif self.db.country:
                    stmt = stmt.where(VariableTable.country == self.db.country)
                
                if search := args.get("search"):
                    stmt = stmt.where(VariableTable.name.contains(search))
                
                limit = args.get("limit", 100)
                stmt = stmt.limit(limit)
                
                rows = s.exec(stmt).all()
                
                result = []
                for row in rows:
                    result.append({
                        "name": row.name,
                        "label": row.label,
                        "description": row.description,
                        "entity": row.entity,
                        "data_type": row.data_type,
                        "country": row.country
                    })
                
                return [TextContent(
                    type="text",
                    text=json.dumps(result, indent=2)
                )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error listing variables: {str(e)}"
            )]
    
    async def _list_parameters(self, args: Dict[str, Any]) -> List[TextContent]:
        """List parameters from database."""
        try:
            from policyengine.tables import ParameterTable
            from sqlmodel import select
            
            with self.db.session() as s:
                stmt = select(ParameterTable)
                
                if country := args.get("country"):
                    stmt = stmt.where(ParameterTable.country == country)
                elif self.db.country:
                    stmt = stmt.where(ParameterTable.country == self.db.country)
                
                if search := args.get("search"):
                    stmt = stmt.where(ParameterTable.name.contains(search))
                
                limit = args.get("limit", 100)
                stmt = stmt.limit(limit)
                
                rows = s.exec(stmt).all()
                
                result = []
                for row in rows:
                    result.append({
                        "name": row.name,
                        "label": row.label,
                        "description": row.description,
                        "unit": row.unit,
                        "data_type": row.data_type,
                        "country": row.country
                    })
                
                return [TextContent(
                    type="text",
                    text=json.dumps(result, indent=2)
                )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error listing parameters: {str(e)}"
            )]
    
    async def _list_policies(self, args: Dict[str, Any]) -> List[TextContent]:
        """List policies from database."""
        try:
            from policyengine.tables import PolicyTable
            from sqlmodel import select
            
            with self.db.session() as s:
                stmt = select(PolicyTable)
                
                if country := args.get("country"):
                    stmt = stmt.where(PolicyTable.country == country)
                elif self.db.country:
                    stmt = stmt.where(PolicyTable.country == self.db.country)
                
                rows = s.exec(stmt).all()
                
                result = []
                for row in rows:
                    result.append({
                        "id": str(row.id),
                        "name": row.name,
                        "description": row.description,
                        "country": row.country
                    })
                
                return [TextContent(
                    type="text",
                    text=json.dumps(result, indent=2)
                )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error listing policies: {str(e)}"
            )]
    
    async def _list_datasets(self, args: Dict[str, Any]) -> List[TextContent]:
        """List available datasets."""
        try:
            from policyengine.tables import DatasetTable
            from sqlmodel import select
            
            with self.db.session() as s:
                stmt = select(DatasetTable)
                
                if dataset_type := args.get("dataset_type"):
                    stmt = stmt.where(DatasetTable.dataset_type == dataset_type)
                
                rows = s.exec(stmt).all()
                
                result = []
                for row in rows:
                    result.append({
                        "id": str(row.id),
                        "name": row.name,
                        "version": row.version,
                        "dataset_type": row.dataset_type
                    })
                
                return [TextContent(
                    type="text",
                    text=json.dumps(result, indent=2)
                )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error listing datasets: {str(e)}"
            )]
    
    async def _get_variable(self, args: Dict[str, Any]) -> List[TextContent]:
        """Get details of a specific variable."""
        try:
            name = args["name"]
            country = args.get("country") or self.db.country
            
            var = self.db.get(Variable, name=name, country=country)
            
            if var:
                result = {
                    "name": var.name,
                    "label": var.label,
                    "description": var.description,
                    "unit": var.unit,
                    "entity": var.entity,
                    "definition_period": var.definition_period,
                    "data_type": str(var.data_type),
                    "country": var.country
                }
                return [TextContent(
                    type="text",
                    text=json.dumps(result, indent=2)
                )]
            else:
                return [TextContent(
                    type="text",
                    text=f"Variable not found: {name}"
                )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error getting variable: {str(e)}"
            )]
    
    async def _get_parameter(self, args: Dict[str, Any]) -> List[TextContent]:
        """Get details of a specific parameter."""
        try:
            name = args["name"]
            country = args.get("country") or self.db.country
            
            param = self.db.get(Parameter, name=name, country=country)
            
            if param:
                result = {
                    "name": param.name,
                    "label": param.label,
                    "description": param.description,
                    "unit": param.unit,
                    "data_type": str(param.data_type),
                    "country": param.country
                }
                return [TextContent(
                    type="text",
                    text=json.dumps(result, indent=2)
                )]
            else:
                return [TextContent(
                    type="text",
                    text=f"Parameter not found: {name}"
                )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error getting parameter: {str(e)}"
            )]
    
    async def _run_simulation(self, args: Dict[str, Any]) -> List[TextContent]:
        """Run a simulation."""
        try:
            dataset_name = args["dataset_name"]
            policy_name = args.get("policy_name", "Current law")
            dynamic_name = args.get("dynamic_name", "Static")
            country = args["country"]
            
            # Get dataset, policy, and dynamic first to get their IDs
            dataset = self.db.get(Dataset, name=dataset_name)
            if not dataset:
                return [TextContent(
                    type="text",
                    text=f"Dataset not found: {dataset_name}"
                )]
            
            policy = self.db.get(Policy, name=policy_name, country=country)
            if not policy:
                return [TextContent(
                    type="text",
                    text=f"Policy not found: {policy_name}"
                )]
            
            from policyengine.models import Dynamic
            dynamic = self.db.get(Dynamic, name=dynamic_name, country=country)
            if not dynamic:
                return [TextContent(
                    type="text",
                    text=f"Dynamic not found: {dynamic_name}"
                )]
            
            # Check for existing simulation using IDs
            from policyengine.tables import SimulationTable
            from sqlmodel import select
            
            with self.db.session() as session:
                existing_query = select(SimulationTable).where(
                    SimulationTable.dataset_id == dataset.id,
                    SimulationTable.policy_id == policy.id,
                    SimulationTable.dynamic_id == dynamic.id,
                    SimulationTable.country == country
                )
                existing_sim = session.exec(existing_query).first()
            
            if existing_sim:
                # Return existing simulation with warning
                return [TextContent(
                    type="text",
                    text=json.dumps({
                        "warning": "Simulation already exists! Using existing simulation to save compute time.",
                        "simulation_id": str(existing_sim.id),
                        "status": existing_sim.status.value if hasattr(existing_sim.status, 'value') else str(existing_sim.status),
                        "created_at": existing_sim.created_at.isoformat() if existing_sim.created_at else None,
                        "country": existing_sim.country,
                        "dataset_name": dataset_name,
                        "policy_name": policy_name,
                        "dynamic_name": dynamic_name,
                        "tip": "Use list_simulations to find existing simulations before running new ones."
                    }, indent=2)
                )]
            
            # Create and run simulation (we already have dataset, policy, dynamic from above)
            sim = Simulation(
                dataset=dataset,
                policy=policy,
                dynamic=dynamic,
                country=country
            )
            
            # Run the simulation
            sim.run()
            
            # Save to database
            row = self.db.add(sim)
            
            return [TextContent(
                type="text",
                text=json.dumps({
                    "simulation_id": str(row.id),
                    "status": sim.status.value,
                    "country": sim.country,
                    "model_version": sim.model_version,
                    "created_at": sim.created_at.isoformat(),
                    "completed_at": sim.completed_at.isoformat() if sim.completed_at else None
                }, indent=2)
            )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error running simulation: {str(e)}"
            )]
    
    async def _calculate_aggregate(self, args: Dict[str, Any]) -> List[TextContent]:
        """Calculate aggregate statistics from a simulation."""
        try:
            from uuid import UUID
            
            sim_id = UUID(args["simulation_id"])
            
            # Get simulation from database
            sim = self.db.get(Simulation, id=sim_id)
            if not sim:
                return [TextContent(
                    type="text",
                    text=f"Simulation not found: {sim_id}"
                )]
            
            # Check if batch or single request
            if "aggregates" in args:
                # Batch processing - create multiple aggregates
                aggregates = []
                for agg_spec in args["aggregates"]:
                    aggregates.append(Aggregate(
                        simulation=sim,
                        country=sim.country,
                        variable=agg_spec["variable"],
                        metric=AggregateMetric(agg_spec["metric"]),
                        entity_level=agg_spec.get("entity_level", "person"),
                        filter_variable=agg_spec.get("filter_variable"),
                        filter_variable_value=agg_spec.get("filter_value"),
                        filter_variable_min_value=agg_spec.get("filter_min"),
                        filter_variable_max_value=agg_spec.get("filter_max")
                    ))
                
                # Run all aggregates at once (more efficient)
                results = Aggregate.run(aggregates)
                
                # Format results
                output = []
                for result in results:
                    output.append({
                        "variable": result.variable,
                        "metric": result.metric.value,
                        "value": result.value,
                        "entity_level": result.entity_level,
                        "time_period": result.time_period
                    })
                
                return [TextContent(
                    type="text",
                    text=json.dumps(output, indent=2)
                )]
            else:
                # Single aggregate (backward compatibility)
                if "variable" not in args or "metric" not in args:
                    return [TextContent(
                        type="text",
                        text="Error: Either provide 'aggregates' array or 'variable' and 'metric' for single aggregate"
                    )]
                
                variable = args["variable"]
                metric = AggregateMetric(args["metric"])
                entity_level = args.get("entity_level", "person")
                
                # Create aggregate item
                agg = Aggregate(
                    simulation=sim,
                    country=sim.country,
                    variable=variable,
                    entity_level=entity_level,
                    metric=metric,
                    filter_variable=args.get("filter_variable"),
                    filter_variable_value=args.get("filter_value"),
                    filter_variable_min_value=args.get("filter_min"),
                    filter_variable_max_value=args.get("filter_max")
                )
                
                # Run calculation
                results = Aggregate.run([agg])
                
                if results:
                    result = results[0]
                    return [TextContent(
                        type="text",
                        text=json.dumps({
                            "variable": result.variable,
                            "metric": result.metric.value,
                            "value": result.value,
                            "entity_level": result.entity_level,
                            "time_period": result.time_period
                        }, indent=2)
                    )]
                else:
                    return [TextContent(
                        type="text",
                        text="No results calculated"
                    )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error calculating aggregate: {str(e)}"
            )]
    
    async def _calculate_count(self, args: Dict[str, Any]) -> List[TextContent]:
        """Calculate counts from a simulation."""
        try:
            from uuid import UUID
            
            sim_id = UUID(args["simulation_id"])
            
            # Get simulation from database
            sim = self.db.get(Simulation, id=sim_id)
            if not sim:
                return [TextContent(
                    type="text",
                    text=f"Simulation not found: {sim_id}"
                )]
            
            # Check if batch or single request
            if "counts" in args:
                # Batch processing - create multiple counts
                counts = []
                for count_spec in args["counts"]:
                    counts.append(Count(
                        simulation=sim,
                        country=sim.country,
                        variable=count_spec["variable"],
                        entity_level=count_spec.get("entity_level", "person"),
                        equals_value=count_spec.get("equals_value"),
                        min_value=count_spec.get("min_value"),
                        max_value=count_spec.get("max_value")
                    ))
                
                # Run all counts at once (more efficient)
                results = Count.run(counts)
                
                # Format results
                output = []
                for result in results:
                    output.append({
                        "variable": result.variable,
                        "count": result.count,
                        "entity_level": result.entity_level,
                        "time_period": result.time_period
                    })
                
                return [TextContent(
                    type="text",
                    text=json.dumps(output, indent=2)
                )]
            else:
                # Single count (backward compatibility)
                if "variable" not in args:
                    return [TextContent(
                        type="text",
                        text="Error: Either provide 'counts' array or 'variable' for single count"
                    )]
                
                variable = args["variable"]
                entity_level = args.get("entity_level", "person")
                
                # Create count item
                count_item = Count(
                    simulation=sim,
                    country=sim.country,
                    variable=variable,
                    entity_level=entity_level,
                    equals_value=args.get("equals_value"),
                    min_value=args.get("min_value"),
                    max_value=args.get("max_value")
                )
                
                # Run calculation
                results = Count.run([count_item])
                
                if results:
                    result = results[0]
                    return [TextContent(
                        type="text",
                        text=json.dumps({
                            "variable": result.variable,
                            "count": result.count,
                            "entity_level": result.entity_level,
                            "time_period": result.time_period
                        }, indent=2)
                    )]
                else:
                    return [TextContent(
                        type="text",
                        text="No results calculated"
                    )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error calculating count: {str(e)}"
            )]
    
    async def _list_simulations(self, args: Dict[str, Any]) -> List[TextContent]:
        """List existing simulations."""
        try:
            from policyengine.tables import SimulationTable, DatasetTable, PolicyTable, DynamicTable
            from sqlmodel import select
            
            with self.db.session() as session:
                # Create a query that joins the related tables to get names
                query = (
                    select(
                        SimulationTable,
                        DatasetTable.name.label("dataset_name"),
                        PolicyTable.name.label("policy_name"),
                        DynamicTable.name.label("dynamic_name")
                    )
                    .outerjoin(DatasetTable, SimulationTable.dataset_id == DatasetTable.id)
                    .outerjoin(PolicyTable, SimulationTable.policy_id == PolicyTable.id)
                    .outerjoin(DynamicTable, SimulationTable.dynamic_id == DynamicTable.id)
                )
                
                # Apply filters
                if "country" in args:
                    query = query.where(SimulationTable.country == args["country"])
                if "policy_name" in args:
                    query = query.where(PolicyTable.name == args["policy_name"])
                if "dataset_name" in args:
                    query = query.where(DatasetTable.name == args["dataset_name"])
                
                # Order by created_at descending and limit
                query = query.order_by(SimulationTable.created_at.desc())
                limit = args.get("limit", 100)
                query = query.limit(limit)
                
                rows = session.exec(query).all()
                
                results = []
                for row in rows:
                    sim, dataset_name, policy_name, dynamic_name = row
                    results.append({
                        "id": str(sim.id),
                        "country": sim.country,
                        "dataset_name": dataset_name,
                        "policy_name": policy_name,
                        "dynamic_name": dynamic_name,
                        "created_at": sim.created_at.isoformat() if sim.created_at else None,
                        "status": sim.status.value if hasattr(sim.status, 'value') else str(sim.status),
                        "model_version": sim.model_version
                    })
                
                return [TextContent(
                    type="text",
                    text=json.dumps(results, indent=2)
                )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error listing simulations: {str(e)}"
            )]
    
    async def _get_simulation(self, args: Dict[str, Any]) -> List[TextContent]:
        """Get details of a specific simulation."""
        try:
            from policyengine.tables import SimulationTable, DatasetTable, PolicyTable, DynamicTable
            from sqlmodel import select
            from uuid import UUID
            
            sim_id = args["simulation_id"]
            
            with self.db.session() as session:
                # Convert string ID to UUID if needed
                if isinstance(sim_id, str):
                    try:
                        sim_id = UUID(sim_id)
                    except ValueError:
                        return [TextContent(
                            type="text",
                            text=f"Invalid simulation ID format: {sim_id}"
                        )]
                
                # Query with joins to get names
                query = (
                    select(
                        SimulationTable,
                        DatasetTable.name.label("dataset_name"),
                        PolicyTable.name.label("policy_name"),
                        DynamicTable.name.label("dynamic_name")
                    )
                    .outerjoin(DatasetTable, SimulationTable.dataset_id == DatasetTable.id)
                    .outerjoin(PolicyTable, SimulationTable.policy_id == PolicyTable.id)
                    .outerjoin(DynamicTable, SimulationTable.dynamic_id == DynamicTable.id)
                    .where(SimulationTable.id == sim_id)
                )
                
                row = session.exec(query).first()
                
                if not row:
                    return [TextContent(
                        type="text",
                        text=f"Simulation not found: {args['simulation_id']}"
                    )]
                
                simulation, dataset_name, policy_name, dynamic_name = row
                
                result = {
                    "id": str(simulation.id),
                    "country": simulation.country,
                    "dataset_name": dataset_name,
                    "policy_name": policy_name,
                    "dynamic_name": dynamic_name,
                    "dataset_id": str(simulation.dataset_id) if simulation.dataset_id else None,
                    "policy_id": str(simulation.policy_id) if simulation.policy_id else None,
                    "dynamic_id": str(simulation.dynamic_id) if simulation.dynamic_id else None,
                    "created_at": simulation.created_at.isoformat() if simulation.created_at else None,
                    "completed_at": simulation.completed_at.isoformat() if simulation.completed_at else None,
                    "status": simulation.status.value if hasattr(simulation.status, 'value') else str(simulation.status),
                    "model_version": simulation.model_version
                }
                
                return [TextContent(
                    type="text",
                    text=json.dumps(result, indent=2)
                )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error getting simulation: {str(e)}"
            )]
    
    async def _query_raw(self, args: Dict[str, Any]) -> List[TextContent]:
        """Execute a raw SQL query."""
        try:
            from sqlalchemy import text
            
            query = args["query"]
            
            # Basic safety check - only allow SELECT queries
            if not query.strip().upper().startswith("SELECT"):
                return [TextContent(
                    type="text",
                    text="Error: Only SELECT queries are allowed"
                )]
            
            with self.db.session() as s:
                # Wrap the query in text() for SQLAlchemy
                result = s.exec(text(query))
                rows = result.all()
                
                # Convert rows to dictionaries
                data = []
                for row in rows:
                    if hasattr(row, "__dict__"):
                        data.append({k: str(v) for k, v in row.__dict__.items() 
                                   if not k.startswith("_")})
                    else:
                        data.append(str(row))
                
                return [TextContent(
                    type="text",
                    text=json.dumps(data, indent=2)
                )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=f"Error executing query: {str(e)}"
            )]
    
    async def run(self):
        """Run the MCP server."""
        # Run with stdio transport
        async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
            init_options = mcp.server.models.InitializationOptions(
                server_name="policyengine-mcp",
                server_version="0.1.0",
                capabilities={
                    "tools": {}  # Advertise that we support tools
                }
            )
            await self.server.run(read_stream, write_stream, init_options)


@click.command()
@click.option("--verbose", is_flag=True, help="Enable verbose logging")
def main(verbose: bool):
    """Run the PolicyEngine MCP server."""
    if verbose:
        import logging
        logging.basicConfig(level=logging.DEBUG)
    
    server = PolicyEngineServer()
    asyncio.run(server.run())


if __name__ == "__main__":
    main()