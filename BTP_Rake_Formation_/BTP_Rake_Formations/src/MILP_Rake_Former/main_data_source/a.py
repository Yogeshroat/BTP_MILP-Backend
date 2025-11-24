"""
SAIL Bokaro Steel Plant - Rake Formation Optimization
Data Generation and Preprocessing Pipeline for MILP Solver

This script generates synthetic data based on SAIL Bokaro operations and 
preprocesses it for MILP (Strategic) and CP-SAT (Tactical) solvers.
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json

# ============================================================================
# PART 1: DATA GENERATION - ERP Orders
# ============================================================================

def generate_erp_orders(num_orders=100, start_date='2024-01-01'):
    """
    Generate synthetic ERP orders from Bokaro Steel Plant to various customers
    """
    np.random.seed(42)
    
    # SAIL Bokaro Product Categories
    products = [
        {'name': 'Hot_Rolled_Coil', 'weight_per_unit': 25, 'price': 45000},
        {'name': 'Cold_Rolled_Sheet', 'weight_per_unit': 20, 'price': 52000},
        {'name': 'Galvanized_Sheet', 'weight_per_unit': 22, 'price': 58000},
        {'name': 'HR_Plate', 'weight_per_unit': 30, 'price': 48000},
        {'name': 'Steel_Slab', 'weight_per_unit': 35, 'price': 42000}
    ]
    
    # Major customer locations across India
    destinations = [
        {'city': 'Mumbai', 'state': 'Maharashtra', 'distance_km': 1650, 'zone': 'WR'},
        {'city': 'Delhi', 'state': 'Delhi', 'distance_km': 1200, 'zone': 'NR'},
        {'city': 'Chennai', 'state': 'Tamil Nadu', 'distance_km': 1850, 'zone': 'SR'},
        {'city': 'Kolkata', 'state': 'West Bengal', 'distance_km': 420, 'zone': 'ER'},
        {'city': 'Bangalore', 'state': 'Karnataka', 'distance_km': 1950, 'zone': 'SWR'},
        {'city': 'Hyderabad', 'state': 'Telangana', 'distance_km': 1300, 'zone': 'SCR'},
        {'city': 'Ahmedabad', 'state': 'Gujarat', 'distance_km': 1750, 'zone': 'WR'},
        {'city': 'Pune', 'state': 'Maharashtra', 'distance_km': 1580, 'zone': 'CR'},
        {'city': 'Jaipur', 'state': 'Rajasthan', 'distance_km': 1100, 'zone': 'NWR'},
        {'city': 'Ludhiana', 'state': 'Punjab', 'distance_km': 1450, 'zone': 'NR'}
    ]
    
    orders = []
    base_date = datetime.strptime(start_date, '%Y-%m-%d')
    
    for i in range(num_orders):
        product = np.random.choice(products)
        destination = np.random.choice(destinations)
        
        # Order quantity (in tonnes)
        quantity_tonnes = np.random.randint(500, 3000)
        
        # Order date and required delivery date
        order_date = base_date + timedelta(days=np.random.randint(0, 30))
        delivery_date = order_date + timedelta(days=np.random.randint(7, 21))
        
        # Priority (1=High, 2=Medium, 3=Low)
        priority = np.random.choice([1, 2, 3], p=[0.2, 0.5, 0.3])
        
        orders.append({
            'order_id': f'ORD_{i+1:05d}',
            'order_date': order_date.strftime('%Y-%m-%d'),
            'product_type': product['name'],
            'quantity_tonnes': quantity_tonnes,
            'destination_city': destination['city'],
            'destination_state': destination['state'],
            'distance_km': destination['distance_km'],
            'railway_zone': destination['zone'],
            'required_delivery_date': delivery_date.strftime('%Y-%m-%d'),
            'priority': priority,
            'customer_type': np.random.choice(['Automotive', 'Construction', 'Manufacturing', 'Infrastructure']),
            'revenue': quantity_tonnes * product['price'] / 1000  # Revenue in thousands
        })
    
    return pd.DataFrame(orders)


# ============================================================================
# PART 2: DATA GENERATION - MES Production Schedule
# ============================================================================

def generate_mes_production(days=30, start_date='2024-01-01'):
    """
    Generate Manufacturing Execution System (MES) data showing daily production capacity
    """
    np.random.seed(43)
    
    base_date = datetime.strptime(start_date, '%Y-%m-%d')
    
    # Bokaro capacity: ~4.5 MT liquid steel annually = ~12,300 tonnes/day
    base_capacity = 12300
    
    production_schedule = []
    
    for day in range(days):
        current_date = base_date + timedelta(days=day)
        
        # Capacity varies due to maintenance, holidays, etc.
        capacity_factor = np.random.uniform(0.85, 1.0)
        if current_date.weekday() == 6:  # Sunday - reduced operations
            capacity_factor *= 0.7
        
        daily_capacity = int(base_capacity * capacity_factor)
        
        production_schedule.append({
            'date': current_date.strftime('%Y-%m-%d'),
            'day_of_week': current_date.strftime('%A'),
            'available_capacity_tonnes': daily_capacity,
            'blast_furnace_1_status': np.random.choice(['Running', 'Maintenance'], p=[0.95, 0.05]),
            'blast_furnace_2_status': np.random.choice(['Running', 'Maintenance'], p=[0.95, 0.05]),
            'sms_capacity_percent': int(capacity_factor * 100),
            'available_for_dispatch_tonnes': int(daily_capacity * 0.9)  # 90% available for immediate dispatch
        })
    
    return pd.DataFrame(production_schedule)


# ============================================================================
# PART 3: DATA GENERATION - Wagon Inventory (TMS)
# ============================================================================

def generate_wagon_inventory():
    """
    Generate Transportation Management System (TMS) wagon availability data
    Based on Indian Railways standard wagon types
    """
    np.random.seed(44)
    
    # Standard Indian Railways wagon types for steel transport
    wagon_types = [
        {'type': 'BOXN', 'capacity_tonnes': 58, 'length_m': 13.5, 'suitable_for': 'Coils,Sheets', 'cost_per_km': 8},
        {'type': 'BCN', 'capacity_tonnes': 61, 'length_m': 12.8, 'suitable_for': 'Coils,Plates', 'cost_per_km': 8.5},
        {'type': 'BOST', 'capacity_tonnes': 65, 'length_m': 13.2, 'suitable_for': 'Slabs', 'cost_per_km': 9},
        {'type': 'BRH', 'capacity_tonnes': 55, 'length_m': 13.0, 'suitable_for': 'Plates,Slabs', 'cost_per_km': 8.2},
        {'type': 'BOY', 'capacity_tonnes': 60, 'length_m': 12.9, 'suitable_for': 'General', 'cost_per_km': 7.8}
    ]
    
    wagons = []
    wagon_id_counter = 1
    
    for wagon_type in wagon_types:
        # Number of wagons of each type available (realistic inventory)
        num_wagons = np.random.randint(40, 80)
        
        for _ in range(num_wagons):
            # Current location (some at plant, some in transit, some at depots)
            location_status = np.random.choice(
                ['At_Bokaro_Plant', 'In_Transit', 'At_Destination', 'Under_Maintenance'],
                p=[0.4, 0.3, 0.2, 0.1]
            )
            
            # Availability date (when wagon will be available)
            days_until_available = 0 if location_status == 'At_Bokaro_Plant' else np.random.randint(1, 7)
            
            wagons.append({
                'wagon_id': f'{wagon_type["type"]}_{wagon_id_counter:05d}',
                'wagon_type': wagon_type['type'],
                'capacity_tonnes': wagon_type['capacity_tonnes'],
                'length_meters': wagon_type['length_m'],
                'suitable_for_products': wagon_type['suitable_for'],
                'current_status': location_status,
                'available_from_date': (datetime.now() + timedelta(days=days_until_available)).strftime('%Y-%m-%d'),
                'maintenance_due_days': np.random.randint(30, 180),
                'cost_per_km': wagon_type['cost_per_km'],
                'max_speed_kmph': 80,
                'age_years': np.random.randint(1, 15)
            })
            wagon_id_counter += 1
    
    return pd.DataFrame(wagons)


# ============================================================================
# PART 4: DATA GENERATION - Rake Configuration Constraints
# ============================================================================

def generate_rake_constraints():
    """
    Generate rake formation constraints based on Indian Railways norms
    """
    constraints = {
        'max_wagons_per_rake': 58,  # Standard freight rake
        'min_wagons_per_rake': 40,  # Minimum economic rake size
        'max_rake_length_m': 750,
        'max_rake_weight_tonnes': 4500,
        'locomotive_types': [
            {'type': 'WAG9', 'hauling_capacity_tonnes': 4500, 'available': 15},
            {'type': 'WAG7', 'hauling_capacity_tonnes': 4000, 'available': 20},
            {'type': 'WAP7', 'hauling_capacity_tonnes': 3500, 'available': 10}
        ],
        'avg_speed_loaded_kmph': 50,
        'avg_speed_empty_kmph': 65,
        'loading_time_hours': 6,
        'unloading_time_hours': 8,
        'turnaround_buffer_hours': 4
    }
    
    return constraints


# ============================================================================
# PART 5: DATA GENERATION - Railway Network Data
# ============================================================================

def generate_railway_network():
    """
    Generate railway network data - routes from Bokaro to major destinations
    """
    routes = [
        {
            'destination': 'Mumbai',
            'distance_km': 1650,
            'avg_transit_time_hours': 36,
            'route_code': 'BKR-CSTM',
            'via_junctions': 'Dhanbad-Gomoh-Gaya-Mughalsarai-Allahabad-Jhansi-Bhopal',
            'freight_tariff_per_tonne_km': 1.2,
            'track_congestion_factor': 1.3
        },
        {
            'destination': 'Delhi',
            'distance_km': 1200,
            'avg_transit_time_hours': 28,
            'route_code': 'BKR-NDLS',
            'via_junctions': 'Dhanbad-Koderma-Gaya-Mughalsarai-Kanpur-Tundla',
            'freight_tariff_per_tonne_km': 1.1,
            'track_congestion_factor': 1.2
        },
        {
            'destination': 'Chennai',
            'distance_km': 1850,
            'avg_transit_time_hours': 42,
            'route_code': 'BKR-MAS',
            'via_junctions': 'Dhanbad-Asansol-Kharagpur-Balasore-Vizag-Vijayawada',
            'freight_tariff_per_tonne_km': 1.25,
            'track_congestion_factor': 1.15
        },
        {
            'destination': 'Kolkata',
            'distance_km': 420,
            'avg_transit_time_hours': 12,
            'route_code': 'BKR-HWH',
            'via_junctions': 'Dhanbad-Asansol-Durgapur',
            'freight_tariff_per_tonne_km': 1.0,
            'track_congestion_factor': 1.1
        },
        {
            'destination': 'Bangalore',
            'distance_km': 1950,
            'avg_transit_time_hours': 45,
            'route_code': 'BKR-SBC',
            'via_junctions': 'Dhanbad-Asansol-Kharagpur-Vizag-Chennai-Jolarpettai',
            'freight_tariff_per_tonne_km': 1.3,
            'track_congestion_factor': 1.25
        }
    ]
    
    return pd.DataFrame(routes)


# ============================================================================
# PART 6: PREPROCESSING FOR MILP SOLVER
# ============================================================================

# def preprocess_for_milp(orders_df, production_df, wagons_df, constraints):
#     """
#     Aggregate and transform data for MILP strategic planning
    
#     MILP focuses on:
#     - Daily aggregate demand
#     - Total capacity constraints
#     - Route-level decisions
#     - Multi-day planning horizon
#     """
    
#     # 1. AGGREGATE ORDERS BY DATE AND DESTINATION
#     milp_demand = orders_df.groupby(['required_delivery_date', 'destination_city', 'railway_zone']).agg({
#         'quantity_tonnes': 'sum',
#         'order_id': 'count',
#         'revenue': 'sum',
#         'distance_km': 'first',
#         'priority': lambda x: (x == 1).sum()  # Count high priority orders
#     }).reset_index()
    
#     milp_demand.columns = ['date', 'destination', 'zone', 'total_demand_tonnes', 
#                            'num_orders', 'total_revenue', 'distance_km', 'high_priority_count']
    
#     # 2. AGGREGATE SUPPLY (PRODUCTION CAPACITY)
#     milp_supply = production_df[['date', 'available_for_dispatch_tonnes']].copy()
#     milp_supply.columns = ['date', 'daily_capacity_tonnes']
    
#     # 3. AGGREGATE WAGON AVAILABILITY BY TYPE
#     wagon_summary = wagons_df[wagons_df['current_status'] == 'At_Bokaro_Plant'].groupby('wagon_type').agg({
#         'wagon_id': 'count',
#         'capacity_tonnes': 'first',
#         'cost_per_km': 'first'
#     }).reset_index()
    
#     wagon_summary.columns = ['wagon_type', 'available_count', 'capacity_tonnes', 'cost_per_km']
    
#     # 4. CREATE DECISION VARIABLE STRUCTURE
#     # For MILP: Number of rakes to send from Bokaro to destination d on day t
    
#     # Merge demand and supply
#     milp_data = pd.merge(milp_demand, milp_supply, on='date', how='outer')
#     milp_data = milp_data.fillna(0)
    
#     # 5. CALCULATE REQUIRED RAKES
#     # Assuming average rake capacity of 2500 tonnes (approx 45 BOXN wagons)
#     avg_rake_capacity = 2500
#     milp_data['min_rakes_required'] = np.ceil(milp_data['total_demand_tonnes'] / avg_rake_capacity).astype(int)
    
#     # 6. ADD COST PARAMETERS
#     milp_data['transport_cost_estimate'] = (
#         milp_data['total_demand_tonnes'] * 
#         milp_data['distance_km'] * 
#         8.0  # Average cost per tonne-km
#     )
    
#     # 7. PRIORITY WEIGHTS FOR OBJECTIVE FUNCTION
#     milp_data['priority_weight'] = 1.0 + (milp_data['high_priority_count'] / milp_data['num_orders']) * 0.5
    
#     # 8. CREATE CONSTRAINT PARAMETERS
#     constraints_df = pd.DataFrame([{
#         'max_daily_production': production_df['available_for_dispatch_tonnes'].max(),
#         'avg_daily_production': production_df['available_for_dispatch_tonnes'].mean(),
#         'max_wagons_available': len(wagons_df[wagons_df['current_status'] == 'At_Bokaro_Plant']),
#         'max_rakes_per_day': 8,  # Operational constraint
#     }])
    
#     return {
#         'demand_supply': milp_data,
#         'wagon_types': wagon_summary,
#         'constraints': constraints_df
#     }


# ============================================================================
# PART 7: PREPROCESSING FOR CP-SAT SOLVER (Tactical)
# ============================================================================

def preprocess_for_cpsat(orders_df, wagons_df, constraints):
    """
    Detailed preprocessing for CP-SAT tactical scheduling
    
    CP-SAT focuses on:
    - Individual wagon assignments
    - Exact rake composition
    - Minute-level timing constraints
    - Compatibility constraints
    """
    
    # 1. FILTER AVAILABLE WAGONS
    available_wagons = wagons_df[wagons_df['current_status'] == 'At_Bokaro_Plant'].copy()
    
    # 2. CREATE ORDER-WAGON COMPATIBILITY MATRIX
    compatibility = []
    
    for _, order in orders_df.iterrows():
        for _, wagon in available_wagons.iterrows():
            # Check if wagon type is suitable for product
            if order['product_type'].replace('_', ' ') in wagon['suitable_for_products'] or \
               'General' in wagon['suitable_for_products']:
                
                compatibility.append({
                    'order_id': order['order_id'],
                    'wagon_id': wagon['wagon_id'],
                    'wagon_type': wagon['wagon_type'],
                    'compatible': 1,
                    'wagon_capacity': wagon['capacity_tonnes'],
                    'order_quantity': order['quantity_tonnes']
                })
    
    compatibility_df = pd.DataFrame(compatibility)
    
    # 3. CALCULATE LOADING SLOTS (15-minute intervals)
    # Assume loading bay can handle 4 wagons simultaneously
    loading_schedule = []
    slots_per_day = 96  # 24 hours * 4 (15-min slots)
    
    for day in range(7):  # Weekly schedule
        for slot in range(slots_per_day):
            loading_schedule.append({
                'day': day,
                'slot': slot,
                'start_time_minutes': slot * 15,
                'available_bays': 4,
                'is_night_shift': 1 if (slot * 15 >= 1320 or slot * 15 < 360) else 0  # 10 PM to 6 AM
            })
    
    loading_slots_df = pd.DataFrame(loading_schedule)
    
    # 4. CREATE RAKE FORMATION CONSTRAINTS
    rake_constraints = pd.DataFrame([{
        'min_wagons': constraints['min_wagons_per_rake'],
        'max_wagons': constraints['max_wagons_per_rake'],
        'max_length_m': constraints['max_rake_length_m'],
        'max_weight_tonnes': constraints['max_rake_weight_tonnes'],
        'loading_time_per_wagon_minutes': 20,
        'coupling_time_per_wagon_minutes': 5
    }])
    
    # 5. CREATE WAGON-TO-ORDER ASSIGNMENT VARIABLES
    # Each row represents a possible assignment
    assignments = compatibility_df.copy()
    assignments['load_time_minutes'] = 20  # Time to load one wagon
    assignments['num_wagons_needed'] = np.ceil(
        assignments['order_quantity'] / assignments['wagon_capacity']
    ).astype(int)
    
    return {
        'wagon_inventory': available_wagons,
        'order_wagon_compatibility': compatibility_df,
        'loading_slots': loading_slots_df,
        'rake_constraints': rake_constraints,
        'assignments': assignments
    }


# ============================================================================
# PART 8: EXPORT FUNCTIONS
# ============================================================================

def export_to_csv(data_dict, prefix='sail_data'):
    """
    Export all dataframes to CSV files
    """
    for name, df in data_dict.items():
        filename = f'{prefix}_{name}.csv'
        df.to_csv(filename, index=False)
        print(f"Exported: {filename} ({len(df)} rows)")









def preprocess_for_milp(orders_df, production_df, wagons_df, constraints):
    """
    Aggregate and transform data for MILP strategic planning
    (fixed handling of missing categorical values and division-by-zero).
    """
    # 1. AGGREGATE ORDERS BY DATE AND DESTINATION
    milp_demand = orders_df.groupby(
        ['required_delivery_date', 'destination_city', 'railway_zone']
    ).agg({
        'quantity_tonnes': 'sum',
        'order_id': 'count',
        'revenue': 'sum',
        'distance_km': 'first',
        'priority': lambda x: (x == 1).sum()  # Count high priority orders
    }).reset_index()

    milp_demand.columns = [
        'date', 'destination', 'zone', 'total_demand_tonnes',
        'num_orders', 'total_revenue', 'distance_km', 'high_priority_count'
    ]

    # 2. AGGREGATE SUPPLY (PRODUCTION CAPACITY)
    milp_supply = production_df[['date', 'available_for_dispatch_tonnes']].copy()
    milp_supply.columns = ['date', 'daily_capacity_tonnes']

    # 3. AGGREGATE WAGON AVAILABILITY BY TYPE
    wagon_summary = wagons_df[wagons_df['current_status'] == 'At_Bokaro_Plant'].groupby('wagon_type').agg({
        'wagon_id': 'count',
        'capacity_tonnes': 'first',
        'cost_per_km': 'first'
    }).reset_index()
    wagon_summary.columns = ['wagon_type', 'available_count', 'capacity_tonnes', 'cost_per_km']

    # 4. MERGE DEMAND AND SUPPLY (handle missing categoricals/numerics separately)
    milp_data = pd.merge(milp_demand, milp_supply, on='date', how='outer', validate='m:1')
    # Fill numeric columns with 0
    numeric_cols = ['total_demand_tonnes', 'num_orders', 'total_revenue', 'distance_km', 'high_priority_count', 'daily_capacity_tonnes']
    for c in numeric_cols:
        if c in milp_data.columns:
            milp_data[c] = milp_data[c].fillna(0)

    # Fill categorical columns with meaningful strings (avoid mixed types)
    if 'destination' in milp_data.columns:
        milp_data['destination'] = milp_data['destination'].fillna('Bokaro_Plant').astype(str)
    if 'zone' in milp_data.columns:
        milp_data['zone'] = milp_data['zone'].fillna('PLANT').astype(str)
    if 'date' in milp_data.columns:
        milp_data['date'] = milp_data['date'].astype(str)

    # 5. CALCULATE REQUIRED RAKES
    avg_rake_capacity = 2500
    milp_data['min_rakes_required'] = np.ceil(milp_data['total_demand_tonnes'] / avg_rake_capacity).astype(int)

    # 6. ADD COST PARAMETERS
    milp_data['transport_cost_estimate'] = (
        milp_data['total_demand_tonnes'] * 
        milp_data['distance_km'] * 
        8.0
    )

    # 7. PRIORITY WEIGHTS (guard against division by zero)
    milp_data['priority_weight'] = np.where(
        milp_data['num_orders'] > 0,
        1.0 + (milp_data['high_priority_count'] / milp_data['num_orders']) * 0.5,
        1.0
    )

    # 8. CREATE CONSTRAINT PARAMETERS
    constraints_df = pd.DataFrame([{
        'max_daily_production': production_df['available_for_dispatch_tonnes'].max(),
        'avg_daily_production': production_df['available_for_dispatch_tonnes'].mean(),
        'max_wagons_available': len(wagons_df[wagons_df['current_status'] == 'At_Bokaro_Plant']),
        'max_rakes_per_day': 8,
    }])

    return {
        'demand_supply': milp_data,
        'wagon_types': wagon_summary,
        'constraints': constraints_df
    }


def export_milp_format(milp_data):
    """
    Export data in MILP-specific format (fixed to ensure sets are strings).
    """
    demand_supply = milp_data['demand_supply'].copy()

    # Ensure destination/zone/date are strings for safe sorting and JSON export
    demand_supply['destination'] = demand_supply['destination'].astype(str)
    demand_supply['zone'] = demand_supply['zone'].astype(str)
    demand_supply['date'] = demand_supply['date'].astype(str)

    milp_export = {
        'sets': {
            'destinations': sorted(list(set(demand_supply['destination'].tolist()))),
            'dates': sorted(list(set(demand_supply['date'].tolist()))),
            'zones': sorted(list(set(demand_supply['zone'].tolist())))
        },
        'parameters': {
            'demand': demand_supply[['date', 'destination', 'total_demand_tonnes']].to_dict('records'),
            'capacity': demand_supply[['date', 'daily_capacity_tonnes']].to_dict('records'),
            'distance': demand_supply[['destination', 'distance_km']].drop_duplicates().to_dict('records'),
            'cost_per_tonne_km': 8.0,
            'revenue': demand_supply[['date', 'destination', 'total_revenue']].to_dict('records'),
            'priority': demand_supply[['date', 'destination', 'priority_weight']].to_dict('records')
        },
        'constraints': milp_data['constraints'].to_dict('records')[0],
        'wagon_types': milp_data['wagon_types'].to_dict('records')
    }

    # Write JSON and CSV outputs
    with open('sail_milp_input.json', 'w') as f:
        json.dump(milp_export, f, indent=2, default=str)

    pivot_demand = demand_supply.pivot_table(
        index='date',
        columns='destination',
        values='total_demand_tonnes',
        fill_value=0
    )
    pivot_demand.to_csv('sail_milp_demand_matrix.csv')

    print("Exported: sail_milp_input.json")
    print("Exported: sail_milp_demand_matrix.csv")
















# def export_milp_format(milp_data):
#     """
#     Export data in MILP-specific format (for solvers like Gurobi, CPLEX, PuLP)
    
#     Format: Structured for linear/integer programming
#     """
    
#     # DECISION VARIABLES STRUCTURE
#     # x[d,t] = number of rakes sent to destination d on day t
    
#     demand_supply = milp_data['demand_supply']
    
#     # Create indexed structure
#     milp_export = {
#         'sets': {
#             'destinations': sorted(demand_supply['destination'].unique().tolist()),
#             'dates': sorted(demand_supply['date'].unique().tolist()),
#             'zones': sorted(demand_supply['zone'].unique().tolist())
#         },
#         'parameters': {
#             'demand': demand_supply[['date', 'destination', 'total_demand_tonnes']].to_dict('records'),
#             'capacity': demand_supply[['date', 'daily_capacity_tonnes']].to_dict('records'),
#             'distance': demand_supply[['destination', 'distance_km']].drop_duplicates().to_dict('records'),
#             'cost_per_tonne_km': 8.0,
#             'revenue': demand_supply[['date', 'destination', 'total_revenue']].to_dict('records'),
#             'priority': demand_supply[['date', 'destination', 'priority_weight']].to_dict('records')
#         },
#         'constraints': milp_data['constraints'].to_dict('records')[0],
#         'wagon_types': milp_data['wagon_types'].to_dict('records')
#     }
    
#     # Export as JSON for easy parsing
#     with open('sail_milp_input.json', 'w') as f:
#         json.dump(milp_export, f, indent=2, default=str)
    
#     print("Exported: sail_milp_input.json")
    
#     # Also export as CSV matrices
#     pivot_demand = demand_supply.pivot_table(
#         index='date', 
#         columns='destination', 
#         values='total_demand_tonnes', 
#         fill_value=0
#     )
#     pivot_demand.to_csv('sail_milp_demand_matrix.csv')
#     print("Exported: sail_milp_demand_matrix.csv")


# ============================================================================
# MAIN EXECUTION
# ============================================================================

if __name__ == "__main__":
    print("=" * 80)
    print("SAIL BOKARO - RAKE OPTIMIZATION DATA GENERATOR")
    print("=" * 80)
    
    # Generate all datasets
    print("\n1. Generating ERP Orders...")
    orders = generate_erp_orders(num_orders=200)
    print(f"   Generated {len(orders)} orders")
    
    print("\n2. Generating MES Production Schedule...")
    production = generate_mes_production(days=30)
    print(f"   Generated {len(production)} days of production data")
    
    print("\n3. Generating Wagon Inventory...")
    wagons = generate_wagon_inventory()
    print(f"   Generated {len(wagons)} wagons")
    
    print("\n4. Loading Rake Constraints...")
    constraints = generate_rake_constraints()
    print(f"   Loaded rake formation constraints")
    
    print("\n5. Generating Railway Network Data...")
    network = generate_railway_network()
    print(f"   Generated {len(network)} routes")
    
    # Preprocess for solvers
    print("\n" + "=" * 80)
    print("PREPROCESSING FOR SOLVERS")
    print("=" * 80)
    
    print("\n6. Preprocessing for MILP (Strategic Planning)...")
    milp_data = preprocess_for_milp(orders, production, wagons, constraints)
    print("   ✓ Aggregated demand-supply data")
    print("   ✓ Created decision variable structure")
    print("   ✓ Calculated cost parameters")
    
    print("\n7. Preprocessing for CP-SAT (Tactical Scheduling)...")
    cpsat_data = preprocess_for_cpsat(orders, wagons, constraints)
    print("   ✓ Created wagon-order compatibility matrix")
    print("   ✓ Generated loading slot schedule")
    print("   ✓ Prepared assignment variables")
    
    # Export all data
    print("\n" + "=" * 80)
    print("EXPORTING DATA FILES")
    print("=" * 80)
    
    print("\n8. Exporting Raw Data...")
    raw_data = {
        'erp_orders': orders,
        'mes_production': production,
        'tms_wagons': wagons,
        'railway_network': network
    }
    export_to_csv(raw_data, prefix='sail_raw')
    
    print("\n9. Exporting MILP Format...")
    export_milp_format(milp_data)
    
    # Export MILP preprocessed data
    milp_export = {
        'milp_demand_supply': milp_data['demand_supply'],
        'milp_wagon_types': milp_data['wagon_types'],
        'milp_constraints': milp_data['constraints']
    }
    export_to_csv(milp_export, prefix='sail_milp')
    
    print("\n10. Exporting CP-SAT Format...")
    cpsat_export = {
        'cpsat_available_wagons': cpsat_data['wagon_inventory'],
        'cpsat_compatibility': cpsat_data['order_wagon_compatibility'],
        'cpsat_loading_slots': cpsat_data['loading_slots'],
        'cpsat_rake_constraints': cpsat_data['rake_constraints'],
        'cpsat_assignments': cpsat_data['assignments']
    }
    export_to_csv(cpsat_export, prefix='sail_cpsat')
    
    print("\n" + "=" * 80)
    print("DATA GENERATION COMPLETE!")
    print("=" * 80)
    print("\nGenerated Files Summary:")
    print("------------------------")
    print("Raw Data (4 files):")
    print("  - sail_raw_erp_orders.csv")
    print("  - sail_raw_mes_production.csv")
    print("  - sail_raw_tms_wagons.csv")
    print("  - sail_raw_railway_network.csv")
    print("\nMILP Data (4 files):")
    print("  - sail_milp_demand_supply.csv")
    print("  - sail_milp_wagon_types.csv")
    print("  - sail_milp_constraints.csv")
    print("  - sail_milp_input.json")
    print("  - sail_milp_demand_matrix.csv")
    print("\nCP-SAT Data (5 files):")
    print("  - sail_cpsat_available_wagons.csv")
    print("  - sail_cpsat_compatibility.csv")
    print("  - sail_cpsat_loading_slots.csv")
    print("  - sail_cpsat_rake_constraints.csv")
    print("  - sail_cpsat_assignments.csv")
    
    print("\n" + "=" * 80)
    print("NEXT STEPS:")
    print("=" * 80)
    print("1. Use MILP data for strategic planning (weekly/monthly)")
    print("2. Use CP-SAT data for tactical scheduling (daily/hourly)")
    print("3. Feed MILP output (rake allocations) to CP-SAT for detailed scheduling")
    print("4. Implement Large Neighborhood Search (LNS) for real-time optimization")