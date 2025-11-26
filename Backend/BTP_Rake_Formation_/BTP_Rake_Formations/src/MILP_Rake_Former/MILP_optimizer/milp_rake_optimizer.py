#!/usr/bin/env python3
"""
ENHANCED MILP optimizer (multi-stockyard, priority-based with distance thresholds)

Save next to your project and run after running the entity data generator.
"""
import os
import json
import math
import pandas as pd
from gurobipy import Model, GRB, quicksum

# Tunable constants
PER_TONNE_TRANSPORT_COST_FACTOR = 0.1
STOCKYARD_USE_PENALTY = 8000
MULTI_STOCKYARD_PENALTY = 15000  # Additional penalty for using multiple stockyards
BIGM = 1e7
SLACK_PENALTY_MULTIPLIER = 1000
MAX_RAKE_SIZE = 58
MIN_RAKE_SIZE = 10

# Distance thresholds by priority (km)
PRIORITY_DISTANCE_THRESHOLDS = {
    1: 1000,  # Highest priority - can access distant stockyards
    2: 800,   # High priority
    3: 500,   # Medium priority
    4: 300,   # Low priority - restricted to nearby stockyards
    5: 200    # Lowest priority
}

# Maximum stockyards per customer based on priority
MAX_STOCKYARDS_PER_CUSTOMER = {
    1: 3,  # Highest priority can use up to 3 stockyards
    2: 2,  # High priority can use up to 2 stockyards
    3: 2,  # Medium priority
    4: 1,  # Low priority - prefer single stockyard
    5: 1   # Lowest priority
}

# Wagon type specifications
WAGON_TYPES = {
    'BOXN': {'capacity_tonnes': 58, 'loading_cost_multiplier': 1.0},
    'BCN': {'capacity_tonnes': 61, 'loading_cost_multiplier': 1.1},
    'BOST': {'capacity_tonnes': 65, 'loading_cost_multiplier': 1.2},
    'BRH': {'capacity_tonnes': 55, 'loading_cost_multiplier': 0.9},
    'BOY': {'capacity_tonnes': 60, 'loading_cost_multiplier': 1.05}
}

# Product to wagon type mapping
PRODUCT_WAGON_MAP = {
    'PROD_HRC_001': ['BOXN', 'BOY'],
    'PROD_CRS_001': ['BOXN', 'BOY'],
    'PROD_GI_001': ['BOXN', 'BOY'],
    'PROD_HRP_001': ['BCN', 'BRH', 'BOY'],
    'PROD_SLB_001': ['BOST', 'BRH'],
}

class EnhancedRakeFormationOptimizer:
    def __init__(self, data_dir='data_appender/entity_datasets', output_dir=None, time_index=0):
        self.data_dir = self._resolve_data_dir(data_dir)
        self.output_dir = self._resolve_output_dir(output_dir)
        self.time_index = time_index  # Current time period for planning
        self.data = {}
        self.model = None
        self.load_data()
        self.prepare_data()

    def _resolve_data_dir(self, hint):
        here = os.path.abspath(os.path.dirname(__file__))
        candidates = [
            hint,
            os.path.join(here, 'data_appender', 'entity_datasets'),
            os.path.join(here, '..', 'data_appender', 'entity_datasets'),
            os.path.join(os.getcwd(), 'data_appender', 'entity_datasets'),
        ]
        for c in candidates:
            if c and os.path.isdir(c):
                return os.path.abspath(c)
        raise FileNotFoundError(f"Could not find dataset folder among candidates: {candidates}")

    def _resolve_output_dir(self, output_dir):
        if output_dir:
            return output_dir

        here = os.path.abspath(os.path.dirname(__file__))
        candidates = [
            os.path.join(here, '..', 'backend', 'data'),
            os.path.join(here, 'backend', 'data'),
            os.path.join(here, '..', '..', 'backend', 'data'),
            os.path.join(os.getcwd(), 'backend', 'data'),
            os.path.join(os.getcwd(), 'MILP_Rake_Former', 'backend', 'data'),
        ]

        for candidate in candidates:
            candidate_path = os.path.abspath(candidate)
            if os.path.exists(os.path.dirname(candidate_path)):
                os.makedirs(candidate_path, exist_ok=True)
                return candidate_path

        fallback = os.path.join(os.getcwd(), 'output_data')
        os.makedirs(fallback, exist_ok=True)
        print(f"Warning: Using fallback output directory: {fallback}")
        return fallback

    def load_data(self):
        d = self.data_dir
        def try_read(name, alt=None):
            a = os.path.join(d, name)
            b = os.path.join(d, alt) if alt else None
            if os.path.exists(a):
                return pd.read_csv(a)
            if b and os.path.exists(b):
                return pd.read_csv(b)
            raise FileNotFoundError(f"Missing dataset: {name} (or {alt}) in {d}")

        self.data['stockyards'] = try_read('stockyards.csv', 'cmo_stockyards.csv')
        self.data['stockyard_locations'] = try_read('stockyard_locations.csv', 'cmo_stockyard_locations.csv')
        self.data['stockyard_products'] = try_read('stockyard_products.csv', 'cmo_stockyard_products.csv')
        self.data['stockyard_rakes'] = try_read('stockyard_rakes.csv', 'cmo_stockyard_rakes.csv')
        self.data['stockyard_wagons'] = try_read('stockyard_wagons.csv', 'cmo_stockyard_wagons.csv')
        self.data['customers'] = try_read('customers.csv', 'customers.csv')
        self.data['customer_locations'] = try_read('customer_locations.csv', 'customer_locations.csv')
        self.data['customer_products'] = try_read('customer_products.csv', 'customer_products.csv')
        self.data['stockyard_customer_distances'] = try_read('stockyard_customer_distances.csv')

        # Try to load stockyard replenishment data if available
        try:
            self.data['stockyard_replenishment'] = try_read('stockyard_replenishment.csv')
        except FileNotFoundError:
            print("Warning: stockyard_replenishment.csv not found - using current availability only")
            self.data['stockyard_replenishment'] = pd.DataFrame()

        try:
            self.data['bokaro_stockyard_distances'] = try_read('bokaro_stockyard_distances.csv')
        except FileNotFoundError:
            self.data['bokaro_stockyard_distances'] = pd.DataFrame(columns=['cmo_stockyard_location_id','distance_km'])

        print("Datasets loaded from:", self.data_dir)
        print("Output will be saved to:", self.output_dir)

    def prepare_data(self):
        # Basic sets
        self.stockyards = sorted(self.data['stockyard_products']['cmo_stockyard_location_id'].unique().tolist())
        self.customers = sorted(self.data['customers']['customer_id'].unique().tolist())

        # Customer product lists and demands
        self.customer_product_lists = {}
        self.customer_demands = {}

        for _, r in self.data['customer_products'].iterrows():
            customer_id = r['customer_id']
            product_list = json.loads(r['product_list'])
            quantity_list = json.loads(r['quantity_list'])

            self.customer_product_lists[customer_id] = product_list
            for product_id, quantity in zip(product_list, quantity_list):
                self.customer_demands[(customer_id, product_id)] = float(quantity)

        # All unique products across customers
        self.products = sorted(list(set(
            product_id
            for product_list in self.customer_product_lists.values()
            for product_id in product_list
        )))

        # Customer location mapping
        self.customer_location = {r['customer_id']: r['customer_location_id'] for _, r in self.data['customers'].iterrows()}

        # Stockyard product data
        self.availability = {}
        self.loading_cost = {}
        self.qty_per_wagon = {}
        self.wagon_type_required = {}

        for _, r in self.data['stockyard_products'].iterrows():
            s = r['cmo_stockyard_location_id']
            p = r['product_id']
            self.availability[(s,p)] = float(r['quantity_available_tonnes'])
            self.loading_cost[(s,p)] = float(r.get('loading_cost', 0.0))
            self.qty_per_wagon[(s,p)] = float(r.get('quantity_per_wagon_tonnes', 1.0))
            self.wagon_type_required[(s,p)] = r.get('wagon_type_required', 'BOXN')

        # Distance data
        self.distance = {}
        for _, r in self.data['stockyard_customer_distances'].iterrows():
            self.distance[(r['cmo_stockyard_location_id'], r['customer_location_id'])] = float(r['distance_km'])

        # Customer priority
        self.priority = {r['customer_id']: int(r.get('priority_weight', 3)) for _, r in self.data['customers'].iterrows()}

        # Available resources
        self.available_wagons = {}
        for _, r in self.data['stockyard_wagons'].iterrows():
            if r['wagon_status'] == 'Available':
                s = r['cmo_stockyard_location_id']
                w_type = r['wagon_type']
                key = (s, w_type)
                self.available_wagons[key] = self.available_wagons.get(key, 0) + 1

        self.available_rakes = {}
        for _, r in self.data['stockyard_rakes'].iterrows():
            if r['rake_status'] == 'Available':
                s = r['cmo_stockyard_location_id']
                self.available_rakes[s] = self.available_rakes.get(s, 0) + 1

        # NEW: Enhanced valid assignments considering partial fulfillment
        self.valid_assignments = {}
        self.product_availability = {}  # Track which stockyards have which products

        for s in self.stockyards:
            for c in self.customers:
                customer_products = self.customer_product_lists.get(c, [])
                available_products = []

                # Check which products are available at this stockyard
                for p in customer_products:
                    if (s, p) in self.availability and self.availability[(s, p)] >= self.customer_demands.get((c, p), 0):
                        available_products.append(p)

                # Store availability info
                self.product_availability[(s, c)] = available_products

                # Consider assignment valid if at least one product is available
                if available_products:
                    self.valid_assignments[(s, c)] = True

        # NEW: Replenishment data for future planning
        self.replenishment_schedule = {}
        if not self.data['stockyard_replenishment'].empty:
            for _, r in self.data['stockyard_replenishment'].iterrows():
                key = (r['cmo_stockyard_location_id'], r['product_id'], r['time_index'])
                self.replenishment_schedule[key] = float(r['quantity_tonnes'])

        # Compute BIGM
        max_avail = 0.0
        if len(self.availability) > 0:
            max_avail = max(self.availability.values())
        self.BIGM = max(max_avail * 10, BIGM)

        print("Enhanced data preparation complete:")
        print(f"  #stockyards={len(self.stockyards)}, #customers={len(self.customers)}")
        print(f"  #valid_assignments={len(self.valid_assignments)}")
        print(f"  Time index: {self.time_index}")

    def build_model(self):
        m = Model("Enhanced_RakeFormation_MultiStockyard")
        m.setParam('OutputFlag', 1)
        self.model = m

        # Variable dictionaries
        self.y = {}      # continuous tonnes: (s,p,c)
        self.w = {}      # integer wagons: (s,p,c,wagon_type)
        self.z = {}      # binary if stockyard s used for customer c (for any product)
        self.z_product = {}  # NEW: binary if stockyard s used for customer c for product p
        self.slack = {}  # slack (c,p)

        # NEW: Multi-stockyard tracking
        self.multi_stockyard_indicator = {}  # binary: 1 if customer uses multiple stockyards
        self.stockyard_count = {}  # count of stockyards used per customer

        # Rake formation variables
        self.rakes = {}
        self.wagon_alloc = {}
        self.rake_utilization = {}

        # Create variables for valid assignments
        for (s, c) in self.valid_assignments:
            self.z[(s,c)] = m.addVar(vtype=GRB.BINARY, name=f"z_{s}_{c}")
            self.rakes[(s,c)] = m.addVar(lb=0, vtype=GRB.INTEGER, name=f"rakes_{s}_{c}")

            for wagon_type in WAGON_TYPES.keys():
                self.wagon_alloc[(s,c,wagon_type)] = m.addVar(
                    lb=0, vtype=GRB.INTEGER, name=f"wagons_{s}_{c}_{wagon_type}"
                )

        # NEW: Create z_product variables for product-level assignments
        for c in self.customers:
            for p in self.customer_product_lists.get(c, []):
                for s in self.stockyards:
                    if (s, p) in self.availability and (s, c) in self.valid_assignments and p in self.product_availability.get((s, c), []):
                        self.z_product[(s,p,c)] = m.addVar(vtype=GRB.BINARY, name=f"z_product_{s}_{p}_{c}")

        # Create y,w variables for feasible assignments
        for c in self.customers:
            for p in self.customer_product_lists.get(c, []):
                for s in self.stockyards:
                    if (s, p) in self.availability and (s, c) in self.valid_assignments and p in self.product_availability.get((s, c), []):
                        self.y[(s,p,c)] = m.addVar(lb=0.0, vtype=GRB.CONTINUOUS, name=f"y_{s}_{p}_{c}")

                        allowed_wagon_types = PRODUCT_WAGON_MAP.get(p, ['BOXN'])
                        for wagon_type in allowed_wagon_types:
                            self.w[(s,p,c,wagon_type)] = m.addVar(
                                lb=0, vtype=GRB.INTEGER, name=f"w_{s}_{p}_{c}_{wagon_type}"
                            )

        # NEW: Multi-stockyard tracking variables
        for c in self.customers:
            self.multi_stockyard_indicator[c] = m.addVar(vtype=GRB.BINARY, name=f"multi_{c}")
            self.stockyard_count[c] = m.addVar(lb=0, vtype=GRB.INTEGER, name=f"stockyard_count_{c}")

        # DEMAND CONSTRAINTS - allow multiple stockyards
        for c in self.customers:
            customer_products = self.customer_product_lists.get(c, [])
            for p in customer_products:
                lhs = quicksum(self.y.get((s,p,c), 0.0) for s in self.stockyards if (s,p,c) in self.y)
                self.slack[(c,p)] = m.addVar(lb=0.0, vtype=GRB.CONTINUOUS, name=f"slack_{c}_{p}")
                m.addConstr(lhs + self.slack[(c,p)] >= self.customer_demands.get((c,p), 0), name=f"demand_{c}_{p}")

        # NEW: Product-level assignment constraints
        for (s,p,c) in self.z_product:
            # Link product assignment to stockyard-customer assignment
            m.addConstr(self.z_product[(s,p,c)] <= self.z.get((s,c), 0), name=f"link_z_product_{s}_{p}_{c}")
            # Link product quantity to assignment
            if (s,p,c) in self.y:
                m.addConstr(self.y[(s,p,c)] <= self.BIGM * self.z_product[(s,p,c)], name=f"link_y_z_product_{s}_{p}_{c}")

        # NEW: Multi-stockyard tracking constraints
        for c in self.customers:
            # Count stockyards used
            m.addConstr(
                self.stockyard_count[c] == quicksum(self.z.get((s,c), 0) for s in self.stockyards if (s,c) in self.z),
                name=f"stockyard_count_{c}"
            )
            # Indicator for multiple stockyards
            m.addConstr(
                self.multi_stockyard_indicator[c] >= (self.stockyard_count[c] - 1) / len(self.stockyards),
                name=f"multi_indicator_{c}"
            )

        # NEW: Priority-based distance constraints
        for c in self.customers:
            priority = self.priority.get(c, 3)
            max_distance = PRIORITY_DISTANCE_THRESHOLDS.get(priority, 500)
            max_stockyards = MAX_STOCKYARDS_PER_CUSTOMER.get(priority, 1)

            # Constrain maximum stockyards per customer based on priority
            m.addConstr(
                self.stockyard_count[c] <= max_stockyards,
                name=f"max_stockyards_{c}"
            )

            # Distance constraints for lower priority customers
            if priority >= 3:  # Medium to low priority
                for s in self.stockyards:
                    if (s,c) in self.z and (s, self.customer_location[c]) in self.distance:
                        distance = self.distance[(s, self.customer_location[c])]
                        if distance > max_distance:
                            # Restrict assignment if distance exceeds threshold
                            m.addConstr(self.z[(s,c)] == 0, name=f"distance_limit_{s}_{c}")

        # Wagon type constraints
        for (s,p,c) in [(s,p,c) for s in self.stockyards for c in self.customers for p in self.customer_product_lists.get(c, [])
                        if (s,p,c) in self.y]:
            allowed_wagon_types = PRODUCT_WAGON_MAP.get(p, ['BOXN'])
            m.addConstr(
                quicksum(self.w.get((s,p,c,wt), 0) for wt in allowed_wagon_types) ==
                quicksum(self.w.get((s,p,c,wt), 0) for wt in WAGON_TYPES.keys()),
                name=f"wagon_type_match_{s}_{p}_{c}"
            )

        # Quantity to wagon conversion
        for (s,p,c) in [(s,p,c) for s in self.stockyards for c in self.customers for p in self.customer_product_lists.get(c, [])
                        if (s,p,c) in self.y]:
            wagon_capacity_constraint = quicksum(
                self.w.get((s,p,c,wt), 0) * WAGON_TYPES[wt]['capacity_tonnes']
                for wt in WAGON_TYPES.keys()
            )
            m.addConstr(
                wagon_capacity_constraint >= self.y[(s,p,c)],
                name=f"wagon_capacity_{s}_{p}_{c}"
            )

        # Link wagon allocations
        for (s,c) in self.valid_assignments:
            for wagon_type in WAGON_TYPES.keys():
                total_wagons_this_type = quicksum(
                    self.w.get((s,p,c,wagon_type), 0)
                    for p in self.customer_product_lists.get(c, [])
                    if (s,p,c,wagon_type) in self.w
                )
                m.addConstr(
                    self.wagon_alloc[(s,c,wagon_type)] == total_wagons_this_type,
                    name=f"total_wagons_{s}_{c}_{wagon_type}"
                )

        # Rake formation constraints
        for (s,c) in self.valid_assignments:
            total_wagons = quicksum(self.wagon_alloc[(s,c,wt)] for wt in WAGON_TYPES.keys())

            m.addConstr(
                total_wagons >= MIN_RAKE_SIZE * self.z[(s,c)],
                name=f"min_rake_{s}_{c}"
            )

            m.addConstr(
                total_wagons <= MAX_RAKE_SIZE * self.rakes[(s,c)] + (MAX_RAKE_SIZE - 1) * (1 - self.z[(s,c)]),
                name=f"max_rake_{s}_{c}"
            )

            m.addConstr(
                self.rakes[(s,c)] >= total_wagons / MAX_RAKE_SIZE - (1 - self.z[(s,c)]) * self.BIGM,
                name=f"min_rakes_needed_{s}_{c}"
            )

        # Resource constraints
        for s in self.stockyards:
            for wagon_type in WAGON_TYPES.keys():
                total_wagons_used = quicksum(
                    self.wagon_alloc.get((s,c,wagon_type), 0)
                    for c in self.customers
                    if (s,c,wagon_type) in self.wagon_alloc
                )
                available = self.available_wagons.get((s, wagon_type), 0)
                m.addConstr(
                    total_wagons_used <= available,
                    name=f"available_wagons_{s}_{wagon_type}"
                )

        for s in self.stockyards:
            total_rakes_used = quicksum(
                self.rakes.get((s,c), 0)
                for c in self.customers
                if (s,c) in self.rakes
            )
            available_rakes = self.available_rakes.get(s, 0)
            m.addConstr(
                total_rakes_used <= available_rakes,
                name=f"available_rakes_{s}"
            )

        # Availability constraints
        for (s,p), avail in self.availability.items():
            lhs = quicksum(self.y.get((s,p,c), 0.0) for c in self.customers if (s,p,c) in self.y)
            m.addConstr(lhs <= avail, name=f"avail_{s}_{p}")

        # ENHANCED OBJECTIVE with multi-stockyard penalties
        transport = quicksum(
            self.y[(s,p,c)] * self.distance.get((s, self.customer_location.get(c)), 0.0) * PER_TONNE_TRANSPORT_COST_FACTOR
            for (s,p,c) in self.y
        )

        loading = quicksum(
            self.w[(s,p,c,wt)] * self.loading_cost.get((s,p), 0.0) * WAGON_TYPES[wt]['loading_cost_multiplier']
            for (s,p,c,wt) in self.w
        )

        stockyard_use = quicksum(STOCKYARD_USE_PENALTY * self.z[(s,c)] for (s,c) in self.z)

        # NEW: Multi-stockyard penalty
        multi_stockyard_penalty = quicksum(
            MULTI_STOCKYARD_PENALTY * self.multi_stockyard_indicator[c]
            for c in self.customers
        )

        priority_penalty = quicksum(
            (6 - self.priority.get(c,3)) * SLACK_PENALTY_MULTIPLIER * self.slack[(c,p)]  # Adjusted for priority 1-5
            for (c,p) in self.slack
        )

        rake_usage_cost = quicksum(5000 * self.rakes[(s,c)] for (s,c) in self.rakes)

        # Combined objective
        m.setObjective(
            transport + loading + stockyard_use + multi_stockyard_penalty + priority_penalty + rake_usage_cost,
            GRB.MINIMIZE
        )

        # Export model files
        try:
            m.update()
            lpfile = os.path.join(self.output_dir, "enhanced_rake_model.lp")
            m.write(lpfile)
            equations_file = os.path.join(self.output_dir, "enhanced_rake_equations.txt")
            with open(equations_file, "w") as f:
                for constr in m.getConstrs():
                    try:
                        row = m.getRow(constr)
                        f.write(f"{constr.ConstrName}: {row} {constr.Sense} {constr.RHS}\n")
                    except Exception:
                        f.write(f"{constr.ConstrName}\n")
            print("Wrote enhanced LP and equations files")
        except Exception as e:
            print("Warning: couldn't export LP/equations:", e)

        self.model = m
        print("Enhanced model built: vars:", len(m.getVars()), "constrs:", len(m.getConstrs()))

    def optimize(self, mipgap=0.01, timelimit=900):  # Increased time limit for complex model
        if self.model is None:
            raise RuntimeError("Model not built")
        self.model.setParam('MIPGap', mipgap)
        self.model.setParam('TimeLimit', timelimit)
        self.model.setParam('OutputFlag', 1)
        self.model.optimize()

        if self.model.Status in (GRB.OPTIMAL, GRB.TIME_LIMIT, GRB.SUBOPTIMAL):
            print("Optimization finished. Status:", self.model.Status, "Obj:", self.model.ObjVal)
            return True
        else:
            print("Optimization failed. Status:", self.model.Status)
            return False

    def extract_solution(self):
        if self.model is None:
            return None

        # Detailed allocation records
        rows = []
        rake_summary = []
        unplanned_orders = []

        # Track customer allocations
        customer_allocations = {}

        for (s,c) in self.valid_assignments:
            if self.z[(s,c)].X > 0.5:  # If this assignment is used
                num_rakes = int(round(self.rakes[(s,c)].X))
                total_wagons = 0
                wagon_breakdown = {}

                # Get wagon allocation by type
                for wt in WAGON_TYPES.keys():
                    if (s,c,wt) in self.wagon_alloc:
                        wagons = int(round(self.wagon_alloc[(s,c,wt)].X))
                        if wagons > 0:
                            wagon_breakdown[wt] = wagons
                            total_wagons += wagons

                # Get product allocations
                product_allocations = {}
                for p in self.customer_product_lists.get(c, []):
                    if (s,p,c) in self.y and self.y[(s,p,c)].X > 1e-3:
                        quantity = self.y[(s,p,c)].X
                        # Get wagon breakdown for this product
                        product_wagons = {}
                        for wt in PRODUCT_WAGON_MAP.get(p, ['BOXN']):
                            if (s,p,c,wt) in self.w:
                                w_count = self.w[(s,p,c,wt)].X
                                if w_count > 0.5:
                                    product_wagons[wt] = int(round(w_count))

                        product_allocations[p] = {
                            'quantity_tonnes': round(float(quantity), 2),
                            'wagons': product_wagons
                        }

                        dist = self.distance.get((s, self.customer_location.get(c)), 0.0)
                        trans_cost = quantity * dist * PER_TONNE_TRANSPORT_COST_FACTOR

                        # Calculate loading cost
                        load_cost = 0
                        for wt, count in product_wagons.items():
                            load_cost += count * self.loading_cost.get((s,p), 0.0) * WAGON_TYPES[wt]['loading_cost_multiplier']

                        rows.append({
                            "cmo_stockyard_location_id": s,
                            "product_id": p,
                            "customer_id": c,
                            "quantity_tonnes": round(float(quantity), 2),
                            "wagons_by_type": json.dumps(product_wagons),
                            "total_wagons": sum(product_wagons.values()),
                            "distance_km": round(float(dist), 2),
                            "transport_cost": round(float(trans_cost), 2),
                            "loading_cost": round(float(load_cost), 2),
                            "total_cost": round(float(trans_cost + load_cost), 2),
                            "rakes_used": num_rakes,
                            "customer_priority": self.priority.get(c, 3)
                        })

                        # Track customer allocation
                        if c not in customer_allocations:
                            customer_allocations[c] = []
                        customer_allocations[c].append({
                            'stockyard': s,
                            'product': p,
                            'quantity': round(float(quantity), 2)
                        })

                # Add to rake summary
                if num_rakes > 0:
                    rake_utilization = (total_wagons / (num_rakes * MAX_RAKE_SIZE)) * 100
                    rake_summary.append({
                        "stockyard_id": s,
                        "customer_id": c,
                        "rakes_allocated": num_rakes,
                        "total_wagons": total_wagons,
                        "wagon_breakdown": json.dumps(wagon_breakdown),
                        "rake_utilization_percent": round(float(rake_utilization), 2),
                        "products_delivered": list(product_allocations.keys()),
                        "customer_priority": self.priority.get(c, 3)
                    })

        # NEW: Identify unplanned orders
        for c in self.customers:
            total_fulfilled = 0
            total_demand = sum(self.customer_demands.get((c,p), 0) for p in self.customer_product_lists.get(c, []))

            for p in self.customer_product_lists.get(c, []):
                fulfilled = sum(self.y.get((s,p,c), 0.0).X for s in self.stockyards if (s,p,c) in self.y)
                total_fulfilled += fulfilled

            if total_fulfilled < total_demand - 1e-3:  # Some demand unfulfilled
                unplanned_orders.append({
                    "customer_id": c,
                    "priority": self.priority.get(c, 3),
                    "total_demand": round(float(total_demand), 2),
                    "fulfilled": round(float(total_fulfilled), 2),
                    "unfulfilled": round(float(total_demand - total_fulfilled), 2),
                    "reason": "Insufficient stockyard availability or distance constraints"
                })

        detailed_df = pd.DataFrame(rows)
        rake_df = pd.DataFrame(rake_summary)
        unplanned_df = pd.DataFrame(unplanned_orders)

        return detailed_df, rake_df, unplanned_df, customer_allocations

    def generate_plan(self):
        result = self.extract_solution()
        if result is None:
            print("No solution found.")
            return None

        detailed_df, rake_df, unplanned_df, customer_allocations = result

        # Save output files
        csv_path = os.path.join(self.output_dir, "enhanced_optimal_rake_plan.csv")
        detailed_df.to_csv(csv_path, index=False)

        # Generate comprehensive summary
        if not detailed_df.empty:
            total_rakes = detailed_df['rakes_used'].sum() if 'rakes_used' in detailed_df.columns else 0
            total_wagons = detailed_df['total_wagons'].sum() if 'total_wagons' in detailed_df.columns else 0

            # Calculate multi-stockyard usage
            multi_stockyard_customers = 0
            for c, allocations in customer_allocations.items():
                stockyards_used = len(set(allocation['stockyard'] for allocation in allocations))
                if stockyards_used > 1:
                    multi_stockyard_customers += 1

            summary = {
                "total_rakes_used": int(total_rakes),
                "total_wagons_used": int(total_wagons),
                "total_allocations": int(len(detailed_df)),
                "total_quantity_tonnes": float(detailed_df['quantity_tonnes'].sum()),
                "total_transport_cost": float(detailed_df['transport_cost'].sum()),
                "total_loading_cost": float(detailed_df['loading_cost'].sum()),
                "total_cost": float(detailed_df['total_cost'].sum()),
                "customers_served": int(detailed_df['customer_id'].nunique()),
                "products_delivered": int(detailed_df['product_id'].nunique()),
                "stockyards_utilized": int(detailed_df['cmo_stockyard_location_id'].nunique()),
                "multi_stockyard_customers": multi_stockyard_customers,
                "average_rake_utilization": float(rake_df['rake_utilization_percent'].mean()) if not rake_df.empty else 0,
                "unplanned_orders": int(len(unplanned_df)),
                "wagon_type_breakdown": self._get_wagon_type_breakdown(detailed_df),
                "priority_breakdown": self._get_priority_breakdown(detailed_df, unplanned_df)
            }
        else:
            summary = {
                "total_rakes_used": 0,
                "total_wagons_used": 0,
                "total_allocations": 0,
                "total_quantity_tonnes": 0,
                "total_transport_cost": 0,
                "total_loading_cost": 0,
                "total_cost": 0,
                "customers_served": 0,
                "products_delivered": 0,
                "stockyards_utilized": 0,
                "multi_stockyard_customers": 0,
                "average_rake_utilization": 0,
                "unplanned_orders": len(unplanned_df),
                "wagon_type_breakdown": {},
                "priority_breakdown": {}
            }

        json_path = os.path.join(self.output_dir, "enhanced_optimal_rake_plan_summary.json")
        with open(json_path, 'w') as f:
            json.dump(summary, f, indent=2)

        # Save additional output files
        if not rake_df.empty:
            rake_csv_path = os.path.join(self.output_dir, "enhanced_rake_allocations.csv")
            rake_df.to_csv(rake_csv_path, index=False)

        if not unplanned_df.empty:
            unplanned_csv_path = os.path.join(self.output_dir, "unplanned_orders.csv")
            unplanned_df.to_csv(unplanned_csv_path, index=False)
            print("✓ unplanned_orders.csv saved")

        print("✓ enhanced_optimal_rake_plan.csv saved to:", csv_path)
        print("✓ enhanced_optimal_rake_plan_summary.json saved to:", json_path)
        print("✓ enhanced_rake_equations.txt saved")
        print("✓ enhanced_rake_model.lp saved")

        return detailed_df, summary, unplanned_df

    def _get_wagon_type_breakdown(self, detailed_df):
        breakdown = {}
        for _, row in detailed_df.iterrows():
            if pd.notna(row['wagons_by_type']):
                wagon_data = json.loads(row['wagons_by_type'])
                for wagon_type, count in wagon_data.items():
                    breakdown[wagon_type] = breakdown.get(wagon_type, 0) + count
        return breakdown

    def _get_priority_breakdown(self, detailed_df, unplanned_df):
        priority_stats = {}
        all_priorities = set(detailed_df.get('customer_priority', [])) | set(unplanned_df.get('priority', []))

        for priority in all_priorities:
            served = len(detailed_df[detailed_df['customer_priority'] == priority]['customer_id'].unique())
            unplanned = len(unplanned_df[unplanned_df['priority'] == priority])
            total_customers = served + unplanned

            priority_stats[f"priority_{priority}"] = {
                "total_customers": total_customers,
                "served": served,
                "unplanned": unplanned,
                "service_rate": served / total_customers if total_customers > 0 else 0
            }

        return priority_stats

def main():
    print("="*80)
    print("SAIL BOKARO - ENHANCED MILP OPTIMIZER WITH MULTI-STOCKYARD SUPPORT")
    print("="*80)
    print("Features:")
    print("  • Multi-stockyard allocation with cost comparison")
    print("  • Priority-based distance thresholds")
    print("  • Flexible stockyard limits per customer priority")
    print("  • Identification of unplanned orders")
    print("="*80)

    # Create enhanced optimizer
    optimizer = EnhancedRakeFormationOptimizer(output_dir=os.path.join('..', 'backend', 'data'))

    optimizer.build_model()
    ok = optimizer.optimize()
    if ok:
        detailed_df, summary, unplanned_df = optimizer.generate_plan()

        # Print key insights
        print("\n" + "="*50)
        print("OPTIMIZATION RESULTS SUMMARY")
        print("="*50)
        print(f"Total cost: ₹{summary['total_cost']:,.2f}")
        print(f"Customers served: {summary['customers_served']}")
        print(f"Multi-stockyard customers: {summary['multi_stockyard_customers']}")
        print(f"Unplanned orders: {summary['unplanned_orders']}")
        print(f"Rakes used: {summary['total_rakes_used']}")
        print(f"Wagons used: {summary['total_wagons_used']}")

        if not unplanned_df.empty:
            print(f"\nUNPLANNED ORDERS (Priority breakdown):")
            for priority in sorted(unplanned_df['priority'].unique()):
                count = len(unplanned_df[unplanned_df['priority'] == priority])
                print(f"  Priority {priority}: {count} orders")

    else:
        print("Optimization not successful.")

if __name__ == "__main__":
    main()