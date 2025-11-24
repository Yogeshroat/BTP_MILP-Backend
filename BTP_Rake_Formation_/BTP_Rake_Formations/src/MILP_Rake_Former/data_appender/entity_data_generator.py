#!/usr/bin/env python3
"""
Entity Data Generator
Writes CSV/JSON entity datasets into data_appender/entity_datasets/
Run this first to create datasets used by the MILP optimizer.
"""

import pandas as pd
import numpy as np
from datetime import datetime
import os
from math import radians, sin, cos, sqrt, atan2
import time
import json

# -----------------------------
# Helper: Haversine distance
# -----------------------------
def calculate_distance_haversine(lat1, lon1, lat2, lon2):
    R = 6371.0  # Earth radius km
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c

# -----------------------------
# Part 1: CMO stockyards
# -----------------------------
def generate_cmo_stockyard_entities(num_stockyards=8, seed=None):
    if seed is not None:
        np.random.seed(seed)

    products_master = [
        {'product_id': 'PROD_HRC_001', 'product_name': 'Hot Rolled Coil', 'loading_cost': 1200},
        {'product_id': 'PROD_CRS_001', 'product_name': 'Cold Rolled Sheet', 'loading_cost': 1300},
        {'product_id': 'PROD_GI_001', 'product_name': 'Galvanized Sheet', 'loading_cost': 1400},
        {'product_id': 'PROD_HRP_001', 'product_name': 'HR Plate', 'loading_cost': 1500},
        {'product_id': 'PROD_SLB_001', 'product_name': 'Steel Slab', 'loading_cost': 1600},
    ]

    wagon_types = [
        {'type': 'BOXN', 'size_tonnes': 58},
        {'type': 'BCN', 'size_tonnes': 61},
        {'type': 'BOST', 'size_tonnes': 65},
        {'type': 'BRH', 'size_tonnes': 55},
        {'type': 'BOY', 'size_tonnes': 60},
    ]

    product_wagon_map = {
        'PROD_HRC_001': ['BOXN', 'BOY'],
        'PROD_CRS_001': ['BOXN', 'BOY'],
        'PROD_GI_001': ['BOXN', 'BOY'],
        'PROD_HRP_001': ['BCN', 'BRH', 'BOY'],
        'PROD_SLB_001': ['BOST', 'BRH'],
    }

    cities = [
        {'city': 'Mumbai', 'state': 'Maharashtra', 'pincode': '400001'},
        {'city': 'Delhi', 'state': 'Delhi', 'pincode': '110001'},
        {'city': 'Chennai', 'state': 'Tamil Nadu', 'pincode': '600001'},
        {'city': 'Kolkata', 'state': 'West Bengal', 'pincode': '700001'},
        {'city': 'Bangalore', 'state': 'Karnataka', 'pincode': '560001'},
        {'city': 'Hyderabad', 'state': 'Telangana', 'pincode': '500001'},
        {'city': 'Ahmedabad', 'state': 'Gujarat', 'pincode': '380001'},
        {'city': 'Pune', 'state': 'Maharashtra', 'pincode': '411001'},
    ]

    stockyards = []
    stockyard_locations = []
    stockyard_products = []
    stockyard_rakes = []
    stockyard_wagons = []

    for i, city_info in enumerate(cities[:num_stockyards]):
        stockyard_id = f'CMO_SY_{i+1:03d}'
        location_id = f'CMO_LOC_{i+1:03d}'

        stockyards.append({
            'cmo_stockyard_id': stockyard_id,
            'stockyard_name': f'CMO Stockyard {city_info["city"]}',
            'city': city_info['city'],
            'state': city_info['state'],
            'pincode': city_info['pincode'],
        })

        stockyard_locations.append({
            'cmo_stockyard_location_id': location_id,
            'cmo_stockyard_id': stockyard_id,
            'location_name': f'{city_info["city"]} Location',
            'city': city_info['city'],
            'state': city_info['state'],
            'pincode': city_info['pincode'],
        })

        # 2-4 products per stockyard
        num_products = np.random.randint(2, 5)
        selected_products = np.random.choice(products_master, size=num_products, replace=False)

        for product in selected_products:
            wagon_type = np.random.choice(product_wagon_map.get(product['product_id'], ['BOY']))
            wagon_size = next(w['size_tonnes'] for w in wagon_types if w['type'] == wagon_type)

            # random available quantity 300 - 5000 tonnes
            quantity_available = int(np.random.randint(300, 5001))
            # quantity per wagon = wagon_size * utilization factor
            quantity_per_wagon = round(wagon_size * np.random.uniform(0.80, 0.95), 2)

            stockyard_products.append({
                'cmo_stockyard_location_id': location_id,
                'cmo_stockyard_id': stockyard_id,
                'product_id': product['product_id'],
                'product_name': product['product_name'],
                'loading_cost': product['loading_cost'],
                'quantity_available_tonnes': quantity_available,
                'quantity_per_wagon_tonnes': quantity_per_wagon,
                'wagon_type_required': wagon_type,
            })

        # create rakes (2-5 per stockyard)
        for rake_num in range(np.random.randint(2, 6)):
            stockyard_rakes.append({
                'cmo_stockyard_location_id': location_id,
                'cmo_stockyard_id': stockyard_id,
                'rake_id': f'{stockyard_id}_RAKE_{rake_num+1:02d}',
                'rake_capacity_wagons': int(np.random.randint(40, 58)),
                'rake_status': np.random.choice(['Available', 'In_Use', 'Maintenance'], p=[0.7, 0.2, 0.1]),
                'available_from_date': datetime.now().strftime('%Y-%m-%d'),
            })

        # create wagons (10-50 per wagon type)
        for w_type in wagon_types:
            num_wagons = int(np.random.randint(10, 51))
            for j in range(num_wagons):
                stockyard_wagons.append({
                    'cmo_stockyard_location_id': location_id,
                    'cmo_stockyard_id': stockyard_id,
                    'wagon_id': f'{stockyard_id}_{w_type["type"]}_{j+1:03d}',
                    'wagon_type': w_type['type'],
                    'wagon_size_tonnes': w_type['size_tonnes'],
                    'wagon_status': np.random.choice(['Available', 'In_Use', 'Maintenance'], p=[0.8, 0.15, 0.05]),
                    'available_from_date': datetime.now().strftime('%Y-%m-%d'),
                })

    return {
        'stockyards': pd.DataFrame(stockyards),
        'stockyard_locations': pd.DataFrame(stockyard_locations),
        'stockyard_products': pd.DataFrame(stockyard_products),
        'stockyard_rakes': pd.DataFrame(stockyard_rakes),
        'stockyard_wagons': pd.DataFrame(stockyard_wagons),
    }

# -----------------------------
# Part 2: Customers (UPDATED - Enhanced priority system 1-5)
# -----------------------------
def generate_customer_entities(num_customers=20, seed=None):
    if seed is not None:
        np.random.seed(seed)

    products_master = [
        {'product_id': 'PROD_HRC_001', 'product_name': 'Hot Rolled Coil'},
        {'product_id': 'PROD_CRS_001', 'product_name': 'Cold Rolled Sheet'},
        {'product_id': 'PROD_GI_001', 'product_name': 'Galvanized Sheet'},
        {'product_id': 'PROD_HRP_001', 'product_name': 'HR Plate'},
        {'product_id': 'PROD_SLB_001', 'product_name': 'Steel Slab'},
    ]

    customer_cities = [
        {'city': 'Mumbai', 'state': 'Maharashtra', 'pincode': '400008'},
        {'city': 'Delhi', 'state': 'Delhi', 'pincode': '110020'},
        {'city': 'Chennai', 'state': 'Tamil Nadu', 'pincode': '600013'},
        {'city': 'Kolkata', 'state': 'West Bengal', 'pincode': '700043'},
        {'city': 'Bangalore', 'state': 'Karnataka', 'pincode': '560100'},
        {'city': 'Hyderabad', 'state': 'Telangana', 'pincode': '500032'},
        {'city': 'Ahmedabad', 'state': 'Gujarat', 'pincode': '380009'},
        {'city': 'Pune', 'state': 'Maharashtra', 'pincode': '411001'},
        {'city': 'Jaipur', 'state': 'Rajasthan', 'pincode': '302001'},
        {'city': 'Ludhiana', 'state': 'Punjab', 'pincode': '141001'},
        {'city': 'Surat', 'state': 'Gujarat', 'pincode': '395001'},
        {'city': 'Kanpur', 'state': 'Uttar Pradesh', 'pincode': '208001'},
        {'city': 'Nagpur', 'state': 'Maharashtra', 'pincode': '440001'},
        {'city': 'Indore', 'state': 'Madhya Pradesh', 'pincode': '452001'},
        {'city': 'Coimbatore', 'state': 'Tamil Nadu', 'pincode': '641001'},
        {'city': 'Vadodara', 'state': 'Gujarat', 'pincode': '390001'},
        {'city': 'Visakhapatnam', 'state': 'Andhra Pradesh', 'pincode': '530001'},
        {'city': 'Bhopal', 'state': 'Madhya Pradesh', 'pincode': '462001'},
        {'city': 'Patna', 'state': 'Bihar', 'pincode': '800001'},
        {'city': 'Chandigarh', 'state': 'Chandigarh', 'pincode': '160001'},
    ]

    customers = []
    customer_locations = []
    customer_products = []

    # NEW: Enhanced customer priority with special requirements
    customer_priority_data = []

    for i, city_info in enumerate(customer_cities[:num_customers]):
        customer_id = f'CUST_{i+1:04d}'
        location_id = f'CUST_LOC_{i+1:04d}'

        # ENHANCED: Priority 1-5 with weighted distribution
        priority = int(np.random.choice([1, 2, 3, 4, 5], p=[0.1, 0.2, 0.3, 0.25, 0.15]))

        # Special requirements based on priority
        special_requirements_map = {
            1: 'URGENT_DELIVERY',
            2: 'HIGH_PRIORITY',
            3: 'STANDARD',
            4: 'LOW_PRIORITY',
            5: 'FLEXIBLE_DELIVERY'
        }
        special_req = special_requirements_map[priority]

        customers.append({
            'customer_id': customer_id,
            'customer_location_id': location_id,
            'customer_name': f'Customer {city_info["city"]}',
            'city': city_info['city'],
            'state': city_info['state'],
            'pincode': city_info['pincode'],
            'priority_weight': priority,  # Now 1-5
        })

        customer_locations.append({
            'customer_location_id': location_id,
            'customer_id': customer_id,
            'location_name': f'Customer Location {city_info["city"]}',
            'city': city_info['city'],
            'state': city_info['state'],
            'pincode': city_info['pincode'],
        })

        # NEW: Enhanced customer priority data
        customer_priority_data.append({
            'customer_id': customer_id,
            'priority_weight': priority,
            'special_requirements': special_req,
            'max_accepted_distance_km': 1000 - (priority * 150),  # Higher priority = longer distance allowed
            'preferred_stockyards': np.random.choice([1, 2, 3], p=[0.6, 0.3, 0.1])  # Preferred number of stockyards
        })

        # 1–4 unique products per customer (no duplicates)
        num_products = np.random.randint(1, 5)
        selected_products = np.random.choice(products_master, size=num_products, replace=False)

        # Create product list with quantities for this customer
        product_list = []
        quantity_list = []

        for p in selected_products:
            # ENHANCED: Quantity ranges based on priority (higher priority = smaller quantities allowed)
            max_quantity = [5000, 4000, 3000, 2000, 1000][priority-1]  # Lower priority = smaller max quantity
            quantity_required = int(np.random.randint(100, max_quantity))
            product_list.append(p['product_id'])
            quantity_list.append(quantity_required)

        # Single row per customer with product list
        customer_products.append({
            'customer_id': customer_id,
            'customer_location_id': location_id,
            'product_list': json.dumps(product_list),  # JSON string of product IDs
            'quantity_list': json.dumps(quantity_list),  # JSON string of quantities
            'priority_weight': priority,
        })

    return {
        'customers': pd.DataFrame(customers),
        'customer_locations': pd.DataFrame(customer_locations),
        'customer_products': pd.DataFrame(customer_products),
        'customer_priority': pd.DataFrame(customer_priority_data),  # NEW: Enhanced priority data
    }

# -----------------------------
# NEW: Part 3A - Stockyard Replenishment Schedule
# -----------------------------
def generate_stockyard_replenishment(stockyard_products_df, seed=None):
    if seed is not None:
        np.random.seed(seed)

    replenishment_data = []

    # For each stockyard product, generate 0-3 replenishment events
    for _, product_row in stockyard_products_df.iterrows():
        stockyard_id = product_row['cmo_stockyard_location_id']
        product_id = product_row['product_id']

        num_replenishments = np.random.randint(0, 4)  # 0 to 3 replenishment events

        for i in range(num_replenishments):
            time_index = np.random.randint(1, 6)  # Replenishment in time periods 1-5
            quantity = int(np.random.randint(500, 3001))  # 500-3000 tonnes

            replenishment_data.append({
                'cmo_stockyard_location_id': stockyard_id,
                'product_id': product_id,
                'time_index': time_index,
                'quantity_tonnes': quantity,
                'source': np.random.choice(['BOKARO_PLANT', 'OTHER_PLANT', 'TRANSFER'], p=[0.7, 0.2, 0.1]),
                'expected_arrival_days': time_index * 7,  # Rough estimate in days
            })

    return pd.DataFrame(replenishment_data)

# -----------------------------
# Part 3: Distance matrices
# -----------------------------
def generate_distance_matrices(stockyard_locations_df, customer_locations_df, seed=None):
    if seed is not None:
        np.random.seed(seed)

    coords = {
        'Mumbai': (19.0760, 72.8777), 'Delhi': (28.6139, 77.2090),
        'Chennai': (13.0827, 80.2707), 'Kolkata': (22.5726, 88.3639),
        'Bangalore': (12.9716, 77.5946), 'Hyderabad': (17.3850, 78.4867),
        'Ahmedabad': (23.0225, 72.5714), 'Pune': (18.5204, 73.8567),
        'Jaipur': (26.9124, 75.7873), 'Ludhiana': (30.9010, 75.8573),
        'Surat': (21.1702, 72.8311), 'Kanpur': (26.4499, 80.3319),
        'Nagpur': (21.1458, 79.0882), 'Indore': (22.7196, 75.8577),
        'Coimbatore': (11.0168, 76.9558), 'Vadodara': (22.3072, 73.1812),
        'Visakhapatnam': (17.6868, 83.2185), 'Bhopal': (23.2599, 77.4126),
        'Patna': (25.5941, 85.1376), 'Chandigarh': (30.7333, 76.7794),
    }
    bokaro = (23.6693, 86.1511)

    sc_dist = []
    bs_dist = []

    for _, s in stockyard_locations_df.iterrows():
        if s['city'] not in coords:
            continue
        s_lat, s_lon = coords[s['city']]

        for _, c in customer_locations_df.iterrows():
            if c['city'] not in coords:
                continue
            c_lat, c_lon = coords[c['city']]

            d = calculate_distance_haversine(s_lat, s_lon, c_lat, c_lon)
            # if nearly zero (same coords), add random 10-25 km; else scale by 1.1-1.3
            if abs(d) < 1e-6:
                d = np.random.uniform(10, 25)
            else:
                d *= np.random.uniform(1.1, 1.3)

            sc_dist.append({
                'cmo_stockyard_location_id': s['cmo_stockyard_location_id'],
                'cmo_stockyard_id': s['cmo_stockyard_id'],
                'customer_location_id': c['customer_location_id'],
                'customer_id': c['customer_id'],
                'distance_km': round(float(d), 2),
            })

        # bokaro -> stockyard distance
        d2 = calculate_distance_haversine(bokaro[0], bokaro[1], s_lat, s_lon)
        if abs(d2) < 1e-6:
            d2 = np.random.uniform(10, 25)
        else:
            d2 *= np.random.uniform(1.1, 1.3)

        bs_dist.append({
            'bokaro_plant_id': 'BOKARO_PLANT_001',
            'bokaro_plant_name': 'SAIL Bokaro Steel Plant',
            'cmo_stockyard_location_id': s['cmo_stockyard_location_id'],
            'cmo_stockyard_id': s['cmo_stockyard_id'],
            'distance_km': round(float(d2), 2),
        })

    return {
        'stockyard_customer_distances': pd.DataFrame(sc_dist),
        'bokaro_stockyard_distances': pd.DataFrame(bs_dist),
    }

# -----------------------------
# NEW: Part 4 - Generate Product-Wagon Compatibility Matrix
# -----------------------------
def generate_product_wagon_compatibility(seed=None):
    if seed is not None:
        np.random.seed(seed)

    products = ['PROD_HRC_001', 'PROD_CRS_001', 'PROD_GI_001', 'PROD_HRP_001', 'PROD_SLB_001']
    wagon_types = ['BOXN', 'BCN', 'BOST', 'BRH', 'BOY']

    compatibility = []

    # Define compatibility rules
    compatibility_rules = {
        'PROD_HRC_001': ['BOXN', 'BOY'],
        'PROD_CRS_001': ['BOXN', 'BOY'],
        'PROD_GI_001': ['BOXN', 'BOY'],
        'PROD_HRP_001': ['BCN', 'BRH', 'BOY'],
        'PROD_SLB_001': ['BOST', 'BRH']
    }

    for product in products:
        compatible_wagons = compatibility_rules.get(product, ['BOXN'])
        for wagon in wagon_types:
            is_compatible = 1 if wagon in compatible_wagons else 0
            compatibility.append({
                'product_id': product,
                'wagon_type': wagon,
                'is_compatible': is_compatible,
                'preference_score': np.random.randint(1, 6) if is_compatible else 0
            })

    return pd.DataFrame(compatibility)

# -----------------------------
# Export function
# -----------------------------
def export_entity_datasets(output_dir=None):
    base = os.path.abspath(os.path.dirname(__file__))
    if output_dir is None:
        output_dir = os.path.join(base)
        if os.path.basename(output_dir).lower() == 'data_appender':
            output_dir = os.path.join(output_dir, 'entity_datasets')
        else:
            output_dir = os.path.join(base, 'entity_datasets')
    os.makedirs(output_dir, exist_ok=True)

    # Use current timestamp as seed for variability
    current_seed = int(time.time()) % 10000

    print("="*80)
    print("SAIL BOKARO - ENHANCED ENTITY DATA GENERATOR")
    print(f"Exporting to: {os.path.abspath(output_dir)}")
    print(f"Using seed: {current_seed}")
    print("="*80)

    # Generate all datasets
    cmo = generate_cmo_stockyard_entities(seed=current_seed)
    cust = generate_customer_entities(seed=current_seed+1)
    dist = generate_distance_matrices(cmo['stockyard_locations'], cust['customer_locations'], seed=current_seed+2)

    # NEW: Generate additional datasets
    replenishment = generate_stockyard_replenishment(cmo['stockyard_products'], seed=current_seed+3)
    product_wagon_compat = generate_product_wagon_compatibility(seed=current_seed+4)

    all_data = {**cmo, **cust, **dist,
                'stockyard_replenishment': replenishment,
                'product_wagon_compatibility': product_wagon_compat}

    for name, df in all_data.items():
        csv_path = os.path.join(output_dir, f'{name}.csv')
        json_path = os.path.join(output_dir, f'{name}.json')
        df.to_csv(csv_path, index=False)
        df.to_json(json_path, orient='records', indent=2)
        print(f"✓ Exported {name}: {len(df)} records -> {csv_path}")

    # Generate summary report
    generate_summary_report(all_data, output_dir)

    print("\nAll enhanced entity datasets saved to:", os.path.abspath(output_dir))
    return all_data

# -----------------------------
# NEW: Generate Summary Report
# -----------------------------
def generate_summary_report(all_data, output_dir):
    """Generate a summary report of the generated data"""
    report = {
        "generation_timestamp": datetime.now().isoformat(),
        "datasets_generated": len(all_data),
        "summary": {}
    }

    for name, df in all_data.items():
        report["summary"][name] = {
            "records": len(df),
            "columns": list(df.columns),
            "sample_data": df.head(3).to_dict('records')
        }

    # Add priority distribution
    if 'customer_priority' in all_data:
        priority_dist = all_data['customer_priority']['priority_weight'].value_counts().to_dict()
        report["priority_distribution"] = priority_dist

    # Add stockyard coverage analysis
    if 'stockyard_products' in all_data:
        products_per_stockyard = all_data['stockyard_products'].groupby('cmo_stockyard_location_id')['product_id'].nunique()
        report["stockyard_coverage"] = {
            "avg_products_per_stockyard": round(products_per_stockyard.mean(), 2),
            "min_products": int(products_per_stockyard.min()),
            "max_products": int(products_per_stockyard.max())
        }

    report_path = os.path.join(output_dir, "data_generation_report.json")
    with open(report_path, 'w') as f:
        json.dump(report, f, indent=2)

    print(f"✓ Data generation report saved: {report_path}")

# -----------------------------
# MAIN
# -----------------------------
if __name__ == "__main__":
    export_entity_datasets()