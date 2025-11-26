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

# Helper function to solve the TypeError & NumPy 2.0 compatibility
def _convert_numeric_to_native(obj):
    """Recursively converts NumPy/Pandas numeric types to native Python types."""
    if isinstance(obj, dict):
        return {k: _convert_numeric_to_native(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_convert_numeric_to_native(elem) for elem in obj]
    # FIX: Use np.integer and np.floating to catch all numpy types safely in NumPy 2.0+
    elif isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        return float(obj)
    elif isinstance(obj, (np.bool_, bool)):
        return bool(obj)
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
        print(f"Output directory set to: {self.output_dir}")
        
        # NOTE: DESTINATION_ID maps to customer_location_id
        self.field_map = {
            'ORDER_ID': 'order_item_id',
            'RAKE_ID': 'rake_id',
            'DESTINATION_ID': 'customer_location_id', # Target internal column name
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
            print(f"  Attempting to load: {file_name}")
            
            if file_name.endswith('.csv'):
                return pd.read_csv(file_path).to_dict('records')
            
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
                
        except FileNotFoundError:
            current_file_dir = os.path.dirname(os.path.abspath(__file__))
            fallback_path = os.path.join(current_file_dir, '..', 'data_appender', 'entity_datasets', file_name)
            if os.path.exists(fallback_path):
                 print(f"  Loading {file_name} from fallback path.")
                 if file_name.endswith('.csv'):
                      return pd.read_csv(fallback_path).to_dict('records')
                 with open(fallback_path, 'r', encoding='utf-8') as f:
                     return json.load(f)

            raise FileNotFoundError(f"Required input file not found: {file_name}")
        except Exception as e:
            raise Exception(f"Error reading {file_name}: {str(e)}")

    def _load_milp_solution(self) -> pd.DataFrame:
        """Loads MILP output and converts it into the warm start/demand pool."""
        print(f"  Loading MILP solution from: {self.milp_output_path}")
        df_milp = pd.read_csv(self.milp_output_path)
        
        df_milp['order_item_id'] = df_milp['customer_id'].astype(str) + '_' + df_milp['product_id'].astype(str)
        
        # Rename source and destination IDs to internal map names
        df_milp = df_milp.rename(columns={
            'cmo_stockyard_location_id': 'assigned_rake', 
            'customer_location_id': self.field_map['DESTINATION_ID'] 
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
            
            print(f"  Loaded Location Names: {len(self.loc_id_to_name_map)} entries.")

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
            
            self.current_solution = self.df_orders.copy()
            
            self.best_solution = self.current_solution.copy()
            self.best_cost = self._calculate_cost(self.best_solution)

            print(f"--- Data Load Complete. Total Orders: {self.total_initial_orders}. Initial Cost: {self.best_cost:.2f} ---")

        except Exception as e:
            print(f"FATAL ERROR during data loading: {e}")
            traceback.print_exc()
            raise

    def _calculate_efficiency(self, solution: pd.DataFrame) -> float:
        """Calculates the order fulfillment rate (Efficiency Percentage)."""
        assigned_orders = solution[~solution['assigned_rake'].isin([DELAY_MARKER, UNASSIGNED_MARKER])]
        return len(assigned_orders) / self.total_initial_orders * 100 if self.total_initial_orders > 0 else 0.0


    # ----------------------------------------------------------------------
    # 2. LNS ALGORITHM IMPLEMENTATION
    # ----------------------------------------------------------------------

    def optimize(self, max_iterations: int = 10, destroy_fraction: float = 0.25):
        """Run the LNS optimization."""
        print("\n--- Starting LNS Optimization Loop ---")
        
        unassigned_at_start = self.current_solution[self.current_solution['assigned_rake'] == UNASSIGNED_MARKER]['order_item_id'].tolist()
        if unassigned_at_start:
            print(f"INFO: {len(unassigned_at_start)} orders UNASSIGNED by MILP added to delay pool.")
            self.delayed_orders.update(unassigned_at_start)
        
        initial_efficiency = self._calculate_efficiency(self.current_solution)
        print(f"Initial Best Cost: {self.best_cost:.2f} | Initial Efficiency: {initial_efficiency:.2f}%")

        for i in range(max_iterations):
            print(f"\n--- Iteration {i+1}/{max_iterations} ---")
            
            # --- Destroy Phase ---
            print("  [DESTROY] Starting destruction...")
            unassigned_orders_current, solution_after_destroy = self._destroy_phase(destroy_fraction)
            
            orders_to_repair = unassigned_orders_current.union(self.delayed_orders)
            print(f"  [DESTROY] Total orders to repair/reconsider: {len(orders_to_repair)}")
            
            if not orders_to_repair and not unassigned_orders_current:
                print("  No orders destroyed or delayed. Stopping early.")
                break
            
            # --- Repair Phase ---
            print("  [REPAIR] Starting CP-SAT repair...")
            new_solution, delayed_in_repair = self._repair_phase(orders_to_repair, solution_after_destroy)
            
            self.delayed_orders = delayed_in_repair
            
            # --- Acceptance Criterion ---
            current_cost = self._calculate_cost(new_solution)
            current_efficiency = self._calculate_efficiency(new_solution)
            
            print(f"  [REPAIR] Cost after repair: {current_cost:.2f} | Efficiency: {current_efficiency:.2f}%")
            
            if current_cost < self.best_cost:
                print(f"  [ACCEPT] New BEST solution found! Cost improved from {self.best_cost:.2f} to {current_cost:.2f}")
                self.best_solution = new_solution.copy()
                self.best_cost = current_cost
                self.current_solution = new_solution.copy()
            else:
                print("  [ACCEPT] New solution rejected. Cost did not improve. Reverting.")
                self.current_solution = self.best_solution.copy() 

        # Final output generation
        self._generate_output_files()
        self._generate_rake_summary_manifest()
        
        return self.best_solution

    def _calculate_cost(self, solution: pd.DataFrame) -> float:
        """Calculate the total cost for a given solution."""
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
        assigned_solution['total_cost_calc'] = assigned_solution[qty_col] * assigned_solution[cost_col + '_base']
        total_cost = assigned_solution['total_cost_calc'].sum()
        
        delayed_orders = temp_df[temp_df['assigned_rake'] == DELAY_MARKER]
        
        delayed_penalty = (
            delayed_orders[qty_col] * UNASSIGNED_PENALTY_LNS * (6 - delayed_orders['priority_weight'])
        ).sum()
        
        return total_cost + delayed_penalty

    def _destroy_phase(self, fraction: float = 0.25) -> Tuple[Set[str], pd.DataFrame]:
        """Destroy phase: Randomly unassign a subset of orders."""
        order_id_col = self.field_map.get('ORDER_ID')
        
        assigned_orders_df = self.current_solution[
            ~self.current_solution['assigned_rake'].isin([UNASSIGNED_MARKER, DELAY_MARKER])
        ]
        assigned_orders_list = assigned_orders_df[order_id_col].tolist()
        
        if not assigned_orders_list:
            return set(), self.current_solution.copy()
            
        num_to_unassign = max(1, int(len(assigned_orders_list) * fraction))
        
        unassign_orders_ids = set(random.sample(assigned_orders_list, num_to_unassign))
        
        solution_after_destroy = self.current_solution.copy()
        solution_after_destroy.loc[
            solution_after_destroy[order_id_col].isin(unassign_orders_ids), 
            'assigned_rake'
        ] = UNASSIGNED_MARKER
        
        return unassign_orders_ids, solution_after_destroy

    def _repair_phase(self, unassigned_orders: Set[str], current_solution_base: pd.DataFrame) -> Tuple[pd.DataFrame, Set[str]]:
        """Repair phase: Reassign unassigned/delayed orders using CP-SAT."""
        order_id_col = self.field_map.get('ORDER_ID')
        product_col = self.field_map.get('PRODUCT_TYPE')
        qty_col = self.field_map.get('ORDER_QUANTITY')
        
        orders_to_assign = self.df_orders[self.df_orders[order_id_col].isin(unassigned_orders)].copy()
        if orders_to_assign.empty:
            return current_solution_base.copy(), set()
        
        available_rakes_id = self.df_rakes['rake_id'].unique().tolist()
        
        model = cp_model.CpModel()
        x = {} 
        rake_capacities = self.df_rakes.set_index('rake_id')['rake_capacity_wagons'].to_dict()
        
        # Create decision variables
        for _, order in orders_to_assign.iterrows():
            order_id = order[order_id_col]
            product_type = order[product_col]
            compatible_sy_ids = self.compatibility.get(product_type, [])
            for rake_id in available_rakes_id:
                if rake_id in compatible_sy_ids:
                    x[(order_id, rake_id)] = model.NewBoolVar(f'x_{order_id}_{rake_id}')
        
        # 1. Calculate current rake loads
        rake_loads = current_solution_base[
            ~current_solution_base['assigned_rake'].isin([UNASSIGNED_MARKER, DELAY_MARKER])
        ].groupby('assigned_rake')[qty_col].sum()
        
        # 2. Assignment Constraint & Objective
        assignment_cost_terms = []
        unassigned_indicators = {}
        
        for _, order in orders_to_assign.iterrows():
            order_id = order[order_id_col]
            order_qty = order[qty_col]
            order_cost = order.get('UNIT_COST', 1.0)
            priority_weight = order.get('priority_weight', 3) 
            
            compatible_assignments = [
                x[(order_id, rake_id)] 
                for rake_id in available_rakes_id
                if (order_id, rake_id) in x
            ]
            
            is_assigned = model.NewBoolVar(f'is_assigned_{order_id}')
            if compatible_assignments:
                model.Add(sum(compatible_assignments) == is_assigned) 
            else:
                model.Add(is_assigned == 0) 
                
            unassigned_indicators[order_id] = is_assigned.Not()
            
            for rake_id in available_rakes_id:
                if (order_id, rake_id) in x:
                    cost = int(order_qty * order_cost)
                    assignment_cost_terms.append(x[(order_id, rake_id)] * cost)
            
            unassigned_penalty_term = unassigned_indicators[order_id] * int(order_qty * UNASSIGNED_PENALTY_LNS * (6 - priority_weight))
            assignment_cost_terms.append(unassigned_penalty_term)

        # 3. Rake Capacity Constraints
        for rake_id, capacity in rake_capacities.items():
            current_load = int(rake_loads.get(rake_id, 0))
            
            assigned_quantities_sum = []
            for _, order in orders_to_assign.iterrows():
                order_id = order[order_id_col]
                if (order_id, rake_id) in x:
                    order_qty = int(order[qty_col])
                    assigned_quantities_sum.append(x[(order_id, rake_id)] * order_qty)
            
            if assigned_quantities_sum:
                model.Add(current_load + sum(assigned_quantities_sum) <= capacity)

        # 4. Minimize total cost
        model.Minimize(sum(assignment_cost_terms))

        # --- Solve ---
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 10.0
        status = solver.Solve(model)
        
        print(f"    [CP-SAT] Solver status: {solver.StatusName(status)}")
        
        new_assignment = current_solution_base.copy()
        newly_delayed_orders = set()

        if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
            for _, order in orders_to_assign.iterrows():
                order_id = order[order_id_col]
                assigned = False
                
                for rake_id in available_rakes_id:
                    if (order_id, rake_id) in x and solver.BooleanValue(x[(order_id, rake_id)]):
                        new_assignment.loc[
                            new_assignment[order_id_col] == order_id, 
                            'assigned_rake'
                        ] = rake_id
                        assigned = True
                        break
                
                if not assigned:
                    new_assignment.loc[
                        new_assignment[order_id_col] == order_id, 
                        'assigned_rake'
                    ] = DELAY_MARKER
                    newly_delayed_orders.add(order_id)
        else:
            for order_id in unassigned_orders:
                 new_assignment.loc[
                    new_assignment[order_id_col] == order_id, 
                    'assigned_rake'
                ] = DELAY_MARKER
                 newly_delayed_orders.add(order_id)

        print(f"    [REPAIR] Assigned {len(unassigned_orders) - len(newly_delayed_orders)} orders.")
        return new_assignment, newly_delayed_orders
    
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

        dest_col = self.field_map['DESTINATION_ID'] # 'customer_location_id'

        # --- CRITICAL REPAIR: If customer_location_id missing, map it from customer_id ---
        if dest_col not in assigned_today.columns:
            print(f"  Output Repair: '{dest_col}' missing. Attempting to map from customer_id...")
            if 'customer_id' in assigned_today.columns:
                assigned_today[dest_col] = assigned_today['customer_id'].map(self.cust_id_to_loc_map)
                
                if assigned_today[dest_col].isna().any():
                    print("  Warning: Some customer IDs could not be mapped to locations.")
                    assigned_today[dest_col] = assigned_today[dest_col].fillna('UNKNOWN_LOC')
            else:
                print("  Error: 'customer_id' also missing. Cannot map locations.")
                assigned_today[dest_col] = 'UNKNOWN_LOC'

        # --- Time/Number Assignment ---
        grouping_columns = ['assigned_rake', dest_col]
        
        if not assigned_today.empty:
            assigned_today['rake_group'] = assigned_today.groupby(grouping_columns).ngroup()
            assigned_rakes_map = assigned_today[['rake_group']].drop_duplicates().sort_values(by='rake_group')
            
            assigned_rakes_map['train_number'] = (assigned_rakes_map.index + 1).map(lambda x: str(x).zfill(5))
            assigned_today = assigned_today.merge(assigned_rakes_map, on='rake_group', how='left')

            # Add Time and Date (4-hour interval)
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

        # --- Final Rename ---
        rename_map = {
            'assigned_rake': 'source_stockyard_id',
            'order_item_id': 'order_id',
            self.field_map.get('PRODUCT_TYPE', 'product_id'): 'goods_product_id',
            'order_quantity': 'weight_tonnes', 
            dest_col: 'destination_location_id' 
        }
        final_dispatch_plan = assigned_today.rename(columns={k: v for k, v in rename_map.items() if k in assigned_today.columns})

        # Add wagon type assignment
        if 'goods_product_id' in final_dispatch_plan.columns:
            final_dispatch_plan['wagon_type_assigned'] = final_dispatch_plan['goods_product_id'].apply(
                lambda p: list(self.compatibility.get(p, ['BOXN']))[0] if self.compatibility.get(p) else 'BOXN'
            )

        # Merge Location Names
        if self.loc_id_to_name_map:
            # 1. Destination Name
            final_dispatch_plan['destination_name'] = final_dispatch_plan['destination_location_id'].map(self.loc_id_to_name_map).fillna(final_dispatch_plan['destination_location_id'])
            # 2. Source Name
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
            wagon_type_counts=('wagon_type_assigned', lambda x: dict(x.value_counts()))
        ).reset_index()

        # 2. Calculate Wagons and Capacity
        rake_summary = []
        for index, row in rake_composition.iterrows():
            total_wagons = 0
            total_capacity = 0
            
            for w_type, count in row['wagon_type_counts'].items():
                capacity_per_wagon = WAGON_TYPE_CAPACITIES.get(w_type, WAGON_TYPE_CAPACITIES['DEFAULT_TYPE'])
                total_wagons += count
                total_capacity += count * capacity_per_wagon

            rake_summary.append({
                'train_number': row['train_number'],
                'departure_time': row['departure_time'],
                'source_stockyard_id': row['source_stockyard_id'],
                'source_name': row['source_name'],
                'destination_location_id': row['destination_location_id'],
                'destination_name': row['destination_name'],
                'wagon_composition': json.dumps(row['wagon_type_counts']),
                'total_wagons_in_rake': total_wagons,
                'total_capacity_tonnes': total_capacity,
                'total_loaded_weight_tonnes': row['total_weight_tonnes'],
                'utilization_percent': (row['total_loaded_weight_tonnes'] / total_capacity) * 100 if total_capacity > 0 else 0
            })

        df_summary = pd.DataFrame(rake_summary)
        
        # --- Save Output ---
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

        # --- 2. Prepare Final Dispatch Plan Output ---
        final_cols = [c for c in ['train_number', 'departure_time', 'source_stockyard_id', 'source_name', 
                                  'destination_location_id', 'destination_name', 'order_id', 
                                  'goods_product_id', 'weight_tonnes', 'wagon_type_assigned', 
                                  'total_order_cost'] if c in assigned_today.columns]
        final_output = assigned_today[final_cols].copy()
        
        # --- 3. Prepare Delayed Orders Output ---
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
        else:
            delayed_output = pd.DataFrame(columns=['order_id', 'product_id', 'quantity_tonnes', 
                                                   'destination_location_id', 'status', 'priority'])

        # --- 4. Prepare Summary ---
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

        # --- 5. Save Output Files (Fixing int64 Error) ---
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
    
    # Assuming the MILP output is in the backend/data folder based on typical structure, 
    # OR locally if just generated. Checking both.
    milp_output_file = os.path.join(base_dir, 'backend', 'data', 'enhanced_optimal_rake_plan.csv')
    
    try:
        if not os.path.exists(milp_output_file):
            # Check local directory if not found in backend/data
            milp_output_file = "enhanced_optimal_rake_plan.csv" 
        
        if not os.path.exists(data_dir_path):
             raise FileNotFoundError(f"Data directory not found at: {data_dir_path}")

        optimizer = LNSRakeOptimizer(
            data_dir=data_dir_path,
            milp_output_path=milp_output_file,
            output_dir=os.path.join(os.getcwd(), 'LNS_optimizer_output')
        )
        
        optimizer.load_data()
        
        optimizer.optimize(max_iterations=100, destroy_fraction=0.20)
        
    except FileNotFoundError as e:
        print(f"\nFATAL ERROR: Could not find a required data file.")
        print(f"Error details: {str(e)}")
    except Exception as e:
        print(f"\nAn unexpected error occurred during optimization: {e}")
        traceback.print_exc()
        