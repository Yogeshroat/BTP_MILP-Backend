import os
import json
import pandas as pd
import random
from typing import List, Dict, Tuple, Set
from ortools.sat.python import cp_model
import traceback

# Constants for the LNS Optimizer
DELAY_MARKER = 'DEFERRED'
UNASSIGNED_MARKER = 'UNASSIGNED'
# High penalty for unassigned orders in CP-SAT, weighted by priority
UNASSIGNED_PENALTY_LNS = 1000000 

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
        
        self.field_map = {
            'ORDER_ID': 'order_item_id',
            'RAKE_ID': 'rake_id',
            'DESTINATION_ID': 'customer_location_id',
            'PRODUCT_TYPE': 'product_id',
            'ORDER_QUANTITY': 'order_quantity',
            'UNIT_COST': 'UNIT_COST' 
        }
        
        # DataFrames
        self.df_orders = None    
        self.df_rakes = None     
        self.df_wagons = None    
        self.compatibility = None 
        
        # Solution tracking
        self.current_solution = None 
        self.best_solution = None
        self.best_cost = float('inf')
        self.delayed_orders = set() 
        self.total_initial_orders = 0


    # ----------------------------------------------------------------------
    # 1. DATA LOADING AND INITIALIZATION
    # ----------------------------------------------------------------------

    def _load_json_data(self, file_name: str) -> List[Dict]:
        """Helper to load JSON data, handling relative paths."""
        file_path = os.path.join(self.data_dir, file_name)
        try:
            print(f"  Attempting to load: {file_name}")
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            current_file_dir = os.path.dirname(os.path.abspath(__file__))
            fallback_path = os.path.join(current_file_dir, '..', 'data_appender', 'entity_datasets', file_name)
            if os.path.exists(fallback_path):
                 print(f"  Loading {file_name} from fallback path.")
                 with open(fallback_path, 'r', encoding='utf-8') as f:
                     return json.load(f)

            raise FileNotFoundError(f"Required input file not found: {file_name}")
        except Exception as e:
            raise Exception(f"Error reading {file_name}: {str(e)}")

    def _load_milp_solution(self) -> pd.DataFrame:
        """Loads MILP output and converts it into a warm start solution/demand pool."""
        print(f"  Loading MILP solution from: {self.milp_output_path}")
        df_milp = pd.read_csv(self.milp_output_path)
        
        # We use the MILP output file as the authoritative order list (Fix for size mismatch)
        df_milp['order_item_id'] = df_milp['customer_id'].astype(str) + '_' + df_milp['product_id'].astype(str)
        df_milp = df_milp.rename(columns={'cmo_stockyard_location_id': 'assigned_rake'})

        # The initial assignment is the entire MILP data, assuming it represents assigned orders.
        current_solution = df_milp.copy()
        
        # Add required columns if missing (e.g., if MILP output is sparse)
        if 'priority_weight' not in current_solution.columns:
             current_solution['priority_weight'] = 3 
        if 'UNIT_COST' not in current_solution.columns:
             current_solution['UNIT_COST'] = 1.0 
        
        print(f"  MILP solution processed. Total order items (Demand Pool): {len(df_milp)}")
        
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
            customer_products_raw = self._load_json_data('customer_products.json')
            self.df_rakes = pd.DataFrame(self._load_json_data('stockyard_rakes.json'))
            self.df_wagons = pd.DataFrame(self._load_json_data('stockyard_wagons.json'))
            
            # Fix: Load and Convert Compatibility Data
            compatibility_raw = self._load_json_data('product_wagon_compatibility.json')
            if isinstance(compatibility_raw, list):
                sample_item = compatibility_raw[0]
                prod_key = [k for k in sample_item.keys() if 'product' in k.lower()][0]
                wagon_key = [k for k in sample_item.keys() if 'wagon' in k.lower()][0]
                self.compatibility = {item[prod_key]: item[wagon_key] for item in compatibility_raw}
            else:
                self.compatibility = compatibility_raw
            
            # 2. LOAD MILP SOLUTION AND USE IT AS THE AUTHORITATIVE ORDER LIST
            self.current_solution = self._load_milp_solution() 
            
            # Set the authoritative order list (self.df_orders) from the MILP file contents
            self.df_orders = self.current_solution.copy() 
            self.total_initial_orders = len(self.df_orders)
            
            # Convert critical columns to numeric types (CRITICAL FIX for ValueError and 0.00 cost)
            # Assuming 'quantity_tonnes' or similar is the quantity column in the MILP file
            qty_col_milp = 'quantity_tonnes' if 'quantity_tonnes' in self.df_orders.columns else 'weight_tonnes'

            self.df_orders['order_quantity'] = pd.to_numeric(self.df_orders[qty_col_milp], errors='coerce').fillna(0).astype(int)
            self.df_orders['UNIT_COST'] = pd.to_numeric(self.df_orders['UNIT_COST'], errors='coerce').fillna(1.0)
            self.df_orders['priority_weight'] = pd.to_numeric(self.df_orders['priority_weight'], errors='coerce').fillna(3)
            
            # Update current solution with cleaned numeric data
            self.current_solution = self.df_orders.copy()
            
            # 3. Create Compatibility Map
            self.compatibility = self._create_product_rake_compatibility()
            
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
            cost_after_destroy = self._calculate_cost(self.current_solution.copy())
            efficiency_after_destroy = self._calculate_efficiency(self.current_solution.copy())
            print(f"  [DESTROY] No assigned orders available. Cost: {cost_after_destroy:.2f} | Efficiency: {efficiency_after_destroy:.2f}%")
            return set(), self.current_solution.copy()
            
        num_to_unassign = max(1, int(len(assigned_orders_list) * fraction))
        
        unassign_orders_ids = set(random.sample(assigned_orders_list, num_to_unassign))
        
        solution_after_destroy = self.current_solution.copy()
        solution_after_destroy.loc[
            solution_after_destroy[order_id_col].isin(unassign_orders_ids), 
            'assigned_rake'
        ] = UNASSIGNED_MARKER
        
        cost_after_destroy = self._calculate_cost(solution_after_destroy)
        efficiency_after_destroy = self._calculate_efficiency(solution_after_destroy)
        
        print(f"  [DESTROY] Destroyed {len(unassign_orders_ids)} orders. Cost: {cost_after_destroy:.2f} | Efficiency: {efficiency_after_destroy:.2f}%")
        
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
        
        print(f"    [CP-SAT] Orders in pool: {len(orders_to_assign)}. Assignment variables: {len(x)}.")
        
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
    # 3. OUTPUT GENERATION
    # ----------------------------------------------------------------------

    def _generate_output_files(self):
        """Generates final dispatch plan, delayed orders list, and summary."""
        print("\n--- Generating Final Output Files ---")
        final_solution = self.best_solution.copy()
        assigned_today = final_solution[
            ~final_solution['assigned_rake'].isin([DELAY_MARKER, UNASSIGNED_MARKER])
        ].copy()
        delayed_orders = final_solution[final_solution['assigned_rake'] == DELAY_MARKER].copy()

        # --- 1. Create rake groups and train numbers ---
        grouping_columns = ['assigned_rake']
        dest_column = self.field_map.get('DESTINATION_ID')
        
        if dest_column and dest_column in assigned_today.columns:
            grouping_columns.append(dest_column)

        if not assigned_today.empty:
            rake_group_key = assigned_today.groupby(grouping_columns).ngroup()
            assigned_today['rake_group'] = rake_group_key
            assigned_rakes_map = assigned_today[['rake_group']].drop_duplicates().sort_values(by='rake_group')
            
            assigned_rakes_map['train_number'] = (assigned_rakes_map.index + 1).astype(str).str.zfill(5)
            assigned_today = assigned_today.merge(assigned_rakes_map, on='rake_group', how='left')
            print(f"  Total Rakes Formed (Unique SY-Dest pairs): {assigned_rakes_map.shape[0]}")
        else:
            assigned_today['train_number'] = None

        # --- 2. Prepare Final Dispatch Plan (All Details) ---
        rename_map = {
            'assigned_rake': 'source_stockyard_id',
            'order_item_id': 'order_id',
            self.field_map.get('PRODUCT_TYPE', 'product_id'): 'goods_product_id',
            self.field_map.get('ORDER_QUANTITY', 'order_quantity'): 'weight_tonnes',
            self.field_map.get('DESTINATION_ID', 'destination_id'): 'destination_location_id'
        }
        
        final_rename_map = {k: v for k, v in rename_map.items() if k in assigned_today.columns}
        final_dispatch_plan = assigned_today.rename(columns=final_rename_map)

        if 'goods_product_id' in final_dispatch_plan.columns:
            final_dispatch_plan['wagon_type_assigned'] = final_dispatch_plan['goods_product_id'].apply(
                lambda p: list(self.compatibility.get(p, ['BOXN']))[0] if self.compatibility.get(p) else 'BOXN'
            )

        final_cols = [c for c in ['train_number', 'source_stockyard_id', 'destination_location_id', 'order_id', 
                                  'goods_product_id', 'weight_tonnes', 'wagon_type_assigned'] if c in final_dispatch_plan.columns]
        final_output = final_dispatch_plan[final_cols].copy()
        
        # --- 3. Prepare Delayed Orders ---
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

        # --- 5. Save Output Files ---
        os.makedirs(self.output_dir, exist_ok=True)
        
        if not final_output.empty:
            final_output.to_csv(os.path.join(self.output_dir, "final_rake_dispatch_plan.csv"), index=False)
            final_output.to_json(os.path.join(self.output_dir, "final_rake_dispatch_plan.json"), orient='records', indent=2)
        
        if not delayed_output.empty:
            delayed_output.to_csv(os.path.join(self.output_dir, "delayed_trains.csv"), index=False)
            delayed_output.to_json(os.path.join(self.output_dir, "delayed_trains.json"), orient='records', indent=2)
        
        with open(os.path.join(self.output_dir, "lns_optimization_summary.json"), 'w') as f:
            json.dump(summary_data, f, indent=2)

        print("--- Output Files Saved ---")


    def get_delayed_orders_df(self):
        """Public method to get the final delayed orders DataFrame."""
        return self.best_solution[self.best_solution['assigned_rake'] == DELAY_MARKER].copy()
    
# Boilerplate to run the optimizer - PLACEHOLDER EXECUTION

if __name__ == "__main__":
    
    # --- DUMMY PATHS AND FILE CHECK ---
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    # Assumed paths for execution:
    data_dir_path = os.path.join(base_dir, 'data_appender', 'entity_datasets')
    milp_output_file = os.path.join(base_dir, 'backend', 'data', 'enhanced_optimal_rake_plan.csv')

    
    try:
        if not os.path.exists(milp_output_file):
            milp_output_file = "enhanced_optimal_rake_plan.csv" 
        if not os.path.exists(data_dir_path):
            data_dir_path = os.path.join(os.getcwd(), 'data_appender', 'entity_datasets')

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