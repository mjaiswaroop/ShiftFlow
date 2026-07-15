import pytest
import pandas as pd
from pathlib import Path
from datetime import datetime
from shiftflow.core.profiler import profile_dataframe, profile_tables

def test_profiler_with_orders_fixture():
    # Arrange
    csv_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    df = pd.read_csv(csv_path)
    
    # Act
    profiles = profile_dataframe(df)
    
    # Assert - check order_id
    assert "order_id" in profiles
    p_order_id = profiles["order_id"]
    assert p_order_id["dtype"] == "integer"
    assert p_order_id["null_count"] == 0
    assert p_order_id["null_pct"] == 0.0
    assert p_order_id["distinct_count"] == 30
    assert p_order_id["distinct_ratio"] == 1.0
    assert p_order_id["sample_values"] == [1, 2, 3, 4, 5]
    assert p_order_id["min"] == 1
    assert p_order_id["max"] == 30
    assert p_order_id["avg_length"] is None
    assert p_order_id["looks_like_id"] is True
    
    # Assert - check customer_id
    assert "customer_id" in profiles
    p_cust_id = profiles["customer_id"]
    assert p_cust_id["dtype"] == "text"
    assert p_cust_id["null_count"] == 0
    assert p_cust_id["null_pct"] == 0.0
    assert p_cust_id["distinct_count"] == 4
    assert abs(p_cust_id["distinct_ratio"] - 4/30) < 1e-6
    assert p_cust_id["sample_values"] == ["C101", "C102", "C103", "C104", "C101"]
    assert p_cust_id["min"] is None
    assert p_cust_id["max"] is None
    assert p_cust_id["avg_length"] == 4.0
    assert p_cust_id["looks_like_id"] is True
    
    # Assert - check customer_name
    assert "customer_name" in profiles
    p_cust_name = profiles["customer_name"]
    assert p_cust_name["dtype"] == "text"
    assert p_cust_name["null_count"] == 0
    assert p_cust_name["distinct_count"] == 4
    assert p_cust_name["sample_values"] == ["Alice Smith", "Bob Jones", "Charlie Brown", "Diana Prince", "Alice Smith"]
    assert p_cust_name["min"] is None
    assert p_cust_name["max"] is None
    assert abs(p_cust_name["avg_length"] - 11.166666666666666) < 1e-6
    assert p_cust_name["looks_like_id"] is False

    # Assert - check price (float column)
    assert "price" in profiles
    p_price = profiles["price"]
    assert p_price["dtype"] == "float"
    assert p_price["min"] == 25.50
    assert p_price["max"] == 299.99

    # Assert - check order_date (date column)
    assert "order_date" in profiles
    p_date = profiles["order_date"]
    assert p_date["dtype"] == "date"
    assert isinstance(p_date["min"], datetime)
    assert p_date["min"] == datetime(2026, 7, 1)
    assert p_date["max"] == datetime(2026, 7, 15)

def test_profiler_types_and_nulls():
    # Arrange: synthetic dataframe to test types, nulls, and edge cases
    df = pd.DataFrame({
        "all_nulls": [None, None, None],
        "booleans": [True, False, None],
        "bool_strings": ["true", "false", None],
        "dates_mixed": ["2026-01-01", None, "2026-01-03"],
        "text_with_nulls": ["abc", None, "abcde"]
    })
    
    # Act
    profiles = profile_dataframe(df)
    
    # Assert
    assert profiles["all_nulls"]["dtype"] == "text"
    assert profiles["all_nulls"]["null_count"] == 3
    assert profiles["all_nulls"]["null_pct"] == 1.0
    
    assert profiles["booleans"]["dtype"] == "boolean"
    assert profiles["booleans"]["sample_values"] == [True, False]
    
    assert profiles["bool_strings"]["dtype"] == "boolean"
    assert profiles["bool_strings"]["sample_values"] == ["true", "false"]
    
    assert profiles["dates_mixed"]["dtype"] == "date"
    assert profiles["dates_mixed"]["min"] == datetime(2026, 1, 1)
    assert profiles["dates_mixed"]["max"] == datetime(2026, 1, 3)
    
    assert profiles["text_with_nulls"]["dtype"] == "text"
    assert profiles["text_with_nulls"]["avg_length"] == 4.0  # (3 + 5) / 2
    assert profiles["text_with_nulls"]["sample_values"] == ["abc", "abcde"]

def test_profiler_boolean_inference_heuristics():
    # Arrange: synthetic dataframe testing boolean heuristic vs integers
    df = pd.DataFrame({
        "binary_int": [0, 1, 0, 1],
        "non_binary_int": [0, 1, 2, None],
        "yes_no_null": ["yes", "no", None, None],
        "yes_maybe": ["yes", "maybe", None, None]
    })
    
    # Act
    profiles = profile_dataframe(df)
    
    # Assert
    assert profiles["binary_int"]["dtype"] == "boolean"
    assert profiles["non_binary_int"]["dtype"] == "integer"
    assert profiles["yes_no_null"]["dtype"] == "boolean"
    assert profiles["yes_maybe"]["dtype"] == "text"

def test_profile_tables():
    # Arrange
    tables = {
        "t1": pd.DataFrame({"id": [1, 2]})
    }
    # Act
    result = profile_tables(tables)
    # Assert
    assert "t1" in result
    assert "id" in result["t1"]
    assert result["t1"]["id"]["dtype"] == "integer"
