# """CP-SAT based repair model for LNS"""
# from ortools.sat.python import cp_model
# import logging
# from typing import List, Dict, Any, Optional, Tuple
# from data_loader import TransportationTask, Customer, Stockyard, Product, Rake

# logger = logging.getLogger(__name__)


# class CPRepairModel:
#     """Constraint Programming repair model using OR-Tools CP-SAT"""

#     def __init__(
#         self,
#         data: Dict[str, Any],
#         remaining_tasks: List[TransportationTask],
#         destroyed_tasks: List[TransportationTask],
#         new_order: Optional[Dict[str, Any]] = None,
#     ):
#         self.data = data
#         self.remaining_tasks = remaining_tasks
#         self.destroyed_tasks = destroyed_tasks
#         self.new_order = new_order
#         self.model = cp_model.CpModel()

#         # Extract data components
#         self.customers: List[Customer] = data["customers"]
#         self.stockyards: List[Stockyard] = data["stockyards"]
#         self.products: List[Product] = data["products"]
#         self.rakes: List[Rake] = data["rake_allocations"]
#         self.distances: Dict[str, int] = data["distances"]
#         self.compatibility: Dict[str, List[str]] = data["compatibility"]
#         self.baseline_schedule: List[TransportationTask] = data["baseline_schedule"]

#         # Model variables
#         self.task_vars: Dict[str, Dict[str, Any]] = {}
#         self.rake_assignments: Dict[str, Dict[str, Any]] = {}
#         self.stockyard_assignments: Dict[str, Any] = {}

#         # Solution
#         self.solution: Optional[Dict[str, Any]] = None

#     def build_model(self):
#         """Build the CP-SAT model with constraints"""
#         self._create_variables()
#         self._add_precedence_constraints()
#         self._add_resource_constraints()
#         self._add_compatibility_constraints()
#         self._add_travel_time_constraints()
#         self._add_capacity_constraints()
#         self._define_objective()

#     def _create_variables(self):
#         """Create decision variables"""
#         all_tasks = self.remaining_tasks + self.destroyed_tasks

#         # Create task interval variables
#         for task in all_tasks:
#             task_id = task.id

#             # Start time variable
#             start_var = self.model.NewIntVar(0, 10000, f"start_{task_id}")

#             # Duration: fixed for remaining tasks, recomputed for destroyed tasks
#             if task in self.remaining_tasks:
#                 duration = task.scheduled_end - task.scheduled_start
#             else:
#                 duration = task.loading_time + task.travel_time + task.unloading_time

#             # End time variable
#             end_var = self.model.NewIntVar(0, 10000, f"end_{task_id}")
#             self.model.Add(end_var == start_var + duration)

#             # Interval variable
#             interval_var = self.model.NewIntervalVar(
#                 start_var, duration, end_var, f"interval_{task_id}"
#             )

#             self.task_vars[task_id] = {
#                 "start": start_var,
#                 "end": end_var,
#                 "interval": interval_var,
#                 "duration": duration,
#                 "task": task,
#             }

#             # Rake assignment (for destroyed tasks or those needing reassignment)
#             if task in self.destroyed_tasks:
#                 possible_rakes = self._get_compatible_rakes(task)
#                 if possible_rakes:
#                     rake_var = self.model.NewIntVar(
#                         0, len(possible_rakes) - 1, f"rake_{task_id}"
#                     )
#                     self.rake_assignments[task_id] = {
#                         "var": rake_var,
#                         "rakes": possible_rakes,
#                     }

#         # Add new order if present
#         if self.new_order:
#             self._add_new_order_variables()

#     def _add_new_order_variables(self):
#         """Add variables and constraints for new order"""
#         order = self.new_order
#         order_id = f"new_order_{order['order_id']}"

#         # Create task for new order - make it optional via presence var
#         start_var = self.model.NewIntVar(0, 10000, f"start_{order_id}")
#         duration = order.get("estimated_duration", 24)
#         end_var = self.model.NewIntVar(0, 10000, f"end_{order_id}")
#         self.model.Add(end_var == start_var + duration)

#         # Optional presence variable
#         presence_var = self.model.NewBoolVar(f"presence_{order_id}")
#         self.model.Add(start_var >= 0).OnlyEnforceIf(presence_var)
#         self.model.Add(start_var == -1).OnlyEnforceIf(presence_var.Not())

#         interval_var = self.model.NewOptionalIntervalVar(
#             start_var, duration, end_var, presence_var, f"interval_{order_id}"
#         )

#         # Find compatible resources
#         compatible_rakes = self._find_compatible_rakes_for_order(order)

#         if compatible_rakes:
#             rake_var = self.model.NewIntVar(
#                 0, len(compatible_rakes) - 1, f"rake_{order_id}"
#             )
#             self.rake_assignments[order_id] = {
#                 "var": rake_var,
#                 "rakes": compatible_rakes,
#             }

#         self.task_vars[order_id] = {
#             "start": start_var,
#             "end": end_var,
#             "interval": interval_var,
#             "duration": duration,
#             "presence": presence_var,
#             "task_type": "new_order",
#             "order_data": order,
#         }

#         # Due date constraint if specified - only enforce if present
#         if "requested_delivery_time" in order:
#             due_date = order["requested_delivery_time"]
#             self.model.Add(end_var <= due_date).OnlyEnforceIf(presence_var)

#         # Force the new order to be present (we want to schedule it)
#         self.model.Add(presence_var == 1)

#     def _add_precedence_constraints(self):
#         """Add precedence constraints between related tasks"""
#         # Group tasks by rake to maintain sequences
#         rake_tasks: Dict[str, List[Dict[str, Any]]] = {}
#         for task_var in self.task_vars.values():
#             task = task_var.get("task")
#             if task and hasattr(task, "rake_id"):
#                 if task.rake_id not in rake_tasks:
#                     rake_tasks[task.rake_id] = []
#                 rake_tasks[task.rake_id].append(task_var)

#         # Add precedence constraints within each rake
#         for rake_id, tasks in rake_tasks.items():
#             if len(tasks) > 1:
#                 # Sort by original start time for sequencing
#                 sorted_tasks = sorted(
#                     tasks,
#                     key=lambda x: x["task"].scheduled_start
#                     if hasattr(x["task"], "scheduled_start")
#                     else 0,
#                 )

#                 for i in range(len(sorted_tasks) - 1):
#                     self.model.Add(
#                         sorted_tasks[i]["end"] <= sorted_tasks[i + 1]["start"]
#                     )

#     def _add_resource_constraints(self):
#         """Add resource capacity constraints"""
#         # Rake availability constraints
#         rake_intervals: Dict[str, List[cp_model.IntervalVar]] = {}
#         for task_id, task_var in self.task_vars.items():
#             if task_id in self.rake_assignments:
#                 # Variable resource assignment: would need optional/no-overlap per rake
#                 # Not fully modeled here (would require more complex alternative-resource encoding)
#                 pass
#             elif hasattr(task_var.get("task", None), "rake_id"):
#                 rake_id = task_var["task"].rake_id
#                 if rake_id not in rake_intervals:
#                     rake_intervals[rake_id] = []
#                 rake_intervals[rake_id].append(task_var["interval"])

#         # Add no-overlap constraints for each fixed rake
#         for rake_id, intervals in rake_intervals.items():
#             if len(intervals) > 1:
#                 self.model.AddNoOverlap(intervals)

#         # Stockyard capacity constraints (simplified)
#         stockyard_intervals: Dict[str, List[cp_model.IntervalVar]] = {}
#         for task_var in self.task_vars.values():
#             task = task_var.get("task")
#             if task and hasattr(task, "source_stockyard"):
#                 stockyard_id = task.source_stockyard
#                 if stockyard_id not in stockyard_intervals:
#                     stockyard_intervals[stockyard_id] = []
#                 stockyard_intervals[stockyard_id].append(task_var["interval"])

#         # Limit concurrent operations at each stockyard
#         for stockyard_id, intervals in stockyard_intervals.items():
#             if len(intervals) > 1:
#                 stockyard = next(
#                     (s for s in self.stockyards if s.id == stockyard_id), None
#                 )
#                 if stockyard:
#                     max_parallel = max(1, stockyard.capacity // 100)  # Simplified
#                     self.model.AddCumulative(
#                         intervals, [1] * len(intervals), max_parallel
#                     )

#     def _add_compatibility_constraints(self):
#         """Add product-wagon compatibility constraints"""
#         for task_id, task_var in self.task_vars.items():
#             task = task_var.get("task")
#             if task and task_id in self.rake_assignments:
#                 compatible_wagons = self.compatibility.get(task.product, [])
#                 rake_info = self.rake_assignments[task_id]

#                 # Filter compatible rake indices
#                 compatible_indices = [
#                     i
#                     for i, rake in enumerate(rake_info["rakes"])
#                     if rake.wagon_type in compatible_wagons
#                 ]

#                 if compatible_indices:
#                     # OR-Tools expects a list of tuples for allowed values
#                     allowed = [(i,) for i in compatible_indices]
#                     self.model.AddAllowedAssignments([rake_info["var"]], allowed)

#     def _add_travel_time_constraints(self):
#         """Add travel time constraints between consecutive tasks (simplified)"""
#         # Placeholder for more detailed travel-time modeling
#         pass

#     def _add_capacity_constraints(self):
#         """Add capacity constraints for stockyards and wagons (simplified)"""
#         # Placeholder for more detailed capacity logic
#         pass

#     def _define_objective(self):
#         """Define the optimization objective - ENHANCED VERSION"""
#         objective_terms = []

#         # TODO: add regular objective terms (tardiness, disruption, etc.)

#         # STRONGER new order enforcement
#         if self.new_order:
#             new_order_id = f"new_order_{self.new_order['order_id']}"
#             if new_order_id in self.task_vars:
#                 new_order_var = self.task_vars[new_order_id]

#                 # Force the new order to be scheduled with very high penalty
#                 presence_var = new_order_var["presence"]
#                 self.model.Add(presence_var == 1)  # Force presence (again, for safety)

#                 # Heavy penalty if somehow marked as "not scheduled"
#                 not_scheduled = self.model.NewBoolVar("new_order_force")
#                 self.model.Add(new_order_var["start"] < 0).OnlyEnforceIf(not_scheduled)
#                 self.model.Add(new_order_var["start"] >= 0).OnlyEnforceIf(
#                     not_scheduled.Not()
#                 )
#                 objective_terms.append(not_scheduled * 1_000_000)

#         # If we have any objective terms, minimize them
#         if objective_terms:
#             self.model.Minimize(sum(objective_terms))

#     def _get_compatible_rakes(self, task: TransportationTask) -> List[Rake]:
#         """Find rakes compatible with task requirements"""
#         compatible_rakes: List[Rake] = []
#         for rake in self.rakes:
#             if (
#                 rake.wagon_type in self.compatibility.get(task.product, [])
#                 and rake.wagon_count >= task.quantity // 100  # Simplified capacity check
#             ):
#                 compatible_rakes.append(rake)
#         return compatible_rakes

#     def _find_compatible_rakes_for_order(
#         self, order: Dict[str, Any]
#     ) -> List[Rake]:
#         """Find rakes compatible with new order"""
#         product_id = order.get("product_id")
#         compatible_wagons = self.compatibility.get(product_id, [])
#         compatible_rakes: List[Rake] = []

#         for rake in self.rakes:
#             if rake.wagon_type in compatible_wagons:
#                 compatible_rakes.append(rake)

#         # Fallback: if nothing matches, allow all rakes
#         return compatible_rakes if compatible_rakes else self.rakes

#     def _find_compatible_stockyards_for_order(
#         self, order: Dict[str, Any]
#     ) -> List[Stockyard]:
#         """Find stockyards compatible with new order"""
#         product_id = order.get("product_id")
#         return [s for s in self.stockyards if product_id in s.available_products]

#     def _find_rake_index(
#         self, rake_id: str, rake_list: List[Rake]
#     ) -> Optional[int]:
#         """Find index of rake in list"""
#         for i, rake in enumerate(rake_list):
#             if rake.id == rake_id:
#                 return i
#         return None

#     def solve(self, time_limit: int = 30) -> Optional[Dict[str, Any]]:
#         """Solve the CP model"""
#         solver = cp_model.CpSolver()
#         solver.parameters.max_time_in_seconds = time_limit
#         solver.parameters.num_search_workers = 8

#         status = solver.Solve(self.model)

#         if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
#             return self._extract_solution(solver)
#         else:
#             logger.warning(f"CP solver failed with status: {status}")
#             return None

#     def _extract_solution(self, solver) -> Dict[str, Any]:
#         """Extract solution from solver - properly handle new/optional orders"""
#         solution: Dict[str, Any] = {
#             "tasks": [],
#             "objective_value": solver.ObjectiveValue(),
#             "status": "FEASIBLE",
#         }

#         for task_id, task_var in self.task_vars.items():
#             # For optional tasks (like new_order), skip if not present
#             if "presence" in task_var:
#                 is_present = solver.BooleanValue(task_var["presence"])
#                 if not is_present:
#                     continue

#             task_solution = {
#                 "task_id": task_id,
#                 "start_time": solver.Value(task_var["start"]),
#                 "end_time": solver.Value(task_var["end"]),
#                 "duration": task_var["duration"],
#             }

#             # Add resource assignments
#             if task_id in self.rake_assignments:
#                 rake_info = self.rake_assignments[task_id]
#                 rake_index = solver.Value(rake_info["var"])
#                 assigned_rake = rake_info["rakes"][rake_index]
#                 task_solution["rake_id"] = assigned_rake.id
#                 task_solution["wagon_type"] = assigned_rake.wagon_type

#             solution["tasks"].append(task_solution)

#         self.solution = solution
#         return solution





























































"""CP-SAT based repair model for LNS - FIXED VERSION"""
from ortools.sat.python import cp_model
import logging
from typing import List, Dict, Any, Optional, Tuple
from data_loader import TransportationTask, Customer, Stockyard, Product, Rake

logger = logging.getLogger(__name__)


class CPRepairModel:
    """Constraint Programming repair model using OR-Tools CP-SAT"""

    def __init__(
        self,
        data: Dict[str, Any],
        remaining_tasks: List[TransportationTask],
        destroyed_tasks: List[TransportationTask],
        new_order: Optional[Dict[str, Any]] = None,
    ):
        self.data = data
        self.remaining_tasks = remaining_tasks
        self.destroyed_tasks = destroyed_tasks
        self.new_order = new_order
        self.model = cp_model.CpModel()

        # Extract data components
        self.customers: List[Customer] = data["customers"]
        self.stockyards: List[Stockyard] = data["stockyards"]
        self.products: List[Product] = data["products"]
        self.rakes: List[Rake] = data["rake_allocations"]
        self.distances: Dict[str, int] = data["distances"]
        self.compatibility: Dict[str, List[str]] = data["compatibility"]
        self.baseline_schedule: List[TransportationTask] = data["baseline_schedule"]

        # Model variables
        self.task_vars: Dict[str, Dict[str, Any]] = {}
        self.rake_assignments: Dict[str, Dict[str, Any]] = {}
        self.stockyard_assignments: Dict[str, Any] = {}

        # Solution
        self.solution: Optional[Dict[str, Any]] = None

    def build_model(self):
        """Build the CP-SAT model with constraints"""
        self._create_variables()
        self._add_precedence_constraints()
        self._add_resource_constraints()
        self._add_compatibility_constraints()
        self._add_travel_time_constraints()
        self._add_capacity_constraints()
        self._define_objective()

    def _create_variables(self):
        """Create decision variables"""
        all_tasks = self.remaining_tasks + self.destroyed_tasks

        # Create task interval variables
        for task in all_tasks:
            task_id = task.id

            # Start time variable
            start_var = self.model.NewIntVar(0, 10000, f"start_{task_id}")

            # Duration: fixed for remaining tasks, recomputed for destroyed tasks
            if task in self.remaining_tasks:
                duration = task.scheduled_end - task.scheduled_start
            else:
                duration = task.loading_time + task.travel_time + task.unloading_time

            # End time variable
            end_var = self.model.NewIntVar(0, 10000, f"end_{task_id}")
            self.model.Add(end_var == start_var + duration)

            # Interval variable
            interval_var = self.model.NewIntervalVar(
                start_var, duration, end_var, f"interval_{task_id}"
            )

            self.task_vars[task_id] = {
                "start": start_var,
                "end": end_var,
                "interval": interval_var,
                "duration": duration,
                "task": task,
            }

            # Rake assignment (for destroyed tasks or those needing reassignment)
            if task in self.destroyed_tasks:
                possible_rakes = self._get_compatible_rakes(task)
                if possible_rakes:
                    rake_var = self.model.NewIntVar(
                        0, len(possible_rakes) - 1, f"rake_{task_id}"
                    )
                    self.rake_assignments[task_id] = {
                        "var": rake_var,
                        "rakes": possible_rakes,
                    }

        # Add new order if present
        if self.new_order:
            self._add_new_order_variables()

    def _add_new_order_variables(self):
        """Add variables and constraints for new order - FIXED"""
        order = self.new_order
        order_id = f"new_order_{order['order_id']}"

        logger.info(f"Creating CP variables for new order {order['order_id']}")

        # Create task for new order - make it MANDATORY, not optional
        start_var = self.model.NewIntVar(0, 10000, f"start_{order_id}")
        duration = order.get("estimated_duration", 24)
        end_var = self.model.NewIntVar(0, 10000, f"end_{order_id}")
        self.model.Add(end_var == start_var + duration)

        # Regular interval variable (NOT optional)
        interval_var = self.model.NewIntervalVar(
            start_var, duration, end_var, f"interval_{order_id}"
        )

        # Find compatible resources
        compatible_rakes = self._find_compatible_rakes_for_order(order)
        
        if not compatible_rakes:
            logger.warning(f"No compatible rakes found for new order product {order.get('product_id')}")
            # Use all rakes as fallback
            compatible_rakes = self.rakes

        if compatible_rakes:
            rake_var = self.model.NewIntVar(
                0, len(compatible_rakes) - 1, f"rake_{order_id}"
            )
            self.rake_assignments[order_id] = {
                "var": rake_var,
                "rakes": compatible_rakes,
            }
            logger.info(f"New order can use {len(compatible_rakes)} compatible rakes")

        self.task_vars[order_id] = {
            "start": start_var,
            "end": end_var,
            "interval": interval_var,
            "duration": duration,
            "task_type": "new_order",
            "order_data": order,
            "is_new_order": True  # Flag to identify new orders
        }

        # Due date constraint if specified
        if "requested_delivery_time" in order:
            due_date = order["requested_delivery_time"]
            self.model.Add(end_var <= due_date)
            logger.info(f"New order must complete by time {due_date}")

    def _add_precedence_constraints(self):
        """Add precedence constraints between related tasks"""
        # Group tasks by rake to maintain sequences
        rake_tasks: Dict[str, List[Dict[str, Any]]] = {}
        for task_var in self.task_vars.values():
            task = task_var.get("task")
            if task and hasattr(task, "rake_id"):
                if task.rake_id not in rake_tasks:
                    rake_tasks[task.rake_id] = []
                rake_tasks[task.rake_id].append(task_var)

        # Add precedence constraints within each rake
        for rake_id, tasks in rake_tasks.items():
            if len(tasks) > 1:
                # Sort by original start time for sequencing
                sorted_tasks = sorted(
                    tasks,
                    key=lambda x: x["task"].scheduled_start
                    if hasattr(x["task"], "scheduled_start")
                    else 0,
                )

                for i in range(len(sorted_tasks) - 1):
                    self.model.Add(
                        sorted_tasks[i]["end"] <= sorted_tasks[i + 1]["start"]
                    )

    def _add_resource_constraints(self):
        """Add resource capacity constraints"""
        # Rake availability constraints
        rake_intervals: Dict[str, List[cp_model.IntervalVar]] = {}
        for task_id, task_var in self.task_vars.items():
            if task_id in self.rake_assignments:
                # Variable resource assignment: would need optional/no-overlap per rake
                # Not fully modeled here (would require more complex alternative-resource encoding)
                pass
            elif hasattr(task_var.get("task", None), "rake_id"):
                rake_id = task_var["task"].rake_id
                if rake_id not in rake_intervals:
                    rake_intervals[rake_id] = []
                rake_intervals[rake_id].append(task_var["interval"])

        # Add no-overlap constraints for each fixed rake
        for rake_id, intervals in rake_intervals.items():
            if len(intervals) > 1:
                self.model.AddNoOverlap(intervals)

        # Stockyard capacity constraints (simplified)
        stockyard_intervals: Dict[str, List[cp_model.IntervalVar]] = {}
        for task_var in self.task_vars.values():
            task = task_var.get("task")
            if task and hasattr(task, "source_stockyard"):
                stockyard_id = task.source_stockyard
                if stockyard_id not in stockyard_intervals:
                    stockyard_intervals[stockyard_id] = []
                stockyard_intervals[stockyard_id].append(task_var["interval"])

        # Limit concurrent operations at each stockyard
        for stockyard_id, intervals in stockyard_intervals.items():
            if len(intervals) > 1:
                stockyard = next(
                    (s for s in self.stockyards if s.id == stockyard_id), None
                )
                if stockyard:
                    max_parallel = max(1, stockyard.capacity // 100)  # Simplified
                    self.model.AddCumulative(intervals, [1] * len(intervals), max_parallel)

    def _add_compatibility_constraints(self):
        """Add product-wagon compatibility constraints"""
        for task_id, task_var in self.task_vars.items():
            # Handle new orders
            if task_var.get("is_new_order"):
                order = task_var.get("order_data")
                if order and task_id in self.rake_assignments:
                    product_id = order.get("product_id")
                    compatible_wagons = self.compatibility.get(product_id, [])
                    
                    if not compatible_wagons:
                        logger.warning(f"No compatibility data for product {product_id}, skipping constraint")
                        continue
                    
                    rake_info = self.rake_assignments[task_id]
                    
                    # Filter compatible rake indices
                    compatible_indices = [
                        i
                        for i, rake in enumerate(rake_info["rakes"])
                        if rake.wagon_type in compatible_wagons
                    ]
                    
                    if compatible_indices:
                        allowed = [(i,) for i in compatible_indices]
                        self.model.AddAllowedAssignments([rake_info["var"]], allowed)
                        logger.info(f"New order: {len(compatible_indices)}/{len(rake_info['rakes'])} rakes are compatible")
                    else:
                        logger.warning(f"No compatible rakes after filtering for new order!")
            else:
                # Handle regular tasks
                task = task_var.get("task")
                if task and task_id in self.rake_assignments:
                    compatible_wagons = self.compatibility.get(task.product, [])
                    rake_info = self.rake_assignments[task_id]

                    # Filter compatible rake indices
                    compatible_indices = [
                        i
                        for i, rake in enumerate(rake_info["rakes"])
                        if rake.wagon_type in compatible_wagons
                    ]

                    if compatible_indices:
                        allowed = [(i,) for i in compatible_indices]
                        self.model.AddAllowedAssignments([rake_info["var"]], allowed)

    def _add_travel_time_constraints(self):
        """Add travel time constraints between consecutive tasks (simplified)"""
        pass

    def _add_capacity_constraints(self):
        """Add capacity constraints for stockyards and wagons (simplified)"""
        pass

    def _define_objective(self):
        """Define the optimization objective with VERY strong new order priority"""
        objective_terms: List[cp_model.LinearExpr] = []

        # NEW ORDER: Extremely high priority for scheduling
        if self.new_order:
            new_order_id = f"new_order_{self.new_order['order_id']}"
            if new_order_id in self.task_vars:
                new_order_var = self.task_vars[new_order_id]

                # NEW: Minimize start time (schedule ASAP)
                objective_terms.append(new_order_var["start"] * 1)

                # Tardiness for new order with high penalty
                due_date = self.new_order.get("requested_delivery_time", 10000)
                new_order_tardiness = self.model.NewIntVar(
                    0, 10000, "new_order_tardiness"
                )
                self.model.AddMaxEquality(
                    new_order_tardiness,
                    [0, new_order_var["end"] - due_date],
                )
                objective_terms.append(new_order_tardiness * 1000)  # Very high penalty

        # Tardiness minimization for existing tasks (lower priority)
        for task_id, task_var in self.task_vars.items():
            if task_var.get("is_new_order"):
                continue  # Skip new order, already handled
                
            task: Optional[TransportationTask] = task_var.get("task")
            if task and hasattr(task, "scheduled_end"):
                end_time = task_var["end"]
                original_end = task.scheduled_end
                tardiness = self.model.NewIntVar(
                    0, 10000, f"tardiness_{task.id}"
                )
                self.model.AddMaxEquality(tardiness, [0, end_time - original_end])

                customer = next(
                    (c for c in self.customers if c.id == task.destination_customer),
                    None,
                )
                priority = customer.priority if customer else 1.0
                objective_terms.append(tardiness * int(priority * 10))

        # Resource change penalties for tasks with flexible rake assignments (low priority)
        for task_id, rake_info in self.rake_assignments.items():
            if task_id.startswith("new_order_"):
                continue  # Skip new order
                
            task_var = self.task_vars[task_id]
            task: Optional[TransportationTask] = task_var.get("task")
            if task and hasattr(task, "rake_id"):
                original_rake_index = self._find_rake_index(
                    task.rake_id, rake_info["rakes"]
                )
                if original_rake_index is not None:
                    rake_change = self.model.NewBoolVar(f"rake_change_{task_id}")
                    self.model.Add(rake_info["var"] != original_rake_index).OnlyEnforceIf(
                        rake_change
                    )
                    self.model.Add(
                        rake_info["var"] == original_rake_index
                    ).OnlyEnforceIf(rake_change.Not())
                    objective_terms.append(rake_change * 100)

        # Minimize total cost
        if objective_terms:
            self.model.Minimize(sum(objective_terms))
            logger.info(f"Objective has {len(objective_terms)} terms")
        else:
            self.model.Minimize(0)

    def _get_compatible_rakes(self, task: TransportationTask) -> List[Rake]:
        """Find rakes compatible with task requirements"""
        compatible_rakes: List[Rake] = []
        for rake in self.rakes:
            if (
                rake.wagon_type in self.compatibility.get(task.product, [])
                and rake.wagon_count >= task.quantity // 100  # Simplified capacity check
            ):
                compatible_rakes.append(rake)
        return compatible_rakes

    def _find_compatible_rakes_for_order(self, order: Dict[str, Any]) -> List[Rake]:
        """Find rakes compatible with new order"""
        product_id = order.get("product_id")
        compatible_wagons = self.compatibility.get(product_id, [])
        
        logger.info(f"Looking for rakes compatible with product {product_id}")
        logger.info(f"Compatible wagon types: {compatible_wagons}")
        
        compatible_rakes: List[Rake] = []

        for rake in self.rakes:
            logger.debug(f"Checking rake {rake.id} with wagon_type {rake.wagon_type}")
            if rake.wagon_type in compatible_wagons:
                compatible_rakes.append(rake)
                logger.debug(f"  ✓ Rake {rake.id} is compatible")

        logger.info(f"Found {len(compatible_rakes)} compatible rakes for new order")
        
        return compatible_rakes

    def _find_compatible_stockyards_for_order(
        self, order: Dict[str, Any]
    ) -> List[Stockyard]:
        """Find stockyards compatible with new order"""
        product_id = order.get("product_id")
        return [s for s in self.stockyards if product_id in s.available_products]

    def _find_rake_index(
        self, rake_id: str, rake_list: List[Rake]
    ) -> Optional[int]:
        """Find index of rake in list"""
        for i, rake in enumerate(rake_list):
            if rake.id == rake_id:
                return i
        return None

    def solve(self, time_limit: int = 30) -> Optional[Dict[str, Any]]:
        """Solve the CP model"""
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = time_limit
        solver.parameters.num_search_workers = 8

        logger.info(f"Starting CP-SAT solver with {len(self.task_vars)} tasks")
        if self.new_order:
            new_order_id = f"new_order_{self.new_order['order_id']}"
            logger.info(f"New order task ID: {new_order_id}")
            logger.info(f"New order in task_vars: {new_order_id in self.task_vars}")

        status = solver.Solve(self.model)

        logger.info(f"CP-SAT solver status: {solver.StatusName(status)}")
        
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            solution = self._extract_solution(solver)
            
            # Verify new order is in solution
            if self.new_order:
                new_order_id = f"new_order_{self.new_order['order_id']}"
                new_order_in_solution = any(
                    task.get('task_id') == new_order_id 
                    for task in solution.get('tasks', [])
                )
                logger.info(f"New order in CP solution: {new_order_in_solution}")
                
                if not new_order_in_solution:
                    logger.error("CRITICAL: New order NOT in CP solution despite being in model!")
                    
            return solution
        else:
            logger.warning(f"CP solver failed with status: {solver.StatusName(status)}")
            return None

    def _extract_solution(self, solver) -> Dict[str, Any]:
        """Extract solution from solver - MUST include all tasks"""
        solution: Dict[str, Any] = {
            "tasks": [],
            "objective_value": solver.ObjectiveValue(),
            "status": "FEASIBLE",
        }

        logger.info(f"Extracting solution for {len(self.task_vars)} tasks")

        for task_id, task_var in self.task_vars.items():
            # Get values from solver
            start_time = solver.Value(task_var["start"])
            end_time = solver.Value(task_var["end"])
            
            task_solution = {
                "task_id": task_id,
                "start_time": start_time,
                "end_time": end_time,
                "duration": task_var["duration"],
            }

            # Add resource assignments
            if task_id in self.rake_assignments:
                rake_info = self.rake_assignments[task_id]
                rake_index = solver.Value(rake_info["var"])
                assigned_rake = rake_info["rakes"][rake_index]
                task_solution["rake_id"] = assigned_rake.id
                task_solution["wagon_type"] = assigned_rake.wagon_type

            solution["tasks"].append(task_solution)
            
            if task_id.startswith("new_order_"):
                logger.info(f"NEW ORDER EXTRACTED: {task_id} at time {start_time}-{end_time}")

        logger.info(f"Extracted {len(solution['tasks'])} tasks from CP solution")
        self.solution = solution
        return solution