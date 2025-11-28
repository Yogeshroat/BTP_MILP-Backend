"""Configuration settings for the replanner"""
import os

# API Configuration
BASE_URL = "http://10.10.21.213:8000"
ENDPOINTS = {
    'baseline_plan': "/get-optimized-plan",
    'summary': "/get-summary", 
    'rake_allocations': "/get-rake-allocations",
    'unplanned_orders': "/get-unplanned-orders",
    'customers': "/customers",
    'customer_products': "/customer_products",
    'stockyard_products': "/stockyard_products",
    'stockyard_locations': "/stockyard_locations",
    'stockyard_customer_distances': "/stockyard_customer_distances",
    'bokaro_stockyard_distances': "/bokaro_stockyard_distances",
    'customer_priority': "/customer_priority",
    'stockyard_replenishment': "/stockyard_replenishment",
    'product_wagon_compatibility': "/product_wagon_compatibility",
    'system_status': "/system-status"
}

# LNS Configuration
LNS_CONFIG = {
    "time_limit_seconds": 30,
    "max_iterations": 20,
    "max_no_improvement": 10,
    "initial_destruction_rate": 0.3,
    "max_destruction_rate": 0.6,
    "temperature": 100.0,
    "cooling_rate": 0.95,
    "cp_time_limit_seconds": 10,
    
    # New order priority
    "new_order_priority_weight": 1000.0,
}

# CP-SAT Parameters
CP_PARAMS = {
    'num_search_workers': 8,
    'max_time_in_seconds': 30,
    'log_search_progress': False
}