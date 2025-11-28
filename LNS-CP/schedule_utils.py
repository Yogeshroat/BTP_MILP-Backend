"""Utility functions for schedule scoring and analysis"""
import logging
from typing import List, Dict, Any, Tuple
from dataclasses import dataclass
from data_loader import TransportationTask, Customer

logger = logging.getLogger(__name__)

@dataclass
class ScheduleScore:
    total_cost: float
    tardiness_cost: float
    disruption_cost: float
    feasibility_score: float
    total: float

class ScheduleUtils:
    """Utility class for schedule operations and scoring"""
    
    def __init__(self, baseline_schedule: List[TransportationTask], 
                 customers: List[Customer]):
        self.baseline_schedule = baseline_schedule
        self.customers = {c.id: c for c in customers}
        
    def calculate_schedule_score(self, 
                               new_schedule: List[TransportationTask],
                               original_schedule: List[TransportationTask]) -> ScheduleScore:
        """Calculate comprehensive schedule score"""
        
        tardiness_cost = self._calculate_tardiness_cost(new_schedule)
        disruption_cost = self._calculate_disruption_cost(new_schedule, original_schedule)
        feasibility_score = self._calculate_feasibility_score(new_schedule)
        
        total_cost = tardiness_cost + disruption_cost - feasibility_score
        
        return ScheduleScore(
            total_cost=total_cost,
            tardiness_cost=tardiness_cost,
            disruption_cost=disruption_cost,
            feasibility_score=feasibility_score,
            total=total_cost
        )
    
    def _calculate_tardiness_cost(self, schedule: List[TransportationTask]) -> float:
        """Calculate cost due to delayed deliveries"""
        cost = 0.0
        
        for task in schedule:
            customer = self.customers.get(task.destination_customer)
            if customer:
                # Higher priority customers have higher tardiness penalties
                priority_weight = customer.priority
                
                # Calculate tardiness (simplified - assuming due date is end_time in baseline)
                baseline_task = next((t for t in self.baseline_schedule 
                                   if t.id == task.id), None)
                
                if baseline_task and task.scheduled_end > baseline_task.scheduled_end:
                    delay = task.scheduled_end - baseline_task.scheduled_end
                    cost += delay * priority_weight * 10.0  # $10 per hour per priority unit
                    
        return cost
    
    def _calculate_disruption_cost(self, 
                                 new_schedule: List[TransportationTask],
                                 original_schedule: List[TransportationTask]) -> float:
        """Calculate cost of changes from original schedule"""
        disruption_cost = 0.0
        
        # Create mapping for quick lookup
        original_tasks = {task.id: task for task in original_schedule}
        
        for new_task in new_schedule:
            if new_task.id in original_tasks:
                original_task = original_tasks[new_task.id]
                
                # Time deviation cost
                time_deviation = abs(new_task.scheduled_start - original_task.scheduled_start)
                disruption_cost += time_deviation * 5.0  # $5 per hour change
                
                # Resource reassignment cost
                if new_task.rake_id != original_task.rake_id:
                    disruption_cost += 100.0  # Fixed cost for rake reassignment
                    
                if new_task.wagon_type != original_task.wagon_type:
                    disruption_cost += 50.0  # Fixed cost for wagon type change
                    
        return disruption_cost
    
    def _calculate_feasibility_score(self, schedule: List[TransportationTask]) -> float:
        """Calculate feasibility score (penalties for constraint violations)"""
        score = 0.0  # Start from 0 instead of 1000
        
        # Bonus for scheduling new orders
        new_orders = [task for task in schedule if str(task.id).startswith("new_order_")]
        score += len(new_orders) * 200.0  # Bonus for each new order scheduled
        
        # Check for resource conflicts
        rake_assignments = {}
        for task in schedule:
            if task.rake_id in rake_assignments:
                # Check for overlap
                existing_task = rake_assignments[task.rake_id]
                if (task.scheduled_start < existing_task.scheduled_end and 
                    task.scheduled_end > existing_task.scheduled_start):
                    score -= 500.0  # Heavy penalty for resource conflict
            else:
                rake_assignments[task.rake_id] = task
        
        # Penalty for tasks without proper resources
        for task in schedule:
            if task.rake_id == 'UNKNOWN' or task.wagon_type == 'UNKNOWN':
                score -= 100.0
                
        return score
    
    def find_conflicts(self, schedule: List[TransportationTask]) -> List[Dict[str, Any]]:
        """Identify scheduling conflicts"""
        conflicts = []
        
        # Group tasks by resource
        rake_tasks = {}
        for task in schedule:
            if task.rake_id not in rake_tasks:
                rake_tasks[task.rake_id] = []
            rake_tasks[task.rake_id].append(task)
        
        # Check for resource conflicts
        for rake_id, tasks in rake_tasks.items():
            sorted_tasks = sorted(tasks, key=lambda x: x.scheduled_start)
            for i in range(1, len(sorted_tasks)):
                prev_task = sorted_tasks[i-1]
                current_task = sorted_tasks[i]
                
                if prev_task.scheduled_end > current_task.scheduled_start:
                    conflicts.append({
                        'type': 'resource_conflict',
                        'resource': f"rake_{rake_id}",
                        'tasks': [prev_task.id, current_task.id],
                        'overlap': prev_task.scheduled_end - current_task.scheduled_start
                    })
                    
        return conflicts
    
    def calculate_disruption_metrics(self,
                                   new_schedule: List[TransportationTask],
                                   original_schedule: List[TransportationTask]) -> Dict[str, Any]:
        """Calculate comprehensive disruption metrics"""
        original_map = {task.id: task for task in original_schedule}
        new_map = {task.id: task for task in new_schedule}
        
        changed_tasks = []
        total_time_deviation = 0
        resource_changes = 0
        
        for task_id, new_task in new_map.items():
            if task_id in original_map:
                original_task = original_map[task_id]
                
                time_diff = abs(new_task.scheduled_start - original_task.scheduled_start)
                rake_changed = new_task.rake_id != original_task.rake_id
                wagon_changed = new_task.wagon_type != original_task.wagon_type
                
                if time_diff > 0 or rake_changed or wagon_changed:
                    changed_tasks.append({
                        'task_id': task_id,
                        'time_deviation': time_diff,
                        'rake_changed': rake_changed,
                        'wagon_type_changed': wagon_changed
                    })
                    
                    total_time_deviation += time_diff
                    if rake_changed:
                        resource_changes += 1
                    if wagon_changed:
                        resource_changes += 1
        
        disruption_score = (total_time_deviation * 0.1) + (resource_changes * 50)
        
        return {
            'changed_tasks': changed_tasks,
            'total_time_deviation': total_time_deviation,
            'resource_changes': resource_changes,
            'disruption_score': disruption_score,
            'percent_tasks_changed': len(changed_tasks) / len(original_schedule) * 100
        }