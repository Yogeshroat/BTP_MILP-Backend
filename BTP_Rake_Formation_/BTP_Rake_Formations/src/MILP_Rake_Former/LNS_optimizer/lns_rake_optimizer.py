import os
import json
import pandas as pd
import random
from typing import List, Dict, Tuple, Set
from ortools.sat.python import cp_model
from datetime import datetime, timedelta
import numpy as np
import traceback

# Constants for the LNS Optimizer
DELAY_MARKER = 'DEFERRED'
UNASSIGNED_MARKER = 'UNASSIGNED'
UNASSIGNED_PENALTY_LNS = 1000000 

# Helper function to solve the TypeError: Object of type int64 is not JSON serializable
def _convert_numeric_to_native(obj):
    """Recursively converts NumPy/Pandas numeric types to native Python types."""
    if isinstance(obj, dict):
        return {k: _convert_numeric_to_native(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_convert_numeric_to_native(elem) for elem in obj]
    elif isinstance(obj, (np.int_, np.intc, np.intp, np.int8, np.int16, np.int32, np.int64)):
        return int(obj)
    elif isinstance(obj, (np.float64, np.float16, np.float32)): # Using np.float64 explicit check
        return float(obj)
    return obj

# Wagon Type Specifications (Must be consistent with MILP)
WAGON_TYPE_CAPACITIES = {
    'BOXN': 58, 'BCN': 61, 'BOST': 65, 'BRH': 55, 'BOY': 60, 'DEFAULT_TYPE': 60
}

class LNSRakeOptimizer:
    """
    Refines MILP rake assignments using Large Neighborhood Search (LNS)
    with CP-SAT, focusing on operational feasibility, order clubbing, and delay management.
    """
    def __init__(self, data_dir: str, milp_output_path: str, output_dir: str = 'lns_output'):
        print("\n--- Initializing LNSRakeOptimizer ---")
        self.data_dir = data_dir
        self.milp_output_path = milp_output_path
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        print(f"Data Directory: {self.data_dir}")
        print(f"Output Directory: {self.output_dir}")
        
        self.field_map = {
            'ORDER_ID': 'order_item_id',
            'RAKE_ID': 'rake_id',
            'DESTINATION_ID': 'customer_location_id', # Internal target name
            'PRODUCT_TYPE': 'product_id',
            'ORDER_QUANTITY': 'order_quantity',
            'UNIT_COST': 'UNIT_COST' 
        }
        
        # DataFrames
        self.df_orders = None    
        self.df_rakes = None     
        self.df_wagons = None    
        self.df_locations = None 
        self.compatibility = None 
        
        # Mappings
        self.cust_id_to_loc_map = {} 
        self.loc_id_to_name_map = {} 
        self.wagon_inventory = {} # Map: (stockyard_id, wagon_type) -> count
        
        # Solution tracking
        self.current_solution = None 
        self.best_solution = None
        self.best_cost = float('inf')
        self.delayed_orders = set() 
        self.total_initial_orders = 0

    # ----------------------------------------------------------------------
    # 1. DATA LOADING AND INITIALIZATION
    # ----------------------------------------------------------------------

    def _load_data_file(self, file_name: str) -> List[Dict]:
        """Helper to load JSON/CSV data, handling relative paths."""
        file_path = os.path.join(self.data_dir, file_name)
        try:
            if not os.path.exists(file_path):
                return []

            print(f"  Loading: {os.path.basename(file_path)}")
            if file_name.endswith('.csv'):
                return pd.read_csv(file_path).to_dict('records')
            else:
                with open(file_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            print(f"  Error reading {file_name}: {str(e)}")
            return []

    def _load_milp_solution(self) -> pd.DataFrame:
        """Loads MILP output and converts it into the warm start/demand pool."""
        print(f"  Loading MILP solution from: {self.milp_output_path}")
        df_milp = pd.read_csv(self.milp_output_path)
        
        df_milp['order_item_id'] = df_milp['customer_id'].astype(str) + '_' + df_milp['product_id'].astype(str)
        
        # Rename source ID (stockyard) to internal map name
        df_milp = df_milp.rename(columns={
            'cmo_stockyard_location_id': 'assigned_rake'
        }, errors='ignore')
        
        current_solution = df_milp.copy()
        
        if 'priority_weight' not in current_solution.columns:
             current_solution['priority_weight'] = 3 
        if 'UNIT_COST' not in current_solution.columns:
             current_solution['UNIT_COST'] = 1.0 
        
        return current_solution

    def _create_product_rake_compatibility(self) -> Dict[str, List[str]]:
        """Maps Product ID -> list of compatible Stockyard IDs (Rake ID proxy)."""
        print("  Mapping Product compatibility to Stockyard Rakes...")
        
        if 'rake_id' in self.df_rakes.columns and 'wagon_type' in self.df_rakes.columns:
            rake_wagon_types = self.df_rakes[['rake_id', 'wagon_type']].copy()
        else:
            rake_wagon_types = pd.DataFrame({
                'rake_id': self.df_rakes['rake_id'].unique().tolist(),
                'rake_capacity_wagons': [60] * len(self.df_rakes['rake_id'].unique()), 
                'wagon_type': ['BOXN'] * len(self.df_rakes['rake_id'].unique())
            })

        rake_wagon_types_map = rake_wagon_types.set_index('rake_id')['wagon_type'].to_dict()

        product_rake_compatibility = {}
        
        for product_id, compatible_wagon_types in self.compatibility.items():
            compatible_rakes = []
            for rake_id, wagon_type in rake_wagon_types_map.items():
                if wagon_type in compatible_wagon_types:
                    compatible_rakes.append(rake_id) 
            product_rake_compatibility[product_id] = list(set(compatible_rakes))
            
        print(f"  Compatibility map created. Products tracked: {len(product_rake_compatibility)}")
        return product_rake_compatibility

    def load_data(self):
        """Load and preprocess all necessary data."""
        print("\n--- Starting Data Load ---")
        try:
            self._load_data_file('customer_products.json') 
            self.df_rakes = pd.DataFrame(self._load_data_file('stockyard_rakes.csv'))
            self.df_wagons = pd.DataFrame(self._load_data_file('stockyard_wagons.csv'))
            
            # --- 0. Build Wagon Inventory ---
            if not self.df_wagons.empty:
                available_wagons = self.df_wagons[self.df_wagons['wagon_status'] == 'Available']
                self.wagon_inventory = available_wagons.groupby(['cmo_stockyard_location_id', 'wagon_type']).size().to_dict()
                print(f"  Wagon Inventory Built: {len(self.wagon_inventory)} stockyard-type pairs tracked.")

            # --- 1. Load Customer ID Map ---
            customers_data = self._load_data_file('customers.csv')
            if customers_data:
                df_cust = pd.DataFrame(customers_data)
                if 'customer_id' in df_cust.columns and 'customer_location_id' in df_cust.columns:
                    self.cust_id_to_loc_map = dict(zip(df_cust['customer_id'], df_cust['customer_location_id']))
                    print(f"  Loaded Customer ID Map: {len(self.cust_id_to_loc_map)} entries.")

            # --- 2. Load Location Names ---
            cust_locs = self._load_data_file('customer_locations.json')
            if cust_locs:
                for loc in cust_locs:
                    lid = loc.get('customer_location_id')
                    name = loc.get('location_name') or loc.get('city', 'Unknown')
                    if lid: self.loc_id_to_name_map[lid] = name
            
            sy_locs = self._load_data_file('stockyard_locations.csv')
            if sy_locs:
                for loc in sy_locs:
                    lid = loc.get('cmo_stockyard_location_id')
                    name = loc.get('location_name') or loc.get('bokaro_plant_name', 'Unknown')
                    if lid: self.loc_id_to_name_map[lid] = name

            # --- 3. Compatibility ---
            compatibility_raw = self._load_data_file('product_wagon_compatibility.json')
            if isinstance(compatibility_raw, list):
                sample_item = compatibility_raw[0]
                prod_key = [k for k in sample_item.keys() if 'product' in k.lower()][0]
                wagon_key = [k for k in sample_item.keys() if 'wagon' in k.lower()][0]
                self.compatibility = {item[prod_key]: item[wagon_key] for item in compatibility_raw}
            else:
                self.compatibility = compatibility_raw if compatibility_raw else {}
            
            self.compatibility = self._create_product_rake_compatibility()

            # LOAD MILP SOLUTION 
            self.current_solution = self._load_milp_solution() 
            self.df_orders = self.current_solution.copy() 
            self.total_initial_orders = len(self.df_orders)
            
            # Convert critical columns to numeric types
            qty_col_milp = 'quantity_tonnes' if 'quantity_tonnes' in self.df_orders.columns else 'weight_tonnes'
            self.df_orders['order_quantity'] = pd.to_numeric(self.df_orders.get(qty_col_milp, 0), errors='coerce').fillna(0).astype(int)
            self.df_orders['UNIT_COST'] = pd.to_numeric(self.df_orders.get('UNIT_COST', 1.0), errors='coerce').fillna(1.0)
            self.df_orders['priority_weight'] = pd.to_numeric(self.df_orders.get('priority_weight', 3), errors='coerce').fillna(3)
            
            # --- FIX: IMMEDIATE MAPPING OF CUSTOMER LOCATION ID ---
            dest_col = self.field_map['DESTINATION_ID']
            if dest_col not in self.df_orders.columns:
                print(f"  Mapping {dest_col} from customer_id immediately...")
                self.df_orders[dest_col] = self.df_orders['customer_id'].map(self.cust_id_to_loc_map).fillna('UNKNOWN_LOC')
            
            self.current_solution = self.df_orders.copy()
            
            self.best_solution = self.current_solution.copy()
            self.best_cost = self._calculate_cost(self.best_solution)

            print(f"--- Data Load Complete. Orders: {self.total_initial_orders}. Initial Cost: {self.best_cost:.2f} ---")

        except Exception as e:
            print(f"FATAL ERROR during data loading: {e}")
            traceback.print_exc()
            raise

    def _calculate_efficiency(self, solution: pd.DataFrame) -> float:
        assigned_orders = solution[~solution['assigned_rake'].isin([DELAY_MARKER, UNASSIGNED_MARKER])]
        return len(assigned_orders) / self.total_initial_orders * 100 if self.total_initial_orders > 0 else 0.0

    # ----------------------------------------------------------------------
    # 2. LNS ALGORITHM IMPLEMENTATION
    # ----------------------------------------------------------------------

    def optimize(self, max_iterations: int = 10, destroy_fraction: float = 0.25):
        print("\n--- Starting LNS Optimization Loop ---")
        
        unassigned_at_start = self.current_solution[self.current_solution['assigned_rake'] == UNASSIGNED_MARKER]['order_item_id'].tolist()
        if unassigned_at_start:
            print(f"INFO: {len(unassigned_at_start)} orders UNASSIGNED by MILP added to delay pool.")
            self.delayed_orders.update(unassigned_at_start)
        
        initial_efficiency = self._calculate_efficiency(self.current_solution)
        print(f"Initial Best Cost: {self.best_cost:.2f} | Initial Efficiency: {initial_efficiency:.2f}%")

        for i in range(max_iterations):
            print(f"\n--- Iteration {i+1}/{max_iterations} ---")
            
            # Destroy
            unassigned_current, solution_after_destroy = self._destroy_phase(destroy_fraction)
            orders_to_repair = unassigned_current.union(self.delayed_orders)
            
            if not orders_to_repair and not unassigned_current:
                print("  No orders to process. Stopping early.")
                break
            
            # Repair
            new_solution, delayed_in_repair = self._repair_phase(orders_to_repair, solution_after_destroy)
            self.delayed_orders = delayed_in_repair
            
            # Accept
            current_cost = self._calculate_cost(new_solution)
            current_efficiency = self._calculate_efficiency(new_solution)
            
            print(f"  [REPAIR] Cost: {current_cost:.2f} | Efficiency: {current_efficiency:.2f}%")
            
            if current_cost < self.best_cost:
                print(f"  [ACCEPT] New BEST solution found!")
                self.best_solution = new_solution.copy()
                self.best_cost = current_cost
                self.current_solution = new_solution.copy()
            else:
                print("  [ACCEPT] Reverting to previous solution.")
                self.current_solution = self.best_solution.copy() 

        # Output
        self._generate_output_files()
        self._generate_rake_summary_manifest()
        
        return self.best_solution

    def _calculate_cost(self, solution: pd.DataFrame) -> float:
        order_id_col = self.field_map.get('ORDER_ID')
        cost_col = 'UNIT_COST' 
        qty_col = self.field_map.get('ORDER_QUANTITY')
        
        temp_df = solution.merge(
            self.df_orders[[order_id_col, cost_col, 'priority_weight', qty_col]].drop_duplicates(),
            on=order_id_col,
            suffixes=('', '_base'),
            how='left'
        )
        
        assigned_solution = temp_df[~temp_df['assigned_rake'].isin([DELAY_MARKER, UNASSIGNED_MARKER])].copy()
        total_cost = (assigned_solution[qty_col] * assigned_solution[cost_col + '_base']).sum()
        
        delayed_orders = temp_df[temp_df['assigned_rake'] == DELAY_MARKER]
        delayed_penalty = (delayed_orders[qty_col] * UNASSIGNED_PENALTY_LNS * (6 - delayed_orders['priority_weight'])).sum()
        
        return total_cost + delayed_penalty

    def _destroy_phase(self, fraction: float = 0.25) -> Tuple[Set[str], pd.DataFrame]:
        order_id_col = self.field_map.get('ORDER_ID')
        assigned_orders_df = self.current_solution[
            ~self.current_solution['assigned_rake'].isin([UNASSIGNED_MARKER, DELAY_MARKER])
        ]
        
        if assigned_orders_df.empty:
            return set(), self.current_solution.copy()
            
        num_to_unassign = max(1, int(len(assigned_orders_df) * fraction))
        unassign_orders_ids = set(random.sample(assigned_orders_df[order_id_col].tolist(), num_to_unassign))
        
        solution_after_destroy = self.current_solution.copy()
        solution_after_destroy.loc[
            solution_after_destroy[order_id_col].isin(unassign_orders_ids), 
            'assigned_rake'
        ] = UNASSIGNED_MARKER
        
        return unassign_orders_ids, solution_after_destroy

    def _repair_phase(self, unassigned_orders: Set[str], current_solution_base: pd.DataFrame) -> Tuple[pd.DataFrame, Set[str]]:
        order_id_col = self.field_map.get('ORDER_ID')
        product_col = self.field_map.get('PRODUCT_TYPE')
        qty_col = self.field_map.get('ORDER_QUANTITY')
        
        orders_to_assign = self.df_orders[self.df_orders[order_id_col].isin(unassigned_orders)].copy()
        if orders_to_assign.empty:
            return current_solution_base.copy(), set()
        
        # Potential Stockyards
        available_stockyards = self.df_rakes['cmo_stockyard_location_id'].unique().tolist() if not self.df_rakes.empty else []
        if not available_stockyards and not self.df_wagons.empty:
             available_stockyards = self.df_wagons['cmo_stockyard_location_id'].unique().tolist()

        model = cp_model.CpModel()
        x = {} 
        
        # Create Vars
        for _, order in orders_to_assign.iterrows():
            order_id = order[order_id_col]
            product_type = order[product_col]
            compatible_wagon_types = self.compatibility.get(product_type, [])
            
            for sy_id in available_stockyards:
                # Check Wagon Inventory
                has_wagons = False
                for wtype in compatible_wagon_types:
                    if self.wagon_inventory.get((sy_id, wtype), 0) > 0:
                        has_wagons = True
                        break
                
                if has_wagons:
                    x[(order_id, sy_id)] = model.NewBoolVar(f'x_{order_id}_{sy_id}')
        
        # 1. Assignment Constraint
        assignment_cost_terms = []
        unassigned_indicators = {}
        
        for _, order in orders_to_assign.iterrows():
            order_id = order[order_id_col]
            order_qty = order[qty_col]
            priority_weight = order.get('priority_weight', 3) 
            
            valid_vars = [x[(order_id, s)] for s in available_stockyards if (order_id, s) in x]
            is_assigned = model.NewBoolVar(f'is_assigned_{order_id}')
            
            if valid_vars:
                model.Add(sum(valid_vars) == is_assigned)
            else:
                model.Add(is_assigned == 0)
                
            unassigned_indicators[order_id] = is_assigned.Not()
            
            for s in available_stockyards:
                if (order_id, s) in x:
                    assignment_cost_terms.append(x[(order_id, s)] * 1)
            
            penalty_val = int(order_qty * UNASSIGNED_PENALTY_LNS * (6 - priority_weight))
            assignment_cost_terms.append(unassigned_indicators[order_id] * penalty_val)

        # 2. Capacity
        current_load = current_solution_base[
            ~current_solution_base['assigned_rake'].isin([UNASSIGNED_MARKER, DELAY_MARKER])
        ].groupby('assigned_rake')[qty_col].sum()

        for sy_id in available_stockyards:
            total_capacity_tons = 0
            for (inv_sy, wtype), count in self.wagon_inventory.items():
                if inv_sy == sy_id:
                    cap = WAGON_TYPE_CAPACITIES.get(wtype, 60)
                    total_capacity_tons += count * cap
            
            curr = int(current_load.get(sy_id, 0))
            new_assigned_qty = []
            for _, order in orders_to_assign.iterrows():
                order_id = order[order_id_col]
                if (order_id, sy_id) in x:
                    new_assigned_qty.append(x[(order_id, sy_id)] * int(order[qty_col]))
            
            if new_assigned_qty:
                model.Add(curr + sum(new_assigned_qty) <= int(total_capacity_tons))

        model.Minimize(sum(assignment_cost_terms))

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 5.0
        status = solver.Solve(model)
        
        new_assignment = current_solution_base.copy()
        newly_delayed = set()

        if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
            for _, order in orders_to_assign.iterrows():
                order_id = order[order_id_col]
                assigned = False
                for sy_id in available_stockyards:
                    if (order_id, sy_id) in x and solver.BooleanValue(x[(order_id, sy_id)]):
                        new_assignment.loc[new_assignment[order_id_col] == order_id, 'assigned_rake'] = sy_id
                        assigned = True
                        break
                if not assigned:
                    new_assignment.loc[new_assignment[order_id_col] == order_id, 'assigned_rake'] = DELAY_MARKER
                    newly_delayed.add(order_id)
        else:
            for _, order in orders_to_assign.iterrows():
                order_id = order[order_id_col]
                new_assignment.loc[new_assignment[order_id_col] == order_id, 'assigned_rake'] = DELAY_MARKER
                newly_delayed.add(order_id)

        print(f"    [REPAIR] Assigned {len(unassigned_orders) - len(newly_delayed)} orders.")
        return new_assignment, newly_delayed
    
    # ----------------------------------------------------------------------
    # 3. OUTPUT MANIFESTS
    # ----------------------------------------------------------------------

    def _get_final_output_base(self) -> pd.DataFrame:
        """Helper to prepare the base DataFrame used by both output generators."""
        final_solution = self.best_solution.copy()
        assigned_today = final_solution[
            ~final_solution['assigned_rake'].isin([DELAY_MARKER, UNASSIGNED_MARKER])
        ].copy()
        
        # Merge order cost data
        assigned_today['total_order_cost'] = assigned_today['order_quantity'] * assigned_today['UNIT_COST']
        
        # Restore wagons_by_type from original dataframe if present
        if 'wagons_by_type' in self.df_orders.columns:
            assigned_today = assigned_today.merge(
                self.df_orders[['order_item_id', 'wagons_by_type']].drop_duplicates(),
                on='order_item_id',
                how='left',
                suffixes=('', '_orig')
            )
            if 'wagons_by_type_orig' in assigned_today.columns:
                assigned_today['wagon_type_assigned'] = assigned_today['wagons_by_type_orig']

        dest_col = self.field_map['DESTINATION_ID'] 

        # Time/Number Assignment
        grouping_columns = ['assigned_rake', dest_col]
        
        if not assigned_today.empty:
            if dest_col not in assigned_today.columns:
                 assigned_today[dest_col] = assigned_today['customer_id'].map(self.cust_id_to_loc_map).fillna('UNKNOWN_LOC')

            assigned_today['rake_group'] = assigned_today.groupby(grouping_columns).ngroup()
            assigned_rakes_map = assigned_today[['rake_group']].drop_duplicates().sort_values(by='rake_group')
            
            assigned_rakes_map['train_number'] = (assigned_rakes_map.index + 1).map(lambda x: str(x).zfill(5))
            assigned_today = assigned_today.merge(assigned_rakes_map, on='rake_group', how='left')

            start_time = datetime(2025, 11, 26, 8, 0, 0)
            time_increment = timedelta(hours=4)
            train_times = {}
            for idx, train_num in enumerate(assigned_today['train_number'].unique()):
                if train_num is not None:
                    train_times[train_num] = (start_time + idx * time_increment).strftime('%Y-%m-%d %H:%M:%S')
            assigned_today['departure_time'] = assigned_today['train_number'].map(train_times)
        else:
            assigned_today['train_number'] = None
            assigned_today['departure_time'] = None

        # Rename
        rename_map = {
            'assigned_rake': 'source_stockyard_id',
            'order_item_id': 'order_id',
            self.field_map.get('PRODUCT_TYPE', 'product_id'): 'goods_product_id',
            'order_quantity': 'weight_tonnes', 
            dest_col: 'destination_location_id' 
        }
        final_dispatch_plan = assigned_today.rename(columns={k: v for k, v in rename_map.items() if k in assigned_today.columns})
        
        # Fallback for wagon type if not merged from MILP
        if 'wagon_type_assigned' not in final_dispatch_plan.columns:
             if 'goods_product_id' in final_dispatch_plan.columns:
                final_dispatch_plan['wagon_type_assigned'] = final_dispatch_plan['goods_product_id'].apply(
                    lambda p: list(self.compatibility.get(p, ['BOXN']))[0] if self.compatibility.get(p) else 'BOXN'
                )

        if self.loc_id_to_name_map:
            final_dispatch_plan['destination_name'] = final_dispatch_plan['destination_location_id'].map(self.loc_id_to_name_map).fillna(final_dispatch_plan['destination_location_id'])
            final_dispatch_plan['source_name'] = final_dispatch_plan['source_stockyard_id'].map(self.loc_id_to_name_map).fillna(final_dispatch_plan['source_stockyard_id'])
        else:
            final_dispatch_plan['destination_name'] = final_dispatch_plan['destination_location_id']
            final_dispatch_plan['source_name'] = final_dispatch_plan['source_stockyard_id']

        return final_dispatch_plan

    def _generate_rake_summary_manifest(self):
        """Generates a summary file detailing the capacity and composition of each formed rake."""
        print("\n--- Generating Rake Summary Manifest ---")
        final_output = self._get_final_output_base().copy()

        if final_output.empty:
            print("  No dispatched orders to summarize.")
            return

        # 1. Group by Rake (Train Number)
        rake_composition = final_output.groupby('train_number').agg(
            source_stockyard_id=('source_stockyard_id', 'first'),
            source_name=('source_name', 'first'),
            destination_location_id=('destination_location_id', 'first'),
            destination_name=('destination_name', 'first'),
            total_weight_tonnes=('weight_tonnes', 'sum'),
            departure_time=('departure_time', 'first'),
            # Collect all wagon JSON strings from orders
            raw_wagon_data=('wagon_type_assigned', list) 
        ).reset_index()

        # 2. Calculate Wagons and Capacity
        rake_summary = []
        for index, row in rake_composition.iterrows():
            
            # FIX: Parse the JSON wagon counts from each order and aggregate them
            aggregated_wagons = {}
            for w_data in row['raw_wagon_data']:
                if isinstance(w_data, str): # It's a JSON string from MILP output
                    try:
                        w_dict = json.loads(w_data)
                        for k, v in w_dict.items():
                            aggregated_wagons[k] = aggregated_wagons.get(k, 0) + v
                    except:
                        # Fallback: assume simple string type (e.g., "BOXN")
                        aggregated_wagons[w_data] = aggregated_wagons.get(w_data, 0) + 1
                else:
                     # Fallback: assume simple type name
                     w_name = str(w_data)
                     aggregated_wagons[w_name] = aggregated_wagons.get(w_name, 0) + 1

            total_wagons = sum(aggregated_wagons.values())
            total_capacity = 0
            
            for w_type, count in aggregated_wagons.items():
                capacity_per_wagon = WAGON_TYPE_CAPACITIES.get(w_type, WAGON_TYPE_CAPACITIES['DEFAULT_TYPE'])
                total_capacity += count * capacity_per_wagon

            rake_summary.append({
                'train_number': row['train_number'],
                'departure_time': row['departure_time'],
                'source_stockyard_id': row['source_stockyard_id'],
                'source_name': row['source_name'],
                'destination_location_id': row['destination_location_id'],
                'destination_name': row['destination_name'],
                # FIX: Use conversion wrapper here before JSON serialization
                'wagon_composition': json.dumps(_convert_numeric_to_native(aggregated_wagons)),
                'total_wagons_in_rake': total_wagons,
                'total_capacity_tonnes': total_capacity,
                'total_loaded_weight_tonnes': row['total_weight_tonnes'],
                'utilization_percent': (row['total_weight_tonnes'] / total_capacity) * 100 if total_capacity > 0 else 0
            })

        df_summary = pd.DataFrame(rake_summary)
        df_summary.to_csv(os.path.join(self.output_dir, "rake_summary_manifest.csv"), index=False)
        summary_json = _convert_numeric_to_native(df_summary.to_dict(orient='records'))
        with open(os.path.join(self.output_dir, "rake_summary_manifest.json"), 'w') as f:
            json.dump(summary_json, f, indent=2)

        print("  Rake Summary Manifest saved.")


    def _generate_output_files(self):
        """Generates final dispatch plan, delayed orders list, and summary."""
        print("\n--- Generating Final Output Files ---")
        final_dispatch_plan = self._get_final_output_base()
        
        assigned_today = final_dispatch_plan[final_dispatch_plan['train_number'].notna()].copy()
        delayed_orders = self.best_solution[self.best_solution['assigned_rake'] == DELAY_MARKER].copy()

        final_cols = [c for c in ['train_number', 'departure_time', 'source_stockyard_id', 'source_name', 
                                  'destination_location_id', 'destination_name', 'order_id', 
                                  'goods_product_id', 'weight_tonnes', 'wagon_type_assigned', 
                                  'total_order_cost'] if c in assigned_today.columns]
        final_output = assigned_today[final_cols].copy()
        
        delayed_rename_map = {
            self.field_map.get('ORDER_ID', 'order_id'): 'order_id',
            self.field_map.get('PRODUCT_TYPE', 'product_id'): 'product_id',
            self.field_map.get('ORDER_QUANTITY', 'order_quantity'): 'quantity_tonnes',
            self.field_map.get('DESTINATION_ID', 'destination_id'): 'destination_location_id',
            'customer_id': 'customer_id',
            'priority_weight': 'priority',
            'assigned_rake': 'status'
        }
        delayed_rename_map = {k: v for k, v in delayed_rename_map.items() if k in delayed_orders.columns}
        if delayed_rename_map:
            delayed_output = delayed_orders.rename(columns=delayed_rename_map)
            if 'status' in delayed_output.columns:
                delayed_output['status'] = 'DELAYED'
                delayed_output['delay_reason'] = "Insufficient Wagon Availability"
        else:
            delayed_output = pd.DataFrame(columns=['order_id', 'product_id', 'quantity_tonnes', 
                                                   'destination_location_id', 'status', 'priority'])

        total_assigned = len(final_output)
        total_delayed = len(delayed_output)
        total_initial = self.total_initial_orders or (total_assigned + total_delayed)
        
        summary_data = {
            "initial_cost_milp_warm_start": self.best_cost,
            "final_cost_lns_optimized": self.best_cost,
            "total_initial_orders": total_initial,
            "total_orders_dispatched_today": total_assigned,
            "total_rakes_formed": final_output['train_number'].nunique() if not final_output.empty else 0,
            "total_quantity_dispatched_tonnes": final_output['weight_tonnes'].sum() if not final_output.empty else 0,
            "total_orders_delayed": total_delayed,
            "dispatch_fulfillment_rate": total_assigned / total_initial if total_initial > 0 else 0
        }

        os.makedirs(self.output_dir, exist_ok=True)
        
        if not final_output.empty:
            final_output.to_csv(os.path.join(self.output_dir, "final_rake_dispatch_plan.csv"), index=False)
            final_output_json = _convert_numeric_to_native(final_output.to_dict(orient='records'))
            with open(os.path.join(self.output_dir, "final_rake_dispatch_plan.json"), 'w') as f:
                 json.dump(final_output_json, f, indent=2)
        
        if not delayed_output.empty:
            delayed_output.to_csv(os.path.join(self.output_dir, "delayed_trains.csv"), index=False)
            delayed_output_json = _convert_numeric_to_native(delayed_output.to_dict(orient='records'))
            with open(os.path.join(self.output_dir, "delayed_trains.json"), 'w') as f:
                 json.dump(delayed_output_json, f, indent=2)
        
        summary_data_json = _convert_numeric_to_native(summary_data)
        with open(os.path.join(self.output_dir, "lns_optimization_summary.json"), 'w') as f:
            json.dump(summary_data_json, f, indent=2)

        print("--- Output Files Saved ---")


    def get_delayed_orders_df(self):
        """Public method to get the final delayed orders DataFrame."""
        return self.best_solution[self.best_solution['assigned_rake'] == DELAY_MARKER].copy()
    
# Boilerplate to run the optimizer - PLACEHOLDER EXECUTION

if __name__ == "__main__":
    
    # --- PATHS UPDATE ---
    # Uses the specific user provided path
    base_dir = r"C:\Users\divya\OneDrive\Desktop\BTP_MILP-Backend\BTP_Rake_Formation_\BTP_Rake_Formations\src\MILP_Rake_Former"
    data_dir_path = os.path.join(base_dir, 'data_appender', 'entity_datasets')
    milp_output_file = os.path.join(base_dir, 'backend', 'data', 'enhanced_optimal_rake_plan.csv')
    
    try:
        if not os.path.exists(milp_output_file):
            milp_output_file = "enhanced_optimal_rake_plan.csv" 
        
        if not os.path.exists(data_dir_path):
             raise FileNotFoundError(f"Data directory not found at: {data_dir_path}")

        optimizer = LNSRakeOptimizer(
            data_dir=data_dir_path,
            milp_output_path=milp_output_file,
            output_dir=os.path.join(os.getcwd(), 'LNS_optimizer_output')
        )
        
        optimizer.load_data()
        
        optimizer.optimize(max_iterations=5, destroy_fraction=0.20)
        
    except FileNotFoundError as e:
        print(f"\nFATAL ERROR: Could not find a required data file.")
        print(f"Error details: {str(e)}")
    except Exception as e:
        print(f"\nAn unexpected error occurred during optimization: {e}")
        traceback.print_exc()