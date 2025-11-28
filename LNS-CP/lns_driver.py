# """Main LNS driver and coordination logic"""
# import logging
# import random
# import math
# import time
# from typing import Dict, List, Any, Optional, Tuple

# from destroy_ops import DestroyOperators
# from repair_cp import CPRepairModel
# from schedule_utils import ScheduleUtils, ScheduleScore
# from data_loader import DataLoader, TransportationTask
# from config import LNS_CONFIG

# logger = logging.getLogger(__name__)


# class LNSDriver:
#     """Main LNS driver coordinating destroy and repair operations"""

#     def __init__(self, data: Dict[str, Any]):
#         self.data = data
#         self.baseline_schedule = data["baseline_schedule"]
#         self.schedule_utils = ScheduleUtils(
#             data["baseline_schedule"], data["customers"]
#         )

#         self.current_schedule: List[TransportationTask] = self.baseline_schedule.copy()
#         self.best_schedule: List[TransportationTask] = self.baseline_schedule.copy()
#         self.best_score: ScheduleScore = self.schedule_utils.calculate_schedule_score(
#             self.baseline_schedule, self.baseline_schedule
#         )
#         self.iteration = 0
#         self.no_improvement_count = 0

#         self.config = LNS_CONFIG
#         self.temperature = self.config["temperature"]

#     def run_lns(self, new_order: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
#         start_time = time.time()
#         logger.info(f"Starting LNS with {len(self.baseline_schedule)} baseline tasks")

#         if new_order:
#             logger.info(f"Inserting new order: {new_order.get('order_id')}")

#         while not self._should_stop(start_time):
#             self.iteration += 1

#             destroyed_schedule, destroyed_tasks = self._destroy_phase(new_order)

#             repaired_schedule = self._repair_phase(
#                 destroyed_schedule, destroyed_tasks, new_order
#             )
#             if not repaired_schedule:
#                 logger.warning("Repair phase failed, skipping iteration")
#                 continue

#             current_score = self.schedule_utils.calculate_schedule_score(
#                 repaired_schedule, self.baseline_schedule
#             )

#             if self._accept_solution(current_score.total):
#                 self.current_schedule = repaired_schedule
#                 logger.info(
#                     f"Iteration {self.iteration}: Accepted solution with score {current_score.total:.2f}"
#                 )

#                 if current_score.total < self.best_score.total:
#                     self.best_schedule = repaired_schedule
#                     self.best_score = current_score
#                     self.no_improvement_count = 0
#                     logger.info(f"New best solution: {current_score.total:.2f}")
#                 else:
#                     self.no_improvement_count += 1
#             else:
#                 self.no_improvement_count += 1

#             self.temperature *= self.config["cooling_rate"]
#             self._update_destruction_rate()

#         logger.info(f"LNS completed after {self.iteration} iterations")
#         return self._prepare_final_solution(new_order)

#     def _destroy_phase(
#         self, new_order: Optional[Dict[str, Any]]
#     ) -> Tuple[List[TransportationTask], List[TransportationTask]]:
#         destroy_ops = DestroyOperators(self.current_schedule)
#         destruction_rate = self._get_current_destruction_rate()

#         if new_order and random.random() < 0.6:
#             return destroy_ops.proximity_destroy(new_order, destruction_rate)
#         elif random.random() < 0.3:
#             return destroy_ops.time_based_destroy(destruction_rate, (0, 168))
#         elif random.random() < 0.2:
#             return destroy_ops.critical_path_destroy(destruction_rate)
#         else:
#             return destroy_ops.random_destroy(destruction_rate)

#     def _repair_phase(
#         self,
#         partial_schedule: List[TransportationTask],
#         destroyed_tasks: List[TransportationTask],
#         new_order: Optional[Dict[str, Any]],
#     ) -> Optional[List[TransportationTask]]:
#         try:
#             repair_model = CPRepairModel(
#                 self.data, partial_schedule, destroyed_tasks, new_order
#             )
#             repair_model.build_model()
#             solution = repair_model.solve(
#                 time_limit=self.config["cp_time_limit_seconds"]
#             )

#             if solution:
#                 return self._reconstruct_schedule(
#                     partial_schedule, destroyed_tasks, solution, new_order
#                 )
#             return None

#         except Exception as e:
#             logger.error(f"Repair phase failed: {e}")
#             return None

#     def _reconstruct_schedule(
#         self,
#         partial_schedule: List[TransportationTask],
#         destroyed_tasks: List[TransportationTask],
#         solution: Dict[str, Any],
#         new_order: Optional[Dict[str, Any]],
#     ) -> List[TransportationTask]:
#         reconstructed_schedule = partial_schedule.copy()
#         processed_new_order = False
#         processed_task_ids = set()

#         for task_sol in solution["tasks"]:
#             task_id = task_sol["task_id"]

#             if task_id.startswith("new_order_"):
#                 if new_order and not processed_new_order and task_id == f"new_order_{new_order['order_id']}":
#                     new_task = self._create_task_from_new_order(new_order, task_sol)
#                     reconstructed_schedule.append(new_task)
#                     processed_new_order = True
#                     processed_task_ids.add(new_task.id)
#                     logger.info(f"Successfully added new order: {new_order['order_id']}")
#             else:
#                 original_task = next((t for t in destroyed_tasks if t.id == task_id), None)
#                 if original_task and task_id not in processed_task_ids:
#                     updated_task = TransportationTask(
#                         id=original_task.id,
#                         product=original_task.product,
#                         quantity=original_task.quantity,
#                         source_stockyard=original_task.source_stockyard,
#                         destination_customer=original_task.destination_customer,
#                         wagon_type=task_sol.get("wagon_type", original_task.wagon_type),
#                         rake_id=task_sol.get("rake_id", original_task.rake_id),
#                         scheduled_start=task_sol["start_time"],
#                         scheduled_end=task_sol["end_time"],
#                         travel_time=original_task.travel_time,
#                         loading_time=original_task.loading_time,
#                         unloading_time=original_task.unloading_time,
#                     )
#                     reconstructed_schedule.append(updated_task)
#                     processed_task_ids.add(task_id)

#         logger.info(
#             f"Reconstructed schedule: {len(reconstructed_schedule)} tasks, new order: {processed_new_order}"
#         )
#         return reconstructed_schedule

#     def _prepare_final_solution(self, new_order: Optional[Dict[str, Any]]) -> Dict[str, Any]:
#         disruption_metrics = self.schedule_utils.calculate_disruption_metrics(
#             self.best_schedule, self.baseline_schedule
#         )

#         new_order_scheduled = False
#         if new_order:
#             new_order_id = f"new_order_{new_order['order_id']}"
#             new_order_scheduled = any(task.id == new_order_id for task in self.best_schedule)

#         return {
#             "new_schedule": self._serialize_schedule(self.best_schedule),
#             "changed_tasks": disruption_metrics["changed_tasks"],
#             "disruption_score": disruption_metrics["disruption_score"],
#             "is_feasible": True,
#             "reason_if_infeasible": "",
#             "new_order_scheduled": new_order_scheduled,
#             "optimization_stats": {
#                 "iterations": self.iteration,
#                 "final_score": self.best_score.total,
#                 "tardiness_cost": self.best_score.tardiness_cost,
#                 "disruption_cost": self.best_score.disruption_cost,
#             },
#         }

#     def _create_task_from_new_order(
#         self, new_order: Dict[str, Any], task_sol: Dict[str, Any]
#     ) -> TransportationTask:
#         source_stockyard = new_order.get("source_stockyard")
#         if not source_stockyard:
#             compatible_stockyards = [
#                 s for s in self.data["stockyards"]
#                 if new_order["product_id"] in s.available_products
#             ]
#             source_stockyard = (
#                 compatible_stockyards[0].id if compatible_stockyards else "UNKNOWN"
#             )

#         return TransportationTask(
#             id=f"new_order_{new_order['order_id']}",
#             product=new_order["product_id"],
#             quantity=new_order["quantity"],
#             source_stockyard=source_stockyard,
#             destination_customer=new_order["customer_id"],
#             wagon_type=task_sol.get("wagon_type", "default"),
#             rake_id=task_sol.get("rake_id", "new_rake"),
#             scheduled_start=task_sol["start_time"],
#             scheduled_end=task_sol["end_time"],
#             travel_time=new_order.get("estimated_travel_time", 8),
#             loading_time=new_order.get("loading_time", 4),
#             unloading_time=new_order.get("unloading_time", 4),
#         )

#     def _should_force_accept_for_new_order(self, new_schedule: List[TransportationTask], 
#                                         new_order: Optional[Dict[str, Any]]) -> bool:
#         """Force accept solutions that successfully schedule new orders"""
#         if not new_order:
#             return False
            
#         new_order_id = f"new_order_{new_order['order_id']}"
#         has_new_order = any(task.id == new_order_id for task in new_schedule)
        
#         # Check if current best doesn't have the new order but this solution does
#         best_has_order = any(task.id == new_order_id for task in self.best_schedule)
        
#         return has_new_order and not best_has_order

#     def _accept_solution(self, new_score: float, new_schedule: List[TransportationTask] = None) -> bool:
#         current_score = self.schedule_utils.calculate_schedule_score(
#             self.current_schedule, self.baseline_schedule
#         )
#         if new_schedule and self._should_force_accept_for_new_order(new_schedule, self.current_new_order):
#             return True
            
#         if new_score < current_score.total:
#             return True
            
#         probability = math.exp(-(new_score - current_score.total) / max(self.temperature, 1e-5))
#         return random.random() < probability

#     def _should_stop(self, start_time: float) -> bool:
#         time_elapsed = time.time() - start_time
#         if time_elapsed > self.config["time_limit_seconds"]:
#             logger.info("Time limit reached")
#             return True
#         if self.iteration >= self.config["max_iterations"]:
#             logger.info("Max iterations reached")
#             return True
#         if self.no_improvement_count >= self.config["max_no_improvement"]:
#             logger.info("Max no-improvement reached")
#             return True
#         return False

#     def _get_current_destruction_rate(self) -> float:
#         base_rate = self.config["initial_destruction_rate"]
#         if self.no_improvement_count > 10:
#             base_rate = min(self.config["max_destruction_rate"], base_rate * 1.2)
#         return base_rate

#     def _update_destruction_rate(self):
#         pass

#     def _serialize_schedule(
#         self, schedule: List[TransportationTask]
#     ) -> List[Dict[str, Any]]:
#         return [
#             {
#                 "task_id": task.id,
#                 "product": task.product,
#                 "quantity": task.quantity,
#                 "source_stockyard": task.source_stockyard,
#                 "destination_customer": task.destination_customer,
#                 "wagon_type": task.wagon_type,
#                 "rake_id": task.rake_id,
#                 "start_time": task.scheduled_start,
#                 "end_time": task.scheduled_end,
#                 "travel_time": task.travel_time,
#                 "loading_time": task.loading_time,
#                 "unloading_time": task.unloading_time,
#             }
#             for task in schedule
#         ]



































"""Main LNS driver and coordination logic - COMPLETELY FIXED VERSION"""
import logging
import random
import math
import time
from typing import Dict, List, Any, Optional, Tuple

from destroy_ops import DestroyOperators
from repair_cp import CPRepairModel
from schedule_utils import ScheduleUtils, ScheduleScore
from data_loader import DataLoader, TransportationTask
from config import LNS_CONFIG

logger = logging.getLogger(__name__)


class LNSDriver:
    """Main LNS driver coordinating destroy and repair operations"""

    def __init__(self, data: Dict[str, Any]):
        self.data = data
        self.baseline_schedule = data["baseline_schedule"]
        self.schedule_utils = ScheduleUtils(
            data["baseline_schedule"], data["customers"]
        )

        # LNS state
        self.current_schedule: List[TransportationTask] = self.baseline_schedule.copy()
        self.best_schedule: List[TransportationTask] = self.baseline_schedule.copy()
        self.best_score: ScheduleScore = self.schedule_utils.calculate_schedule_score(
            self.baseline_schedule, self.baseline_schedule
        )
        self.iteration = 0
        self.no_improvement_count = 0

        # LNS parameters
        self.config = LNS_CONFIG
        self.temperature = self.config["temperature"]

    def run_lns(self, new_order: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Run the complete LNS algorithm with new order handling"""
        start_time = time.time()
        self.current_new_order = new_order  # Store for use in acceptance criteria

        logger.info(f"Starting LNS with {len(self.baseline_schedule)} baseline tasks")
        logger.info(f"Initial best score: {self.best_score.total:.2f}")
        if new_order:
            logger.info(f"Inserting new order: {new_order.get('order_id')}")

        while not self._should_stop(start_time):
            self.iteration += 1

            # Destroy phase
            destroyed_schedule, destroyed_tasks = self._destroy_phase(new_order)

            # Repair phase
            repaired_schedule = self._repair_phase(
                destroyed_schedule, destroyed_tasks, new_order
            )

            if not repaired_schedule:
                logger.warning("Repair phase failed, skipping iteration")
                self.no_improvement_count += 1
                continue

            # Evaluate solution
            current_score = self.schedule_utils.calculate_schedule_score(
                repaired_schedule, self.baseline_schedule
            )

            # Check if this solution includes the new order
            new_order_in_solution = False
            if new_order:
                new_order_id = f"new_order_{new_order['order_id']}"
                new_order_in_solution = any(task.id == new_order_id for task in repaired_schedule)
                logger.info(f"Iteration {self.iteration}: Score={current_score.total:.2f}, "
                           f"New order in solution: {new_order_in_solution}")

            # Check if we should force accept this solution because it has the new order
            force_accept = self._should_force_accept_for_new_order(repaired_schedule, new_order)
            
            # Acceptance decision
            accepted = force_accept or self._accept_solution(current_score.total, repaired_schedule)
            
            if accepted:
                self.current_schedule = repaired_schedule
                improvement_type = "FORCED" if force_accept else "SCORE"
                logger.info(f"Iteration {self.iteration}: Accepted solution ({improvement_type}) "
                           f"with score {current_score.total:.2f}")

                # Update best solution if this is better or if it has the new order when previous best doesn't
                should_update_best = False
                if force_accept:
                    should_update_best = True
                    logger.info(f"Force accepting solution with new order: {new_order['order_id']}")
                elif current_score.total < self.best_score.total:
                    should_update_best = True
                
                if should_update_best:
                    self.best_schedule = repaired_schedule.copy()
                    self.best_score = current_score
                    self.no_improvement_count = 0
                    
                    if new_order:
                        new_order_id = f"new_order_{new_order['order_id']}"
                        has_new_order = any(task.id == new_order_id for task in self.best_schedule)
                        logger.info(f" New BEST solution: {current_score.total:.2f}, "
                                  f"New order in best: {has_new_order}")
                else:
                    self.no_improvement_count += 1
            else:
                self.no_improvement_count += 1

            # Update temperature for simulated annealing
            self.temperature *= self.config["cooling_rate"]

        logger.info(f"LNS completed after {self.iteration} iterations")
        logger.info(f"Final best score: {self.best_score.total:.2f}")
        
        # Final verification and logging
        if new_order:
            new_order_id = f"new_order_{new_order['order_id']}"
            final_has_order = any(task.id == new_order_id for task in self.best_schedule)
            logger.info(f"Final best schedule has new order: {final_has_order}")
            logger.info(f"Best schedule length: {len(self.best_schedule)}")
            
            # If we still don't have the new order, try one last time with a focused search
            if not final_has_order and self.iteration < self.config["max_iterations"]:
                logger.info("New order not scheduled, attempting focused search...")
                return self._retry_with_focused_search(new_order, start_time)
        
        return self._prepare_final_solution(new_order)

    def _destroy_phase(
        self, new_order: Optional[Dict[str, Any]]
    ) -> Tuple[List[TransportationTask], List[TransportationTask]]:
        """Execute destroy phase with adaptive operator selection"""
        destroy_ops = DestroyOperators(self.current_schedule)
        destruction_rate = self._get_current_destruction_rate()

        # Choose destroy operator based on context
        if new_order and random.random() < 0.6:
            # Prefer proximity destroy when inserting new orders
            return destroy_ops.proximity_destroy(new_order, destruction_rate)
        elif random.random() < 0.3:
            return destroy_ops.time_based_destroy(
                destruction_rate, (0, 168)
            )  # One week window
        elif random.random() < 0.2:
            return destroy_ops.critical_path_destroy(destruction_rate)
        else:
            return destroy_ops.random_destroy(destruction_rate)

    def _repair_phase(
        self,
        partial_schedule: List[TransportationTask],
        destroyed_tasks: List[TransportationTask],
        new_order: Optional[Dict[str, Any]],
    ) -> Optional[List[TransportationTask]]:
        """Execute repair phase using CP-SAT"""
        try:
            repair_model = CPRepairModel(
                self.data, partial_schedule, destroyed_tasks, new_order
            )
            repair_model.build_model()
            solution = repair_model.solve(
                time_limit=self.config["cp_time_limit_seconds"]
            )

            if solution:
                return self._reconstruct_schedule(
                    partial_schedule, destroyed_tasks, solution, new_order
                )
            else:
                return None

        except Exception as e:
            logger.error(f"Repair phase failed: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return None

    def _reconstruct_schedule(
        self,
        partial_schedule: List[TransportationTask],
        destroyed_tasks: List[TransportationTask],
        solution: Dict[str, Any],
        new_order: Optional[Dict[str, Any]],
    ) -> List[TransportationTask]:
        """Reconstruct complete schedule from CP solution - FIXED to prevent duplicates"""
        reconstructed_schedule = partial_schedule.copy()
        
        # Track which task IDs we've already added to prevent duplicates
        existing_task_ids = {task.id for task in reconstructed_schedule}
        
        # First, rebuild destroyed tasks with new timings
        destroyed_task_ids = {task.id for task in destroyed_tasks}

        for task_sol in solution["tasks"]:
            task_id = task_sol["task_id"]
            
            # Skip if we've already added this task
            if task_id in existing_task_ids:
                continue

            if task_id.startswith("new_order_"):
                # Handle new order
                if new_order and task_id == f"new_order_{new_order['order_id']}":
                    new_task = self._create_task_from_new_order(new_order, task_sol)
                    reconstructed_schedule.append(new_task)
                    existing_task_ids.add(task_id)
                    logger.info(
                        f"Successfully added new order to schedule: {new_order['order_id']} at time {task_sol['start_time']}"
                    )
            else:
                # Find original destroyed task
                original_task = next(
                    (t for t in destroyed_tasks if t.id == task_id), None
                )
                if original_task:
                    # Update task with new schedule
                    updated_task = TransportationTask(
                        id=original_task.id,
                        product=original_task.product,
                        quantity=original_task.quantity,
                        source_stockyard=original_task.source_stockyard,
                        destination_customer=original_task.destination_customer,
                        wagon_type=task_sol.get(
                            "wagon_type", original_task.wagon_type
                        ),
                        rake_id=task_sol.get("rake_id", original_task.rake_id),
                        scheduled_start=task_sol["start_time"],
                        scheduled_end=task_sol["end_time"],
                        travel_time=original_task.travel_time,
                        loading_time=original_task.loading_time,
                        unloading_time=original_task.unloading_time,
                    )
                    reconstructed_schedule.append(updated_task)
                    existing_task_ids.add(task_id)

        # Log what was reconstructed
        new_order_count = sum(
            1
            for task in reconstructed_schedule
            if str(task.id).startswith("new_order_")
        )
        logger.info(
            f"Reconstructed schedule: {len(reconstructed_schedule)} tasks, {new_order_count} new orders"
        )

        return reconstructed_schedule

    def _create_task_from_new_order(
        self, new_order: Dict[str, Any], task_sol: Dict[str, Any]
    ) -> TransportationTask:
        """Create TransportationTask from new order data with proper resource assignment"""
        # Determine source stockyard - use compatible one
        source_stockyard = new_order.get("source_stockyard")
        if not source_stockyard:
            compatible_stockyards = [
                s
                for s in self.data["stockyards"]
                if new_order["product_id"] in s.available_products
            ]
            source_stockyard = (
                compatible_stockyards[0].id if compatible_stockyards else "UNKNOWN"
            )

        return TransportationTask(
            id=f"new_order_{new_order['order_id']}",
            product=new_order["product_id"],
            quantity=new_order["quantity"],
            source_stockyard=source_stockyard,
            destination_customer=new_order["customer_id"],
            wagon_type=task_sol.get("wagon_type", "default"),
            rake_id=task_sol.get("rake_id", "new_rake"),
            scheduled_start=task_sol["start_time"],
            scheduled_end=task_sol["end_time"],
            travel_time=new_order.get("estimated_travel_time", 8),
            loading_time=new_order.get("loading_time", 4),
            unloading_time=new_order.get("unloading_time", 4),
        )

    def _should_force_accept_for_new_order(
        self, new_schedule: List[TransportationTask], new_order: Optional[Dict[str, Any]]
    ) -> bool:
        """
        Determine if we should force accept a solution because it successfully schedules a new order
        that wasn't in the previous best solution.
        """
        if not new_order:
            return False
            
        new_order_id = f"new_order_{new_order['order_id']}"
        
        # Check if the new schedule contains the new order
        has_new_order = any(task.id == new_order_id for task in new_schedule)
        
        # Check if the current best schedule has the new order
        best_has_order = any(task.id == new_order_id for task in self.best_schedule)
        
        # Force accept if this solution has the new order and the best doesn't
        return has_new_order and not best_has_order
        
    def _accept_solution(self, new_score: float, new_schedule: List[TransportationTask] = None) -> bool:
        """
        Determine whether to accept a new solution based on simulated annealing.
        If new_schedule is provided, also check if we should force accept due to new order scheduling.
        """
        # First check if we should force accept because of new order scheduling
        if new_schedule and hasattr(self, 'current_new_order'):
            if self._should_force_accept_for_new_order(new_schedule, self.current_new_order):
                logger.info("Force accepting solution with new order")
                return True
        
        # Fall back to simulated annealing
        current_score = self.schedule_utils.calculate_schedule_score(
            self.current_schedule, self.baseline_schedule
        ).total

        # For negative scores: more negative = better
        # So accept if new_score < current_score (more negative)
        if new_score < current_score:
            return True

        # Simulated annealing acceptance for worse solutions
        score_delta = new_score - current_score  # Positive if worse (less negative)
        probability = math.exp(-score_delta / max(self.temperature, 1e-5))
        
        accept = random.random() < probability
        if accept:
            logger.info(f"Accepting worse solution via simulated annealing (prob={probability:.3f})")
        
        return accept

    def _should_stop(self, start_time: float) -> bool:
        """Check stopping conditions"""
        time_elapsed = time.time() - start_time

        if time_elapsed > self.config["time_limit_seconds"]:
            logger.info("Time limit reached")
            return True

        if self.iteration >= self.config["max_iterations"]:
            logger.info("Max iterations reached")
            return True

        if self.no_improvement_count >= self.config["max_no_improvement"]:
            logger.info("Max no-improvement iterations reached")
            return True

        return False

    def _get_current_destruction_rate(self) -> float:
        """Get adaptive destruction rate"""
        base_rate = self.config["initial_destruction_rate"]

        # Increase destruction rate if stuck
        if self.no_improvement_count > 10:
            base_rate = min(self.config["max_destruction_rate"], base_rate * 1.2)

        return base_rate

    def _retry_with_focused_search(self, new_order: Dict[str, Any], start_time: float) -> Dict[str, Any]:
        """
        Perform a focused search specifically for the new order when the main LNS fails to schedule it.
        This uses a more aggressive approach with higher destruction rates and focuses on the new order.
        """
        logger.info(f"Starting focused search for new order: {new_order['order_id']}")
        
        # Save the original configuration
        original_config = {
            'initial_destruction_rate': self.config['initial_destruction_rate'],
            'max_destruction_rate': self.config['max_destruction_rate'],
            'max_iterations': self.config['max_iterations'],
            'max_no_improvement': self.config['max_no_improvement'],
            'temperature': self.temperature
        }
        
        try:
            # Update configuration for focused search
            self.config['initial_destruction_rate'] = 0.5  # Start with higher destruction
            self.config['max_destruction_rate'] = 0.8      # Allow very aggressive destruction
            self.config['max_iterations'] = min(50, self.config['max_iterations'])  # Limit iterations
            self.config['max_no_improvement'] = 10          # Stop if no improvement after 10 iterations
            self.temperature = 50.0  # Higher temperature for more exploration
            
            # Reset iteration counters but keep track of total iterations
            original_iteration = self.iteration
            self.iteration = 0
            self.no_improvement_count = 0
            
            # Run a modified LNS that focuses on the new order
            while not self._should_stop(start_time):
                self.iteration += 1
                
                # Use a more aggressive destroy phase focused on the new order
                destroyed_schedule, destroyed_tasks = self._focused_destroy_phase(new_order)
                
                # Repair phase remains the same
                repaired_schedule = self._repair_phase(
                    destroyed_schedule, destroyed_tasks, new_order
                )
                
                if not repaired_schedule:
                    logger.warning("Focused repair phase failed, skipping iteration")
                    self.no_improvement_count += 1
                    continue
                
                # Check if this solution includes the new order
                new_order_id = f"new_order_{new_order['order_id']}"
                has_new_order = any(task.id == new_order_id for task in repaired_schedule)
                
                # Always accept solutions that include the new order
                if has_new_order:
                    self.current_schedule = repaired_schedule
                    self.best_schedule = repaired_schedule.copy()
                    self.best_score = self.schedule_utils.calculate_schedule_score(
                        repaired_schedule, self.baseline_schedule
                    )
                    self.no_improvement_count = 0
                    logger.info(f"✓ Found solution with new order in focused search!")
                    break
                
                # Otherwise, use normal acceptance criteria
                current_score = self.schedule_utils.calculate_schedule_score(
                    repaired_schedule, self.baseline_schedule
                )
                
                if self._accept_solution(current_score.total, repaired_schedule):
                    self.current_schedule = repaired_schedule
                    
                    if current_score.total < self.best_score.total:
                        self.best_schedule = repaired_schedule.copy()
                        self.best_score = current_score
                        self.no_improvement_count = 0
                    else:
                        self.no_improvement_count += 1
                else:
                    self.no_improvement_count += 1
                
                # Update temperature
                self.temperature *= self.config["cooling_rate"]
            
            # Check if we successfully scheduled the new order
            new_order_id = f"new_order_{new_order['order_id']}"
            final_has_order = any(task.id == new_order_id for task in self.best_schedule)
            
            if final_has_order:
                logger.info("✓ Successfully scheduled new order in focused search!")
            else:
                logger.warning("✗ Failed to schedule new order even with focused search")
            
            return self._prepare_final_solution(new_order)
            
        finally:
            # Restore original configuration
            for key, value in original_config.items():
                if key in self.config:
                    self.config[key] = value
                else:
                    setattr(self, key, value)
            
            # Restore the original iteration counter but add the focused search iterations
            self.iteration = original_iteration + self.iteration
    
    def _focused_destroy_phase(
        self, new_order: Dict[str, Any]
    ) -> Tuple[List[TransportationTask], List[TransportationTask]]:
        """
        A more aggressive destroy phase focused on making room for the new order.
        This will prioritize destroying tasks that might be in the way of scheduling the new order.
        """
        destroy_ops = DestroyOperators(self.current_schedule)
        
        # Use a higher destruction rate for focused search
        destruction_rate = min(
            self.config["max_destruction_rate"],
            self._get_current_destruction_rate() * 1.5  # More aggressive
        )
        
        # Choose destroy operator - heavily favor proximity destroy
        if random.random() < 0.8:  # 80% chance to use proximity destroy
            return destroy_ops.proximity_destroy(new_order, destruction_rate)
        elif random.random() < 0.5:  # 10% chance for time-based
            return destroy_ops.time_based_destroy(destruction_rate, (0, 168))
        else:  # 10% chance for random
            return destroy_ops.random_destroy(destruction_rate)
    
    def _update_destruction_rate(self):
        """Update destruction rate adaptively"""
        # Placeholder for more sophisticated adaptive logic
        pass

    def _prepare_final_solution(
        self, new_order: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Prepare the final solution for API response"""
        disruption_metrics = self.schedule_utils.calculate_disruption_metrics(
            self.best_schedule, self.baseline_schedule
        )

        # Check if new order was scheduled
        new_order_scheduled = False
        new_order_details = None
        
        if new_order:
            new_order_id = f"new_order_{new_order['order_id']}"
            
            # Check in best_schedule
            for task in self.best_schedule:
                if task.id == new_order_id:
                    new_order_scheduled = True
                    new_order_details = {
                        "task_id": task.id,
                        "start_time": task.scheduled_start,
                        "end_time": task.scheduled_end,
                        "rake_id": task.rake_id,
                        "wagon_type": task.wagon_type
                    }
                    logger.info(f"✓✓✓ New order {new_order['order_id']} FOUND in best schedule!")
                    logger.info(f"    Scheduled: {task.scheduled_start} to {task.scheduled_end}")
                    break
            
            if not new_order_scheduled:
                logger.error(f"✗✗✗ New order {new_order['order_id']} NOT FOUND in best schedule!")
                logger.error(f"    Best schedule has {len(self.best_schedule)} tasks")
                logger.error(f"    Task IDs: {[t.id for t in self.best_schedule]}")

        return {
            "new_schedule": self._serialize_schedule(self.best_schedule),
            "changed_tasks": disruption_metrics["changed_tasks"],
            "disruption_score": disruption_metrics["disruption_score"],
            "is_feasible": True,
            "reason_if_infeasible": "",
            "new_order_scheduled": new_order_scheduled,
            "new_order_details": new_order_details,
            "optimization_stats": {
                "iterations": self.iteration,
                "final_score": self.best_score.total,
                "tardiness_cost": self.best_score.tardiness_cost,
                "disruption_cost": self.best_score.disruption_cost,
            },
        }

    def _serialize_schedule(
        self, schedule: List[TransportationTask]
    ) -> List[Dict[str, Any]]:
        """Convert schedule to serializable format"""
        return [
            {
                "task_id": task.id,
                "product": task.product,
                "quantity": task.quantity,
                "source_stockyard": task.source_stockyard,
                "destination_customer": task.destination_customer,
                "wagon_type": task.wagon_type,
                "rake_id": task.rake_id,
                "start_time": task.scheduled_start,
                "end_time": task.scheduled_end,
                "travel_time": task.travel_time,
                "loading_time": task.loading_time,
                "unloading_time": task.unloading_time,
            }
            for task in schedule
        ]