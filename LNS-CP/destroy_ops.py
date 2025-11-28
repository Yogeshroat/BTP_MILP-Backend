"""Destroy operators for LNS neighborhood selection"""
import random
import logging
from typing import List, Set, Dict, Any, Tuple, Optional
from data_loader import TransportationTask

logger = logging.getLogger(__name__)

class DestroyOperators:
    """Various destroy operators for LNS"""
    
    def __init__(self, schedule: List[TransportationTask]):
        self.schedule = schedule
        
    def random_destroy(self, destruction_rate: float) -> Tuple[List[TransportationTask], List[TransportationTask]]:
        """Randomly remove tasks from schedule"""
        num_to_remove = max(1, int(len(self.schedule) * destruction_rate))
        tasks_to_remove = random.sample(self.schedule, num_to_remove)
        
        remaining_tasks = [task for task in self.schedule if task not in tasks_to_remove]
        logger.info(f"Random destroy: removed {len(tasks_to_remove)} tasks")
        
        return remaining_tasks, tasks_to_remove
    
    def time_based_destroy(self, 
                          destruction_rate: float,
                          focus_time_window: Tuple[int, int]) -> Tuple[List[TransportationTask], List[TransportationTask]]:
        """Remove tasks in a specific time window"""
        start_time, end_time = focus_time_window
        
        # Find tasks in the time window
        tasks_in_window = [
            task for task in self.schedule
            if (task.scheduled_start >= start_time and task.scheduled_start <= end_time) or
               (task.scheduled_end >= start_time and task.scheduled_end <= end_time)
        ]
        
        num_to_remove = max(1, int(len(tasks_in_window) * destruction_rate))
        if not tasks_in_window:
            return self.random_destroy(destruction_rate)
            
        tasks_to_remove = random.sample(tasks_in_window, min(num_to_remove, len(tasks_in_window)))
        
        remaining_tasks = [task for task in self.schedule if task not in tasks_to_remove]
        logger.info(f"Time-based destroy: removed {len(tasks_to_remove)} tasks from time window")
        
        return remaining_tasks, tasks_to_remove
    
    def resource_based_destroy(self, 
                             destruction_rate: float,
                             resource_type: str,  # 'rake', 'stockyard', 'customer'
                             resource_id: str) -> Tuple[List[TransportationTask], List[TransportationTask]]:
        """Remove tasks associated with specific resources"""
        if resource_type == 'rake':
            tasks_on_resource = [task for task in self.schedule if task.rake_id == resource_id]
        elif resource_type == 'stockyard':
            tasks_on_resource = [task for task in self.schedule if task.source_stockyard == resource_id]
        elif resource_type == 'customer':
            tasks_on_resource = [task for task in self.schedule if task.destination_customer == resource_id]
        else:
            tasks_on_resource = []
            
        num_to_remove = max(1, int(len(tasks_on_resource) * destruction_rate))
        if not tasks_on_resource:
            return self.random_destroy(destruction_rate)
            
        tasks_to_remove = random.sample(tasks_on_resource, min(num_to_remove, len(tasks_on_resource)))
        
        remaining_tasks = [task for task in self.schedule if task not in tasks_to_remove]
        logger.info(f"Resource-based destroy: removed {len(tasks_to_remove)} tasks for {resource_type} {resource_id}")
        
        return remaining_tasks, tasks_to_remove
    
    def critical_path_destroy(self, destruction_rate: float) -> Tuple[List[TransportationTask], List[TransportationTask]]:
        """Remove tasks that are on critical paths (high priority/long chains)"""
        # Simplified critical path identification
        # In practice, this would use more sophisticated critical path analysis
        
        # Prioritize tasks with high customer priority or long durations
        weighted_tasks = []
        for task in self.schedule:
            weight = (task.quantity * 0.1 +  # Larger quantities more critical
                     (task.travel_time + task.loading_time) * 0.5 +  # Longer tasks
                     random.random() * 0.4)  # Some randomness
            weighted_tasks.append((weight, task))
            
        # Sort by criticality weight
        weighted_tasks.sort(reverse=True, key=lambda x: x[0])
        
        num_to_remove = max(1, int(len(self.schedule) * destruction_rate))
        tasks_to_remove = [task for _, task in weighted_tasks[:num_to_remove]]
        
        remaining_tasks = [task for task in self.schedule if task not in tasks_to_remove]
        logger.info(f"Critical path destroy: removed {len(tasks_to_remove)} critical tasks")
        
        return remaining_tasks, tasks_to_remove
    
    def proximity_destroy(self, 
                         new_order: Optional[Dict[str, Any]],
                         destruction_rate: float,
                         proximity_hours: int = 24) -> Tuple[List[TransportationTask], List[TransportationTask]]:
        """Remove tasks near the new order's time window"""
        if new_order is None or not new_order.get('requested_delivery_time'):
            return self.random_destroy(destruction_rate)
            
        new_order_time = new_order['requested_delivery_time']
        time_window_start = new_order_time - proximity_hours
        time_window_end = new_order_time + proximity_hours
        
        # Find tasks near the new order time
        nearby_tasks = [
            task for task in self.schedule
            if (task.scheduled_start >= time_window_start and task.scheduled_start <= time_window_end) or
               (task.scheduled_end >= time_window_start and task.scheduled_end <= time_window_end)
        ]
        
        if not nearby_tasks:
            return self.random_destroy(destruction_rate)
            
        num_to_remove = max(1, int(len(nearby_tasks) * destruction_rate))
        tasks_to_remove = random.sample(nearby_tasks, min(num_to_remove, len(nearby_tasks)))
        
        remaining_tasks = [task for task in self.schedule if task not in tasks_to_remove]
        logger.info(f"Proximity destroy: removed {len(tasks_to_remove)} tasks near new order")
        
        return remaining_tasks, tasks_to_remove