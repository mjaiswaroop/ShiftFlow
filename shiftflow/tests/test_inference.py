import pytest
import pandas as pd
import numpy as np
from pathlib import Path
from shiftflow.core.profiler import profile_dataframe
from shiftflow.core.inference import propose_schema
from shiftflow.core.schema import SchemaProposal, TableProposal, ColumnProposal

def test_inference_end_to_end_fixture():
    # Arrange
    csv_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    df = pd.read_csv(csv_path)
    profiles = {"orders_denormalized": profile_dataframe(df)}
    tables = {"orders_denormalized": df}
    
    # Act
    schema = propose_schema(tables, profiles)
    
    # Assert
    assert isinstance(schema, SchemaProposal)
    assert len(schema.tables) == 3
    
    # Check table names and ordering (dependencies first)
    tbl_names = [t.name for t in schema.tables]
    assert tbl_names == ["customers", "products", "orders_denormalized"]
    
    # Assert - check customers table
    customers_tbl = schema.tables[0]
    assert customers_tbl.name == "customers"
    assert customers_tbl.source_table == "orders_denormalized"
    assert len(customers_tbl.columns) == 3
    col_names = [c.name for c in customers_tbl.columns]
    assert col_names == ["customer_id", "customer_name", "customer_email"]
    
    # Check PK of customers
    assert customers_tbl.columns[0].name == "customer_id"
    assert customers_tbl.columns[0].is_primary_key is True
    assert customers_tbl.columns[0].nullable is False
    assert customers_tbl.columns[1].is_primary_key is False
    assert customers_tbl.columns[2].is_primary_key is False
    
    # Assert - check products table
    products_tbl = schema.tables[1]
    assert products_tbl.name == "products"
    assert products_tbl.source_table == "orders_denormalized"
    assert len(products_tbl.columns) == 3
    col_names = [c.name for c in products_tbl.columns]
    assert col_names == ["product_id", "product_name", "price"]
    
    # Check PK of products
    assert products_tbl.columns[0].name == "product_id"
    assert products_tbl.columns[0].is_primary_key is True
    assert products_tbl.columns[0].nullable is False
    
    # Assert - check orders_denormalized fact table
    fact_tbl = schema.tables[2]
    assert fact_tbl.name == "orders_denormalized"
    assert fact_tbl.source_table == "orders_denormalized"
    assert len(fact_tbl.columns) == 5
    
    col_names = [c.name for c in fact_tbl.columns]
    assert col_names == ["order_id", "customer_id", "product_id", "quantity", "order_date"]
    
    # Check PK
    assert fact_tbl.columns[0].name == "order_id"
    assert fact_tbl.columns[0].is_primary_key is True
    
    # Check FKs
    assert fact_tbl.columns[1].name == "customer_id"
    assert fact_tbl.columns[1].is_foreign_key is True
    assert fact_tbl.columns[1].references_table == "customers"
    assert fact_tbl.columns[1].references_column == "customer_id"
    
    assert fact_tbl.columns[2].name == "product_id"
    assert fact_tbl.columns[2].is_foreign_key is True
    assert fact_tbl.columns[2].references_table == "products"
    assert fact_tbl.columns[2].references_column == "product_id"

def test_inference_no_clear_pk():
    # Arrange: synthetic dataframe with all duplicate values (no unique PK possible)
    data = {
        "col1": [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
        "col2": [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2]
    }
    df = pd.DataFrame(data)
    profiles = {"tbl": profile_dataframe(df)}
    tables = {"tbl": df}
    
    # Act
    schema = propose_schema(tables, profiles)
    
    # Assert
    assert len(schema.warnings) > 0
    assert any("has no clear primary key" in w for w in schema.warnings)

def test_inference_zero_dependencies():
    # Arrange: synthetic dataframe with a primary key and uncorrelated random values (no FDs)
    np.random.seed(42)
    data = {
        "id": list(range(1, 26)),
        # Random integers ensuring high distinct count and no exact functional dependency
        "val1": np.random.randint(100, 999, size=25),
        "val2": np.random.randint(100, 999, size=25)
    }
    df = pd.DataFrame(data)
    profiles = {"tbl": profile_dataframe(df)}
    tables = {"tbl": df}
    
    # Act
    schema = propose_schema(tables, profiles)
    
    # Assert
    # Should only propose 1 table (the original itself) and no splits
    assert len(schema.tables) == 1
    assert schema.tables[0].name == "tbl"
    assert len(schema.tables[0].columns) == 3
    col_names = [c.name for c in schema.tables[0].columns]
    assert col_names == ["id", "val1", "val2"]
    assert schema.tables[0].columns[0].is_primary_key is True

def test_inference_non_id_determinant():
    # Arrange: synthetic dataframe with a non-id-named determinant ("region")
    data = {
        "transaction_id": list(range(1, 21)),
        "region": ["North", "South", "East", "West"] * 5,
        "region_manager": ["North_Mgr", "South_Mgr", "East_Mgr", "West_Mgr"] * 5,
        "amount": [float(i) for i in range(20)]
    }
    df = pd.DataFrame(data)
    profiles = {"transactions": profile_dataframe(df)}
    tables = {"transactions": df}
    
    # Act
    schema = propose_schema(tables, profiles)
    
    # Assert
    assert len(schema.tables) == 2
    tbl_names = [t.name for t in schema.tables]
    assert tbl_names == ["regions", "transactions"]
    
    # Check regions table
    regions_tbl = schema.tables[0]
    assert regions_tbl.name == "regions"
    assert len(regions_tbl.columns) == 2
    assert regions_tbl.columns[0].name == "region"
    assert regions_tbl.columns[0].is_primary_key is True
    assert regions_tbl.columns[1].name == "region_manager"
    assert regions_tbl.columns[1].is_primary_key is False
    
    # Check transactions table
    trans_tbl = schema.tables[1]
    assert trans_tbl.name == "transactions"
    assert len(trans_tbl.columns) == 3
    col_names = [c.name for c in trans_tbl.columns]
    assert col_names == ["transaction_id", "region", "amount"]
    
    # region should be marked as FK
    assert trans_tbl.columns[1].name == "region"
    assert trans_tbl.columns[1].is_foreign_key is True
    assert trans_tbl.columns[1].references_table == "regions"
    assert trans_tbl.columns[1].references_column == "region"
