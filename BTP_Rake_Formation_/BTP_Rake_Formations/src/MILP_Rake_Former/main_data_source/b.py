"""
SAIL Bokaro Steel Plant - Enhanced Rake Formation Optimization
Data Generation with Pincodes, Warehouses, and Route Preprocessing

This script generates synthetic data with:
- Pincode-based locations
- Multi-warehouse inventory system
- Comprehensive product specifications
- Route preprocessing for order fulfillment
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json
from itertools import product as itertools_product

# ============================================================================
# PART 1: MASTER DATA - LOCATIONS WITH PINCODES
# ============================================================================

def generate_location_master():
    """
    Generate master location data with actual pincodes
    """
    locations = [
        # Source: Bokaro Steel Plant
        {'location_id': 'LOC_001', 'location_name': 'SAIL Bokaro Steel Plant', 
         'pincode': '827001', 'city': 'Bokaro', 'state': 'Jharkhand', 
         'zone': 'ER', 'location_type': 'Plant', 'latitude': 23.6693, 'longitude': 86.1511},
        
        # SAIL Warehouses across India
        {'location_id': 'WH_001', 'location_name': 'SAIL Warehouse Mumbai', 
         'pincode': '400001', 'city': 'Mumbai', 'state': 'Maharashtra', 
         'zone': 'WR', 'location_type': 'Warehouse', 'latitude': 18.9388, 'longitude': 72.8354},
        
        {'location_id': 'WH_002', 'location_name': 'SAIL Warehouse Delhi', 
         'pincode': '110001', 'city': 'Delhi', 'state': 'Delhi', 
         'zone': 'NR', 'location_type': 'Warehouse', 'latitude': 28.6139, 'longitude': 77.2090},
        
        {'location_id': 'WH_003', 'location_name': 'SAIL Warehouse Chennai', 
         'pincode': '600001', 'city': 'Chennai', 'state': 'Tamil Nadu', 
         'zone': 'SR', 'location_type': 'Warehouse', 'latitude': 13.0827, 'longitude': 80.2707},
        
        {'location_id': 'WH_004', 'location_name': 'SAIL Warehouse Kolkata', 
         'pincode': '700001', 'city': 'Kolkata', 'state': 'West Bengal', 
         'zone': 'ER', 'location_type': 'Warehouse', 'latitude': 22.5726, 'longitude': 88.3639},
        
        {'location_id': 'WH_005', 'location_name': 'SAIL Warehouse Bangalore', 
         'pincode': '560001', 'city': 'Bangalore', 'state': 'Karnataka', 
         'zone': 'SWR', 'location_type': 'Warehouse', 'latitude': 12.9716, 'longitude': 77.5946},
        
        {'location_id': 'WH_006', 'location_name': 'SAIL Warehouse Hyderabad', 
         'pincode': '500001', 'city': 'Hyderabad', 'state': 'Telangana', 
         'zone': 'SCR', 'location_type': 'Warehouse', 'latitude': 17.3850, 'longitude': 78.4867},
        
        {'location_id': 'WH_007', 'location_name': 'SAIL Warehouse Ahmedabad', 
         'pincode': '380001', 'city': 'Ahmedabad', 'state': 'Gujarat', 
         'zone': 'WR', 'location_type': 'Warehouse', 'latitude': 23.0225, 'longitude': 72.5714},
        
        {'location_id': 'WH_008', 'location_name': 'SAIL Warehouse Pune', 
         'pincode': '411001', 'city': 'Pune', 'state': 'Maharashtra', 
         'zone': 'CR', 'location_type': 'Warehouse', 'latitude': 18.5204, 'longitude': 73.8567},
        
        # Customer Locations
        {'location_id': 'CUST_001', 'location_name': 'Customer Mumbai Central', 
         'pincode': '400008', 'city': 'Mumbai', 'state': 'Maharashtra', 
         'zone': 'WR', 'location_type': 'Customer', 'latitude': 18.9690, 'longitude': 72.8205},
        
        {'location_id': 'CUST_002', 'location_name': 'Customer Delhi Industrial Area', 
         'pincode': '110020', 'city': 'Delhi', 'state': 'Delhi', 
         'zone': 'NR', 'location_type': 'Customer', 'latitude': 28.6304, 'longitude': 77.2177},
        
        {'location_id': 'CUST_003', 'location_name': 'Customer Chennai Port', 
         'pincode': '600013', 'city': 'Chennai', 'state': 'Tamil Nadu', 
         'zone': 'SR', 'location_type': 'Customer', 'latitude': 13.0569, 'longitude': 80.2848},
        
        {'location_id': 'CUST_004', 'location_name': 'Customer Kolkata Docks', 
         'pincode': '700043', 'city': 'Kolkata', 'state': 'West Bengal', 
         'zone': 'ER', 'location_type': 'Customer', 'latitude': 22.5558, 'longitude': 88.3085},
        
        {'location_id': 'CUST_005', 'location_name': 'Customer Bangalore Electronics City', 
         'pincode': '560100', 'city': 'Bangalore', 'state': 'Karnataka', 
         'zone': 'SWR', 'location_type': 'Customer', 'latitude': 12.8456, 'longitude': 77.6603},
    ]
    
    return pd.DataFrame(locations)


# ============================================================================
# PART 2: PRODUCT MASTER WITH GRADES
# ============================================================================

def generate_product_master():
    """
    Generate comprehensive product catalog with grades
    """
    products = [
        # Hot Rolled Coils
        {'product_id': 'PROD_HRC_001', 'product_name': 'Hot Rolled Coil', 
         'product_category': 'HRC', 'grade': 'IS2062_E250', 'thickness_mm': 3.0,
         'width_mm': 1250, 'weight_per_coil_tonnes': 25, 'price_per_tonne': 45000},
        
        {'product_id': 'PROD_HRC_002', 'product_name': 'Hot Rolled Coil', 
         'product_category': 'HRC', 'grade': 'IS2062_E350', 'thickness_mm': 4.0,
         'width_mm': 1500, 'weight_per_coil_tonnes': 25, 'price_per_tonne': 47000},
        
        # Cold Rolled Sheets
        {'product_id': 'PROD_CRS_001', 'product_name': 'Cold Rolled Sheet', 
         'product_category': 'CRS', 'grade': 'IS513_CR4', 'thickness_mm': 1.0,
         'width_mm': 1000, 'weight_per_coil_tonnes': 20, 'price_per_tonne': 52000},
        
        {'product_id': 'PROD_CRS_002', 'product_name': 'Cold Rolled Sheet', 
         'product_category': 'CRS', 'grade': 'IS513_CR3', 'thickness_mm': 0.8,
         'width_mm': 1200, 'weight_per_coil_tonnes': 20, 'price_per_tonne': 54000},
        
        # Galvanized Sheets
        {'product_id': 'PROD_GI_001', 'product_name': 'Galvanized Sheet', 
         'product_category': 'GI', 'grade': 'IS277_G550', 'thickness_mm': 1.2,
         'width_mm': 1000, 'weight_per_coil_tonnes': 22, 'price_per_tonne': 58000},
        
        # HR Plates
        {'product_id': 'PROD_HRP_001', 'product_name': 'HR Plate', 
         'product_category': 'HRP', 'grade': 'IS2062_E450', 'thickness_mm': 20,
         'width_mm': 2000, 'weight_per_plate_tonnes': 30, 'price_per_tonne': 48000},
        
        # Steel Slabs
        {'product_id': 'PROD_SLB_001', 'product_name': 'Steel Slab', 
         'product_category': 'SLB', 'grade': 'Mild_Steel', 'thickness_mm': 250,
         'width_mm': 1500, 'weight_per_slab_tonnes': 35, 'price_per_tonne': 42000},
    ]
    
    return pd.DataFrame(products)


# ============================================================================
# PART 3: WAGON TYPE MASTER WITH COSTS
# ============================================================================

def generate_wagon_master():
    """
    Generate wagon type specifications with costs
    """
    wagon_types = [
        {'wagon_type': 'BOXN', 'capacity_tonnes': 58, 'length_m': 13.5, 
         'suitable_for': 'HRC,CRS,GI', 'base_cost_per_km': 8.0, 
         'loading_cost_per_wagon': 1200, 'unloading_cost_per_wagon': 1500,
         'daily_rental': 800, 'maintenance_cost_per_km': 0.5},
        
        {'wagon_type': 'BCN', 'capacity_tonnes': 61, 'length_m': 12.8, 
         'suitable_for': 'HRC,HRP', 'base_cost_per_km': 8.5, 
         'loading_cost_per_wagon': 1300, 'unloading_cost_per_wagon': 1600,
         'daily_rental': 850, 'maintenance_cost_per_km': 0.55},
        
        {'wagon_type': 'BOST', 'capacity_tonnes': 65, 'length_m': 13.2, 
         'suitable_for': 'SLB', 'base_cost_per_km': 9.0, 
         'loading_cost_per_wagon': 1500, 'unloading_cost_per_wagon': 1800,
         'daily_rental': 900, 'maintenance_cost_per_km': 0.6},
        
        {'wagon_type': 'BRH', 'capacity_tonnes': 55, 'length_m': 13.0, 
         'suitable_for': 'HRP,SLB', 'base_cost_per_km': 8.2, 
         'loading_cost_per_wagon': 1250, 'unloading_cost_per_wagon': 1550,
         'daily_rental': 820, 'maintenance_cost_per_km': 0.52},
        
        {'wagon_type': 'BOY', 'capacity_tonnes': 60, 'length_m': 12.9, 
         'suitable_for': 'HRC,CRS,GI,HRP', 'base_cost_per_km': 7.8, 
         'loading_cost_per_wagon': 1150, 'unloading_cost_per_wagon': 1450,
         'daily_rental': 780, 'maintenance_cost_per_km': 0.48},
    ]
    
    return pd.DataFrame(wagon_types)


# ============================================================================
# PART 4: WAREHOUSE INVENTORY WITH PRODUCT SPECS & WAGON AVAILABILITY
# ============================================================================

def generate_warehouse_inventory(locations_df, products_df, wagon_master_df):
    """
    Generate detailed warehouse inventory with product specs and wagon availability
    """
    np.random.seed(42)
    
    warehouses = locations_df[locations_df['location_type'] == 'Warehouse']
    inventory = []
    
    for _, warehouse in warehouses.iterrows():
        # Each warehouse stocks multiple products
        num_products = np.random.randint(3, len(products_df))
        selected_products = products_df.sample(n=num_products)
        
        for _, product in selected_products.iterrows():
            # Inventory quantity
            quantity_tonnes = np.random.randint(100, 2000)
            
            # Available wagons at this warehouse for this product
            suitable_wagon_types = [wt for wt in wagon_master_df['wagon_type'].tolist() 
                                   if product['product_category'] in wagon_master_df[
                                       wagon_master_df['wagon_type']==wt]['suitable_for'].values[0]]
            
            for wagon_type in suitable_wagon_types:
                wagons_available = np.random.randint(5, 30)
                
                inventory.append({
                    'inventory_id': f"INV_{warehouse['location_id']}_{product['product_id']}_{wagon_type}",
                    'warehouse_location_id': warehouse['location_id'],
                    'warehouse_name': warehouse['location_name'],
                    'warehouse_pincode': warehouse['pincode'],
                    'warehouse_city': warehouse['city'],
                    'warehouse_state': warehouse['state'],
                    'product_id': product['product_id'],
                    'product_name': product['product_name'],
                    'product_category': product['product_category'],
                    'grade': product['grade'],
                    'available_quantity_tonnes': quantity_tonnes,
                    'wagon_type': wagon_type,
                    'wagons_available': wagons_available,
                    'last_updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'reorder_level_tonnes': quantity_tonnes * 0.2,
                    'stock_status': 'Available' if quantity_tonnes > 500 else 'Low_Stock'
                })
    
    return pd.DataFrame(inventory)


# ============================================================================
# PART 5: CUSTOMER ORDERS WITH DETAILED SPECIFICATIONS
# ============================================================================

def generate_customer_orders(num_orders, locations_df, products_df, start_date='2024-01-01'):
    """
    Generate customer orders with product specs and priority
    """
    np.random.seed(43)
    
    customers = locations_df[locations_df['location_type'] == 'Customer']
    orders = []
    base_date = datetime.strptime(start_date, '%Y-%m-%d')
    
    for i in range(num_orders):
        customer = customers.sample(n=1).iloc[0]
        product = products_df.sample(n=1).iloc[0]
        
        order_date = base_date + timedelta(days=np.random.randint(0, 30))
        estimated_delivery_days = np.random.randint(3, 14)
        estimated_delivery_date = order_date + timedelta(days=estimated_delivery_days)
        
        quantity_tonnes = np.random.randint(100, 1500)
        priority = np.random.choice(['High', 'Medium', 'Low'], p=[0.2, 0.5, 0.3])
        
        orders.append({
            'order_id': f'ORD_{i+1:06d}',
            'order_date': order_date.strftime('%Y-%m-%d'),
            'customer_location_id': customer['location_id'],
            'customer_name': customer['location_name'],
            'delivery_pincode': customer['pincode'],
            'delivery_city': customer['city'],
            'delivery_state': customer['state'],
            'product_id': product['product_id'],
            'product_name': product['product_name'],
            'product_category': product['product_category'],
            'grade': product['grade'],
            'quantity_tonnes': quantity_tonnes,
            'estimated_delivery_date': estimated_delivery_date.strftime('%Y-%m-%d'),
            'estimated_delivery_days': estimated_delivery_days,
            'priority': priority,
            'priority_score': {'High': 3, 'Medium': 2, 'Low': 1}[priority],
            'order_status': 'Pending',
            'customer_type': np.random.choice(['Automotive', 'Construction', 'Manufacturing', 'Infrastructure']),
            'order_value': quantity_tonnes * product['price_per_tonne'],
            'payment_terms': np.random.choice(['Advance', 'Credit_30', 'Credit_45'])
        })
    
    return pd.DataFrame(orders)


# ============================================================================
# PART 6: RAILWAY NETWORK WITH ROUTE COSTS
# ============================================================================

def generate_railway_routes(locations_df, wagon_master_df):
    """
    Generate detailed route information between all location pairs
    """
    np.random.seed(44)
    
    # Get all locations except customers (Plant and Warehouses)
    sources = locations_df[locations_df['location_type'].isin(['Plant', 'Warehouse'])]
    destinations = locations_df[locations_df['location_type'].isin(['Warehouse', 'Customer'])]
    
    routes = []
    
    for _, source in sources.iterrows():
        for _, dest in destinations.iterrows():
            if source['location_id'] == dest['location_id']:
                continue
            
            # Calculate approximate distance using haversine formula
            distance_km = calculate_distance(
                source['latitude'], source['longitude'],
                dest['latitude'], dest['longitude']
            )
            
            # Transit time (assuming avg 50 km/hr)
            transit_hours = int(distance_km / 50) + np.random.randint(2, 6)
            
            # Calculate costs for each wagon type
            for _, wagon in wagon_master_df.iterrows():
                total_transport_cost = (distance_km * wagon['base_cost_per_km'] + 
                                       wagon['loading_cost_per_wagon'] + 
                                       wagon['unloading_cost_per_wagon'])
                
                routes.append({
                    'route_id': f"RT_{source['location_id']}_{dest['location_id']}_{wagon['wagon_type']}",
                    'source_location_id': source['location_id'],
                    'source_pincode': source['pincode'],
                    'source_name': source['location_name'],
                    'destination_location_id': dest['location_id'],
                    'destination_pincode': dest['pincode'],
                    'destination_name': dest['location_name'],
                    'wagon_type': wagon['wagon_type'],
                    'distance_km': round(distance_km, 2),
                    'estimated_transit_hours': transit_hours,
                    'base_freight_cost': round(distance_km * wagon['base_cost_per_km'], 2),
                    'loading_cost': wagon['loading_cost_per_wagon'],
                    'unloading_cost': wagon['unloading_cost_per_wagon'],
                    'total_cost_per_wagon': round(total_transport_cost, 2),
                    'route_status': 'Active',
                    'congestion_factor': np.random.uniform(1.0, 1.4)
                })
    
    return pd.DataFrame(routes)


def calculate_distance(lat1, lon1, lat2, lon2):
    """
    Calculate distance between two points using Haversine formula
    """
    from math import radians, sin, cos, sqrt, atan2
    
    R = 6371  # Earth radius in km
    
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    
    return R * c


# ============================================================================
# PART 7: DATA PREPROCESSING - ORDER FULFILLMENT ROUTE FINDER
# ============================================================================

def preprocess_order_routes(order, inventory_df, routes_df, wagon_master_df):
    """
    For a given order, find all possible fulfillment routes from warehouses
    Returns: DataFrame with all feasible routes sorted by cost/time
    """
    # Filter inventory for matching product and grade
    matching_inventory = inventory_df[
        (inventory_df['product_id'] == order['product_id']) &
        (inventory_df['grade'] == order['grade']) &
        (inventory_df['available_quantity_tonnes'] >= order['quantity_tonnes'])
    ].copy()
    
    if len(matching_inventory) == 0:
        return pd.DataFrame()  # No matching inventory found
    
    possible_routes = []
    
    for _, inv in matching_inventory.iterrows():
        # Find routes from this warehouse to customer
        warehouse_routes = routes_df[
            (routes_df['source_location_id'] == inv['warehouse_location_id']) &
            (routes_df['destination_pincode'] == order['delivery_pincode']) &
            (routes_df['wagon_type'] == inv['wagon_type'])
        ].copy()
        
        for _, route in warehouse_routes.iterrows():
            # Calculate number of wagons needed
            wagon_capacity = wagon_master_df[
                wagon_master_df['wagon_type'] == route['wagon_type']
            ]['capacity_tonnes'].values[0]
            
            wagons_needed = int(np.ceil(order['quantity_tonnes'] / wagon_capacity))
            
            # Check if enough wagons available
            if inv['wagons_available'] >= wagons_needed:
                total_cost = route['total_cost_per_wagon'] * wagons_needed
                
                possible_routes.append({
                    'order_id': order['order_id'],
                    'route_id': route['route_id'],
                    'fulfillment_warehouse': inv['warehouse_name'],
                    'warehouse_pincode': inv['warehouse_pincode'],
                    'warehouse_location_id': inv['warehouse_location_id'],
                    'product_id': inv['product_id'],
                    'grade': inv['grade'],
                    'available_quantity': inv['available_quantity_tonnes'],
                    'wagon_type': route['wagon_type'],
                    'wagons_needed': wagons_needed,
                    'wagons_available': inv['wagons_available'],
                    'distance_km': route['distance_km'],
                    'transit_hours': route['estimated_transit_hours'],
                    'cost_per_wagon': route['total_cost_per_wagon'],
                    'total_transport_cost': total_cost,
                    'loading_cost': route['loading_cost'] * wagons_needed,
                    'unloading_cost': route['unloading_cost'] * wagons_needed,
                    'total_fulfillment_cost': total_cost + (route['loading_cost'] + route['unloading_cost']) * wagons_needed,
                    'feasibility_score': 1.0 / (total_cost / 10000 + route['estimated_transit_hours'] / 24),
                    'route_status': 'Feasible'
                })
    
    routes_df_result = pd.DataFrame(possible_routes)
    
    if len(routes_df_result) > 0:
        # Sort by cost, then by time
        routes_df_result = routes_df_result.sort_values(
            by=['total_fulfillment_cost', 'transit_hours'],
            ascending=[True, True]
        ).reset_index(drop=True)
        
        # Add ranking
        routes_df_result['cost_rank'] = range(1, len(routes_df_result) + 1)
    
    return routes_df_result


def preprocess_all_orders(orders_df, inventory_df, routes_df, wagon_master_df):
    """
    Preprocess all orders and generate route options
    """
    all_order_routes = []
    
    for _, order in orders_df.iterrows():
        order_routes = preprocess_order_routes(order, inventory_df, routes_df, wagon_master_df)
        if len(order_routes) > 0:
            all_order_routes.append(order_routes)
    
    if len(all_order_routes) > 0:
        return pd.concat(all_order_routes, ignore_index=True)
    else:
        return pd.DataFrame()


# ============================================================================
# PART 8: MILP DATA PREPROCESSING
# ============================================================================

def preprocess_for_milp(orders_df, inventory_df, routes_df, wagon_master_df):
    """
    Aggregate data for MILP optimization
    """
    # Process all order routes first
    order_routes = preprocess_all_orders(orders_df, inventory_df, routes_df, wagon_master_df)
    
    if len(order_routes) == 0:
        return None
    
    # Aggregate by date, destination, and warehouse
    milp_data = order_routes.merge(
        orders_df[['order_id', 'order_date', 'estimated_delivery_date', 'priority_score', 'order_value']],
        on='order_id'
    )
    
    # Group by key dimensions
    milp_aggregated = milp_data.groupby([
        'order_date', 'warehouse_pincode', 'order_id'
    ]).agg({
        'wagons_needed': 'sum',
        'total_fulfillment_cost': 'min',
        'distance_km': 'first',
        'transit_hours': 'min',
        'priority_score': 'first',
        'order_value': 'first'
    }).reset_index()
    
    return {
        'order_routes': order_routes,
        'milp_aggregated': milp_aggregated,
        'demand_summary': milp_aggregated.groupby('order_date').agg({
            'wagons_needed': 'sum',
            'total_fulfillment_cost': 'sum'
        }).reset_index()
    }


# ============================================================================
# PART 9: EXPORT FUNCTIONS
# ============================================================================

def export_all_data():
    """
    Generate and export all datasets
    """
    print("="*80)
    print("SAIL BOKARO - ENHANCED DATA GENERATION WITH PINCODES")
    print("="*80)
    
    # Generate master data
    print("\n1. Generating Location Master...")
    locations = generate_location_master()
    locations.to_csv('sail_locations_master.csv', index=False)
    print(f"   ✓ Generated {len(locations)} locations")
    
    print("\n2. Generating Product Master...")
    products = generate_product_master()
    products.to_csv('sail_products_master.csv', index=False)
    print(f"   ✓ Generated {len(products)} products")
    
    print("\n3. Generating Wagon Type Master...")
    wagon_master = generate_wagon_master()
    wagon_master.to_csv('sail_wagon_master.csv', index=False)
    print(f"   ✓ Generated {len(wagon_master)} wagon types")
    
    print("\n4. Generating Warehouse Inventory...")
    inventory = generate_warehouse_inventory(locations, products, wagon_master)
    inventory.to_csv('sail_warehouse_inventory.csv', index=False)
    print(f"   ✓ Generated {len(inventory)} inventory records")
    
    print("\n5. Generating Customer Orders...")
    orders = generate_customer_orders(100, locations, products)
    orders.to_csv('sail_customer_orders.csv', index=False)
    print(f"   ✓ Generated {len(orders)} customer orders")
    
    print("\n6. Generating Railway Routes...")
    routes = generate_railway_routes(locations, wagon_master)
    routes.to_csv('sail_railway_routes.csv', index=False)
    print(f"   ✓ Generated {len(routes)} routes")
    
    print("\n7. Preprocessing Order Fulfillment Routes...")
    order_routes = preprocess_all_orders(orders, inventory, routes, wagon_master)
    order_routes.to_csv('sail_order_fulfillment_routes.csv', index=False)
    print(f"   ✓ Generated {len(order_routes)} possible fulfillment routes")
    
    print("\n8. Preprocessing for MILP...")
    milp_data = preprocess_for_milp(orders, inventory, routes, wagon_master)
    if milp_data:
        milp_data['order_routes'].to_csv('sail_milp_order_routes.csv', index=False)
        milp_data['milp_aggregated'].to_csv('sail_milp_aggregated.csv', index=False)
        milp_data['demand_summary'].to_csv('sail_milp_demand_summary.csv', index=False)
        print("   ✓ MILP data exported")
    
    print("\n" + "="*80)
    print("DATA GENERATION COMPLETE!")
    print("="*80)
    print("\nGenerated Files:")
    print("  1. sail_locations_master.csv - All locations with pincodes")
    print("  2. sail_products_master.csv - Product catalog with grades")
    print("  3. sail_wagon_master.csv - Wagon types with costs")
    print("  4. sail_warehouse_inventory.csv - Inventory with wagon availability")
    print("  5. sail_customer_orders.csv - Customer orders with specifications")
    print("  6. sail_railway_routes.csv - All possible routes with costs")
    print("  7. sail_order_fulfillment_routes.csv - Preprocessed routes per order")
    print("  8. sail_milp_order_routes.csv - MILP input: detailed routes")
    print("  9. sail_milp_aggregated.csv - MILP input: aggregated data")
    print(" 10. sail_milp_demand_summary.csv - MILP input: demand summary")


# ============================================================================
# MAIN EXECUTION
# ============================================================================

if __name__ == "__main__":
    export_all_data()