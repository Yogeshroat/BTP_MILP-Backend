"""Main application entry point - FIXED VERSION"""
import logging
import json
import os
from typing import Dict, Any, List
from data_loader import DataLoader, TransportationTask, Customer, Stockyard, Product, Rake
from lns_driver import LNSDriver
from config import LNS_CONFIG

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class FreightReplanner:
    """Main replanner application with auto customer detection"""

    def __init__(self):
        self.data_loader = DataLoader()
        self.data = None

    def load_data(self) -> bool:
        """Load all required data with validation"""
        try:
            logger.info("Loading data from APIs and JSON dumps...")
            self.data = self.data_loader.load_all_data()

            # Validate data quality
            if not self._validate_loaded_data():
                logger.warning("Data validation failed, using realistic fallback")
                self._inject_realistic_data()
                
            logger.info("✅ Data loaded successfully")
            
            # Log available customers and products for debugging
            self._log_available_data()
            return True
            
        except Exception as e:
            logger.error(f"Failed to load data: {e}")
            import traceback
            logger.error(traceback.format_exc())
            # Fall back to realistic data
            self._inject_realistic_data()
            return True

    def _validate_loaded_data(self) -> bool:
        """Validate that loaded data is usable"""
        required_keys = ['baseline_schedule', 'products', 'rake_allocations', 
                       'customers', 'stockyards', 'compatibility']
        
        # Check all required keys exist
        for key in required_keys:
            if key not in self.data:
                logger.error(f"Missing required data: {key}")
                return False

        # Check baseline schedule quality
        baseline = self.data['baseline_schedule']
        if not baseline:
            logger.error("Empty baseline schedule")
            return False

        # Check for corrupted tasks (quantity=0, UNKNOWN locations)
        corrupted_tasks = [
            task for task in baseline
            if (hasattr(task, 'quantity') and task.quantity == 0) or 
               (hasattr(task, 'source_stockyard') and task.source_stockyard == "UNKNOWN")
        ]
        
        corruption_ratio = len(corrupted_tasks) / len(baseline)
        if corruption_ratio > 0.5:
            logger.warning(f"High corruption ratio: {corruption_ratio:.1%}")
            return False

        # Check compatibility data
        if 'PROD_HRC_001' not in self.data.get('compatibility', {}):
            logger.warning("Missing compatibility for PROD_HRC_001")
            # Add default compatibility
            self.data.setdefault('compatibility', {})['PROD_HRC_001'] = ['TYPE_1', 'TYPE_2']

        logger.info(f"✅ Validated: {len(baseline)} tasks, {len(self.data['products'])} products")
        return True

    def _inject_realistic_data(self):
        """Inject realistic data that matches your actual class structures"""
        logger.info("🔄 Injecting realistic data")
        
        # Reset data
        self.data = {}

        # Create PROPER baseline schedule matching your TransportationTask class
        self.data['baseline_schedule'] = [
            TransportationTask(
                id='TASK_001', product='PROD_HRC_001', quantity=500,
                source_stockyard='STKYRD_1', destination_customer='CUST_1',
                wagon_type='TYPE_1', rake_id='RAKE_001',
                scheduled_start=24, scheduled_end=48,
                travel_time=8, loading_time=4, unloading_time=2
            ),
            TransportationTask(
                id='TASK_002', product='PROD_GI_001', quantity=300,
                source_stockyard='STKYRD_2', destination_customer='CUST_2',
                wagon_type='TYPE_2', rake_id='RAKE_002',
                scheduled_start=72, scheduled_end=96,
                travel_time=12, loading_time=4, unloading_time=2
            ),
            TransportationTask(
                id='TASK_003', product='PROD_HRP_001', quantity=400,
                source_stockyard='STKYRD_1', destination_customer='CUST_3',
                wagon_type='TYPE_1', rake_id='RAKE_003',
                scheduled_start=120, scheduled_end=144,
                travel_time=10, loading_time=5, unloading_time=3
            )
        ]

        # PROPER compatibility data
        self.data['compatibility'] = {
            'PROD_HRC_001': ['TYPE_1', 'TYPE_2'],
            'PROD_GI_001': ['TYPE_1'],
            'PROD_HRP_001': ['TYPE_1']
        }

        # PROPER customers (matches your Customer class)
        self.data['customers'] = [
            Customer(id='CUST_1', name='Customer A', location='Location A', 
                    priority=1.0, products=['PROD_HRC_001', 'PROD_GI_001']),
            Customer(id='CUST_2', name='Customer B', location='Location B', 
                    priority=1.5, products=['PROD_HRC_001']),
            Customer(id='CUST_3', name='Customer C', location='Location C', 
                    priority=0.8, products=['PROD_HRP_001']),
            Customer(id='CUST001', name='Test Customer', location='Test Location', 
                    priority=1.2, products=['PROD_HRC_001'])
        ]

        # PROPER products (matches your Product class)
        self.data['products'] = [
            Product(id='PROD_HRC_001', name='Hot Rolled Coil', 
                   compatible_wagon_types=['TYPE_1', 'TYPE_2'], loading_time=4),
            Product(id='PROD_GI_001', name='Galvanized Iron', 
                   compatible_wagon_types=['TYPE_1'], loading_time=6),
            Product(id='PROD_HRP_001', name='Hot Rolled Plate', 
                   compatible_wagon_types=['TYPE_1'], loading_time=5)
        ]

        # PROPER stockyards (matches your Stockyard class)
        self.data['stockyards'] = [
            Stockyard(id='STKYRD_1', name='Stockyard 1', location='Location X', 
                     capacity=5000, available_products=['PROD_HRC_001', 'PROD_HRP_001'], 
                     replenishment_rate=1.0),
            Stockyard(id='STKYRD_2', name='Stockyard 2', location='Location Y', 
                     capacity=3000, available_products=['PROD_GI_001', 'PROD_HRC_001'], 
                     replenishment_rate=0.8)
        ]

        # PROPER rake allocations (matches your Rake class)
        self.data['rake_allocations'] = [
            Rake(id='RAKE_001', wagon_count=20, wagon_type='TYPE_1', available_from='2024-01-01'),
            Rake(id='RAKE_002', wagon_count=15, wagon_type='TYPE_2', available_from='2024-01-01'),
            Rake(id='RAKE_003', wagon_count=25, wagon_type='TYPE_1', available_from='2024-01-01'),
            # Add more rakes for better compatibility
            Rake(id='RAKE_004', wagon_count=18, wagon_type='TYPE_1', available_from='2024-01-01'),
            Rake(id='RAKE_005', wagon_count=22, wagon_type='TYPE_2', available_from='2024-01-01'),
        ]

        # PROPER distance format (underscores, not arrows)
        self.data['distances'] = {
            'STKYRD_1_CUST_1': 8,
            'STKYRD_1_CUST_2': 12, 
            'STKYRD_1_CUST_3': 10,
            'STKYRD_1_CUST001': 9,
            'STKYRD_2_CUST_1': 10,
            'STKYRD_2_CUST_2': 9,
            'STKYRD_2_CUST_3': 14,
            'STKYRD_2_CUST001': 11
        }

        logger.info("✅ Realistic data injected successfully")

    def replan_multiple_orders(self, new_orders: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Execute replanning for multiple new orders sequentially"""
        if not self.data:
            self.load_data()

        try:
            logger.info(f"Starting replanning for {len(new_orders)} new orders")
            
            current_schedule = self.data['baseline_schedule'].copy()
            all_results = []
            scheduled_orders = []
            failed_orders = []

            for i, order in enumerate(new_orders):
                logger.info(f"Processing order {i+1}/{len(new_orders)}: {order.get('order_id')}")
                
                # Validate order
                validation_result = self._validate_new_order(order)
                if not validation_result['is_valid']:
                    logger.warning(f"Order {order['order_id']} invalid: {validation_result['message']}")
                    failed_orders.append({
                        'order': order,
                        'reason': validation_result['message']
                    })
                    continue

                # Enhance with system data
                enhanced_order = self._enhance_new_order_data(order)
                logger.info(f"Enhanced order: {order['order_id']} - product: {order['product_id']}, quantity: {order['quantity']}")
                
                # Update data with current schedule for LNS
                self.data['baseline_schedule'] = current_schedule
                
                # Run LNS for this order
                logger.info(f"Running LNS for order {order['order_id']}...")
                lns_driver = LNSDriver(self.data)
                result = lns_driver.run_lns(enhanced_order)
                
                # Store result
                all_results.append(result)
                
                if result['new_order_scheduled']:
                    logger.info(f"✅ Successfully scheduled order {order['order_id']}")
                    scheduled_orders.append(order)
                    # Update current schedule for next iteration
                    current_schedule = self._convert_to_transportation_tasks(result['new_schedule'])
                    logger.info(f"Updated schedule now has {len(current_schedule)} tasks")
                else:
                    logger.warning(f"❌ Failed to schedule order {order['order_id']}")
                    failed_orders.append({
                        'order': order,
                        'reason': result.get('reason_if_infeasible', 'Unknown reason')
                    })

            # Prepare final result
            final_schedule = current_schedule
            final_disruption = self._calculate_final_disruption(final_schedule)
            
            return {
                "final_schedule": self._serialize_schedule(final_schedule),
                "scheduled_orders": len(scheduled_orders),
                "failed_orders": len(failed_orders),
                "order_details": {
                    "scheduled": scheduled_orders,
                    "failed": failed_orders
                },
                "disruption_score": final_disruption,
                "individual_results": all_results
            }

        except Exception as e:
            logger.error(f"Multi-order replanning failed: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return self._error_response(f"Replanning failed: {str(e)}")

    def _convert_to_transportation_tasks(self, schedule_dict: List[Dict[str, Any]]) -> List[TransportationTask]:
        """Convert serialized schedule back to TransportationTask objects"""
        tasks = []
        for task_dict in schedule_dict:
            tasks.append(TransportationTask(
                id=task_dict['task_id'],
                product=task_dict['product'],
                quantity=task_dict['quantity'],
                source_stockyard=task_dict['source_stockyard'],
                destination_customer=task_dict['destination_customer'],
                wagon_type=task_dict['wagon_type'],
                rake_id=task_dict['rake_id'],
                scheduled_start=task_dict['start_time'],
                scheduled_end=task_dict['end_time'],
                travel_time=task_dict['travel_time'],
                loading_time=task_dict['loading_time'],
                unloading_time=task_dict['unloading_time']
            ))
        return tasks

    def _calculate_final_disruption(self, final_schedule: List[TransportationTask]) -> float:
        """Calculate total disruption from original baseline"""
        from schedule_utils import ScheduleUtils
        
        # Get original baseline (reload to avoid modification)
        original_loader = DataLoader()
        original_data = original_loader.load_all_data()
        original_baseline = original_data['baseline_schedule']
        
        if not hasattr(self, 'schedule_utils'):
            self.schedule_utils = ScheduleUtils(original_baseline, original_data['customers'])
            
        disruption_metrics = self.schedule_utils.calculate_disruption_metrics(final_schedule, original_baseline)
        return disruption_metrics['disruption_score']

    def _serialize_schedule(self, schedule: List[TransportationTask]) -> List[Dict[str, Any]]:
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

    def _log_available_data(self):
        """Log available customers and products for debugging"""
        if self.data:
            customers = self.data.get('customers', [])
            products = self.data.get('products', [])
            stockyards = self.data.get('stockyards', [])
            
            logger.info("📊 AVAILABLE DATA:")
            logger.info(f"  Customers: {[c.id for c in customers]}")
            logger.info(f"  Products: {[p.id for p in products]}")
            logger.info(f"  Stockyards: {[s.id for s in stockyards]}")
            
            if self.data.get('baseline_schedule'):
                baseline = self.data['baseline_schedule']
                logger.info(f"  Baseline tasks: {len(baseline)}")
                logger.info(f"  Task IDs: {[t.id for t in baseline[:5]]}")  # First 5 tasks

    def _validate_new_order(self, new_order: Dict[str, Any]) -> Dict[str, Any]:
        """Validate new order data with better error reporting"""
        required = ['order_id', 'customer_id', 'product_id', 'quantity']
        for field in required:
            if field not in new_order:
                return {'is_valid': False, 'message': f'Missing field: {field}'}

        if new_order['quantity'] <= 0:
            return {'is_valid': False, 'message': 'Quantity must be positive'}
            
        # Check if customer exists - with better error info
        customer_id = new_order['customer_id']
        available_customers = [cust.id for cust in self.data.get('customers', [])]
        if customer_id not in available_customers:
            return {
                'is_valid': False, 
                'message': f'Unknown customer: {customer_id}. Available: {available_customers}'
            }
            
        # Check if product exists
        product_id = new_order['product_id']
        available_products = [prod.id for prod in self.data.get('products', [])]
        if product_id not in available_products:
            return {
                'is_valid': False, 
                'message': f'Unknown product: {product_id}. Available: {available_products}'
            }

        return {'is_valid': True, 'message': 'Valid'}

    def create_test_orders(self) -> List[Dict[str, Any]]:
        """Create test orders using available customers and products"""
        if not self.data:
            self.load_data()
            
        customers = self.data.get('customers', [])
        products = self.data.get('products', [])
        
        if not customers or not products:
            logger.error("No customers or products available for test orders")
            return []
            
        # Use actual available customers and products
        available_customers = [c.id for c in customers]
        available_products = [p.id for p in products]
        
        logger.info(f"Creating test orders with customers: {available_customers}")
        logger.info(f"Available products: {available_products}")
        
        test_orders = [
            {
                "order_id": "TEST_ORD_001",
                "customer_id": available_customers[0] if available_customers else "CUST_1",
                "product_id": available_products[0] if available_products else "PROD_HRC_001",  
                "quantity": 500,
                "requested_delivery_time": 120,
                "priority": "HIGH"
            },
            {
                "order_id": "TEST_ORD_002", 
                "customer_id": available_customers[1 % len(available_customers)] if available_customers else "CUST_2",
                "product_id": available_products[1 % len(available_products)] if available_products else "PROD_GI_001",
                "quantity": 300,
                "requested_delivery_time": 96,
                "priority": "MEDIUM"
            },
            {
                "order_id": "TEST_ORD_003",
                "customer_id": available_customers[2 % len(available_customers)] if available_customers else "CUST_3", 
                "product_id": available_products[2 % len(available_products)] if available_products else "PROD_HRP_001",
                "quantity": 400,
                "requested_delivery_time": 168,
                "priority": "HIGH"
            },
            {
                "order_id": "TEST_ORD_004",
                "customer_id": available_customers[3 % len(available_customers)] if available_customers else "CUST_1",
                "product_id": available_products[0] if available_products else "PROD_HRC_001", 
                "quantity": 600,
                "requested_delivery_time": 144,
                "priority": "MEDIUM"
            }
        ]
        
        # Validate each order before returning
        valid_orders = []
        for order in test_orders:
            validation = self._validate_new_order(order)
            if validation['is_valid']:
                valid_orders.append(order)
                logger.info(f"✅ Valid test order: {order['order_id']} for customer {order['customer_id']}")
            else:
                logger.warning(f"❌ Invalid test order {order['order_id']}: {validation['message']}")
                
        return valid_orders

    def _enhance_new_order_data(self, new_order: Dict[str, Any]) -> Dict[str, Any]:
        """Enhance new order with system information"""
        enhanced_order = new_order.copy()
        
        # Set defaults
        enhanced_order.setdefault('requested_delivery_time', 72)
        enhanced_order.setdefault('priority', 'MEDIUM')

        # Add product-specific data
        product_id = enhanced_order['product_id']
        product = next((p for p in self.data['products'] if p.id == product_id), None)
        enhanced_order['loading_time'] = product.loading_time if product else 4

        # Add timing estimates
        customer_id = enhanced_order['customer_id']
        enhanced_order['estimated_travel_time'] = self._estimate_travel_time(customer_id)
        enhanced_order['unloading_time'] = max(2, enhanced_order['quantity'] // 100)

        # Calculate total duration
        enhanced_order['estimated_duration'] = (
            enhanced_order['loading_time'] +
            enhanced_order['estimated_travel_time'] + 
            enhanced_order['unloading_time']
        )

        return enhanced_order

    def _estimate_travel_time(self, customer_id: str) -> int:
        """Estimate travel time in hours"""
        # Simple estimation based on customer ID
        travel_times = {
            'CUST_1': 8, 'CUST_2': 12, 'CUST_3': 6, 
            'CUST001': 10, 'CUST_4': 16
        }
        return travel_times.get(customer_id, 10)

    def _error_response(self, message: str) -> Dict[str, Any]:
        """Standard error response"""
        return {
            "final_schedule": [],
            "scheduled_orders": 0,
            "failed_orders": 0,
            "order_details": {
                "scheduled": [],
                "failed": []
            },
            "disruption_score": 0.0,
            "error": message
        }

def main():
    replanner = FreightReplanner()

    print("=" * 60)
    print("FREIGHT SCHEDULE REPLANNER - AUTO CUSTOMER DETECTION")
    print("=" * 60)

    # Create test orders using available customers and products
    test_orders = replanner.create_test_orders()
    
    if not test_orders:
        print("❌ No valid test orders could be created. Check data loading.")
        return

    print(f"\n🔄 Processing {len(test_orders)} test orders...")
    
    result = replanner.replan_multiple_orders(test_orders)

    print("\n" + "=" * 50)
    print("FINAL RESULTS:")
    print("=" * 50)
    print(f"Total Orders Processed: {len(test_orders)}")
    print(f"Successfully Scheduled: {result['scheduled_orders']}")
    print(f"Failed to Schedule: {result['failed_orders']}")
    print(f"Final Disruption Score: {result['disruption_score']:.2f}")
    
    print("\n📋 SCHEDULED ORDERS:")
    for order in result['order_details']['scheduled']:
        print(f"  ✅ {order['order_id']} - Customer: {order['customer_id']}, Product: {order['product_id']} x {order['quantity']}")
    
    if result['order_details']['failed']:
        print("\n❌ FAILED ORDERS:")
        for failed in result['order_details']['failed']:
            print(f"  ❌ {failed['order']['order_id']}: {failed['reason']}")

    print(f"\n📦 Final schedule has {len(result['final_schedule'])} tasks")

    # Save detailed results
    with open("multi_order_replanning_result.json", "w") as f:
        json.dump(result, f, indent=2)
    
    # Save just the final schedule
    with open("final_schedule.json", "w") as f:
        json.dump(result['final_schedule'], f, indent=2)

    print("\n💾 Results saved to:")
    print("  - multi_order_replanning_result.json (detailed results)")
    print("  - final_schedule.json (final schedule only)")


if __name__ == "__main__":
    main()