"""Data loading and normalization module - UPDATED VERSION"""
import requests
import logging
import json
import os
import glob
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from config import BASE_URL, ENDPOINTS

logger = logging.getLogger(__name__)


@dataclass
class Customer:
    id: str
    name: str
    location: str
    priority: float
    products: List[str]


@dataclass
class Stockyard:
    id: str
    name: str
    location: str
    capacity: int
    available_products: List[str]
    replenishment_rate: float


@dataclass
class Product:
    id: str
    name: str
    compatible_wagon_types: List[str]
    loading_time: int


@dataclass
class Wagon:
    id: str
    type: str
    capacity: int
    available: bool


@dataclass
class Rake:
    id: str
    wagon_count: int
    wagon_type: str
    available_from: str


@dataclass
class TransportationTask:
    id: str
    product: str
    quantity: int
    source_stockyard: str
    destination_customer: str
    wagon_type: str
    rake_id: str
    scheduled_start: int
    scheduled_end: int
    travel_time: int
    loading_time: int
    unloading_time: int


class DataLoader:
    """Handles API communication and data normalization"""

    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url
        self.session = requests.Session()
        self._cache = {}
        self.data_dump_path = "api_data_dump"

    def _load_from_json_dump(self, endpoint_name: str) -> Optional[Dict[str, Any]]:
        """Load data from the JSON dump files"""
        try:
            # Find the latest dump directory
            dump_dirs = glob.glob(os.path.join(self.data_dump_path, "*"))
            if not dump_dirs:
                return None
                
            latest_dir = max(dump_dirs, key=os.path.getmtime)
            json_file = os.path.join(latest_dir, f"{endpoint_name}.json")
            
            if os.path.exists(json_file):
                with open(json_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            return None
        except Exception as e:
            logger.warning(f"Failed to load {endpoint_name} from dump: {e}")
            return None

    def _make_request(self, endpoint: str) -> Dict[str, Any]:
        """Make API request with fallback to JSON dump and mock data"""
        endpoint_name = endpoint.lstrip('/')
        
        # First try: Load from JSON dump
        dump_data = self._load_from_json_dump(endpoint_name)
        if dump_data is not None:
            logger.info(f"Loaded {endpoint_name} from JSON dump")
            return dump_data
            
        # Second try: API request
        try:
            url = f"{self.base_url}{endpoint}"
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.warning(f"Failed to fetch {endpoint}: {e}, using mock data")
            return self._get_mock_data(endpoint)

    def _get_mock_data(self, endpoint: str) -> List[Dict[str, Any]]:
        """Provide realistic mock data for development"""
        mock_data = {
        '/get-optimized-plan': {
            'schedule': [
                {
                    'task_id': 'TASK_001', 'product_id': 'PROD_HRC_001', 'quantity': 500,
                    'source_stockyard': 'STKYRD_1', 'destination_customer': 'CUST_1',
                    'wagon_type': 'TYPE_1', 'rake_id': 'RAKE_001',
                    'start_time': 24, 'end_time': 48,
                    'travel_time': 8, 'loading_time': 4, 'unloading_time': 2
                },
                {
                    'task_id': 'TASK_002', 'product_id': 'PROD_GI_001', 'quantity': 300,
                    'source_stockyard': 'STKYRD_2', 'destination_customer': 'CUST_2', 
                    'wagon_type': 'TYPE_2', 'rake_id': 'RAKE_002',
                    'start_time': 72, 'end_time': 96,
                    'travel_time': 12, 'loading_time': 4, 'unloading_time': 2
                },
                {
                    'task_id': 'TASK_003', 'product_id': 'PROD_HRP_001', 'quantity': 400,
                    'source_stockyard': 'STKYRD_1', 'destination_customer': 'CUST_3',
                    'wagon_type': 'TYPE_1', 'rake_id': 'RAKE_003',
                    'start_time': 120, 'end_time': 144,
                    'travel_time': 10, 'loading_time': 5, 'unloading_time': 3
                }
            ]
        },
        '/product_wagon_compatibility': [
            {'product_id': 'PROD_HRC_001', 'product_name': 'Hot Rolled Coil', 'wagon_type': 'TYPE_1', 'loading_time_hours': 4},
            {'product_id': 'PROD_HRC_001', 'product_name': 'Hot Rolled Coil', 'wagon_type': 'TYPE_2', 'loading_time_hours': 4},
            {'product_id': 'PROD_GI_001', 'product_name': 'Galvanized Iron', 'wagon_type': 'TYPE_1', 'loading_time_hours': 6},
            {'product_id': 'PROD_HRP_001', 'product_name': 'Hot Rolled Plate', 'wagon_type': 'TYPE_1', 'loading_time_hours': 5}
        ],
        '/customers': [
            {'customer_id': 'CUST_1', 'customer_name': 'Customer A', 'location': 'Location A', 'priority': 1.0, 'products': ['PROD_HRC_001', 'PROD_GI_001']},
            {'customer_id': 'CUST_2', 'customer_name': 'Customer B', 'location': 'Location B', 'priority': 1.5, 'products': ['PROD_HRC_001']},
            {'customer_id': 'CUST_3', 'customer_name': 'Customer C', 'location': 'Location C', 'priority': 0.8, 'products': ['PROD_HRP_001']},
            {'customer_id': 'CUST001', 'customer_name': 'Test Customer', 'location': 'Test Location', 'priority': 1.2, 'products': ['PROD_HRC_001']}
        ],
        '/stockyard_products': [
            {'stockyard_id': 'STKYRD_1', 'products': ['PROD_HRC_001', 'PROD_HRP_001']},
            {'stockyard_id': 'STKYRD_2', 'products': ['PROD_GI_001', 'PROD_HRC_001']},
            {'stockyard_id': 'STKYRD_3', 'products': ['PROD_HRC_001']}
        ],
        # ... add other endpoints with realistic data
    }
        return mock_data.get(endpoint, [])

    def load_all_data(self) -> Dict[str, Any]:
        """Load all required data from APIs"""
        data = {}
        try:
            data['customers'] = self._load_customers()
            data['stockyards'] = self._load_stockyards()
            data['products'] = self._load_products()
            data['distances'] = self._load_distances()
            data['compatibility'] = self._load_compatibility()
            data['baseline_schedule'] = self._load_baseline_schedule()
            data['rake_allocations'] = self._load_rake_allocations()
            data['unplanned_orders'] = self._load_unplanned_orders()

            logger.info("Successfully loaded all data")
            return data

        except Exception as e:
            logger.error(f"Failed to load complete dataset: {e}")
            return self._get_fallback_data()

    def _get_fallback_data(self) -> Dict[str, Any]:
        """Provide fallback data when everything else fails"""
        logger.info("Using fallback data")
        return {
            'customers': [
                Customer(id='CUST_1', name='Customer A', location='Loc A',
                         priority=1.0, products=['PROD_A']),
                Customer(id='CUST_2', name='Customer B', location='Loc B',
                         priority=1.5, products=['PROD_A']),
            ],
            'stockyards': [
                Stockyard(id='STKYRD_1', name='Stockyard 1', location='Loc X',
                          capacity=5000, available_products=['PROD_A', 'PROD_B'],
                          replenishment_rate=1.0),
                Stockyard(id='STKYRD_2', name='Stockyard 2', location='Loc Y',
                          capacity=3000, available_products=['PROD_A', 'PROD_C'],
                          replenishment_rate=0.8),
            ],
            'products': [
                Product(id='PROD_A', name='Product A',
                        compatible_wagon_types=['TYPE_1', 'TYPE_2'], loading_time=4),
                Product(id='PROD_B', name='Product B',
                        compatible_wagon_types=['TYPE_1'], loading_time=6),
                Product(id='PROD_C', name='Product C',
                        compatible_wagon_types=['TYPE_3'], loading_time=3),
            ],
            'distances': {
                'STKYRD_1_CUST_1': 8,
                'STKYRD_1_CUST_2': 12,
                'STKYRD_2_CUST_1': 10,
                'STKYRD_2_CUST_2': 9,
                'BOKARO_STKYRD_1': 4,
                'BOKARO_STKYRD_2': 6
            },
            'compatibility': {
                'PROD_A': ['TYPE_1', 'TYPE_2'],
                'PROD_B': ['TYPE_1'],
                'PROD_C': ['TYPE_3']
            },
            'baseline_schedule': [
                TransportationTask(
                    id='TASK_001', product='PROD_A', quantity=300,
                    source_stockyard='STKYRD_1', destination_customer='CUST_1',
                    wagon_type='TYPE_1', rake_id='RAKE_001',
                    scheduled_start=10, scheduled_end=30,
                    travel_time=8, loading_time=4, unloading_time=2
                ),
                TransportationTask(
                    id='TASK_002', product='PROD_B', quantity=200,
                    source_stockyard='STKYRD_1', destination_customer='CUST_1',
                    wagon_type='TYPE_1', rake_id='RAKE_002',
                    scheduled_start=40, scheduled_end=60,
                    travel_time=10, loading_time=4, unloading_time=2
                )
            ],
            'rake_allocations': [
                Rake(id='RAKE_001', wagon_count=20, wagon_type='TYPE_1',
                     available_from='2024-01-01'),
                Rake(id='RAKE_002', wagon_count=15, wagon_type='TYPE_1',
                     available_from='2024-01-01'),
                Rake(id='RAKE_003', wagon_count=25, wagon_type='TYPE_2',
                     available_from='2024-01-01'),
            ],
            'unplanned_orders': []
        }

    def _load_customers(self) -> List[Customer]:
        """Load and normalize customer data"""
        raw_data = self._make_request(ENDPOINTS['customers'])
        customers = []

        for item in raw_data:
            customers.append(Customer(
                id=str(item['customer_id']),
                name=item['customer_name'],
                location=item.get('location', ''),
                priority=float(item.get('priority', 1.0)),
                products=item.get('products', [])
            ))
        return customers

    def _load_stockyards(self) -> List[Stockyard]:
        """Load and normalize stockyard data"""
        try:
            locations_data = self._make_request(ENDPOINTS['stockyard_locations'])
            products_data = self._make_request(ENDPOINTS['stockyard_products'])
            replenishment_data = self._make_request(ENDPOINTS['stockyard_replenishment'])

            stockyards = []
            products_map = {}
            replenishment_map = {}

            for item in products_data:
                sid = item.get('stockyard_id')
                if sid:
                    products_map[sid] = item.get('products', [])

            for item in replenishment_data:
                sid = item.get('stockyard_id')
                if sid:
                    replenishment_map[sid] = item.get('replenishment_rate', 1.0)

            for loc in locations_data:
                sid = loc.get('stockyard_id')
                if not sid:
                    continue
                stockyards.append(Stockyard(
                    id=str(sid),
                    name=loc.get('stockyard_name', ''),
                    location=loc.get('location', ''),
                    capacity=int(loc.get('capacity', 1000)),
                    available_products=products_map.get(sid, []),
                    replenishment_rate=replenishment_map.get(sid, 1.0)
                ))
            return stockyards

        except Exception as e:
            logger.error(f"Error loading stockyards: {e}")
            return [
                Stockyard(id='STKYRD_1', name='Stockyard 1', location='Default', capacity=5000,
                          available_products=['PROD_A', 'PROD_B'], replenishment_rate=1.0),
                Stockyard(id='STKYRD_2', name='Stockyard 2', location='Default', capacity=3000,
                          available_products=['PROD_A', 'PROD_C'], replenishment_rate=0.8),
            ]

    def _load_products(self) -> List[Product]:
        """Load and normalize product data"""
        try:
            compatibility_data = self._make_request(ENDPOINTS['product_wagon_compatibility'])
            customer_products_data = self._make_request(ENDPOINTS['customer_products'])

            products_map = {}

            for item in compatibility_data:
                pid = item.get('product_id')
                if not pid:
                    continue
                if pid not in products_map:
                    products_map[pid] = Product(
                        id=str(pid),
                        name=item.get('product_name', ''),
                        compatible_wagon_types=[],
                        loading_time=int(item.get('loading_time_hours', 2))
                    )
                wagon_type = item.get('wagon_type')
                if wagon_type:
                    products_map[pid].compatible_wagon_types.append(wagon_type)

            for item in customer_products_data:
                pid = item.get('product_id')
                if pid and pid not in products_map:
                    products_map[pid] = Product(
                        id=str(pid),
                        name=item.get('product_name', ''),
                        compatible_wagon_types=[],
                        loading_time=2
                    )
            return list(products_map.values())

        except Exception as e:
            logger.error(f"Error loading products: {e}")
            return [
                Product(id='PROD_A', name='Product A',
                        compatible_wagon_types=['TYPE_1', 'TYPE_2'], loading_time=4),
                Product(id='PROD_B', name='Product B',
                        compatible_wagon_types=['TYPE_1'], loading_time=6),
                Product(id='PROD_C', name='Product C',
                        compatible_wagon_types=['TYPE_3'], loading_time=3),
            ]

    def _load_distances(self) -> Dict[str, int]:
        """Load distance matrices"""
        try:
            scd = self._make_request(ENDPOINTS['stockyard_customer_distances'])
            bsd = self._make_request(ENDPOINTS['bokaro_stockyard_distances'])

            distances = {}
            for item in scd:
                sid = item.get('stockyard_id')
                cid = item.get('customer_id')
                if sid and cid:
                    distances[f"{sid}_{cid}"] = int(item.get('travel_time_hours', 10))

            for item in bsd:
                sid = item.get('stockyard_id')
                if sid:
                    distances[f"BOKARO_{sid}"] = int(item.get('travel_time_hours', 5))
            return distances

        except Exception as e:
            logger.error(f"Error loading distances: {e}")
            return {
                'STKYRD_1_CUST_1': 8,
                'STKYRD_1_CUST_2': 12,
                'STKYRD_2_CUST_1': 10,
                'STKYRD_2_CUST_2': 9,
                'BOKARO_STKYRD_1': 4,
                'BOKARO_STKYRD_2': 6
            }

    def _load_compatibility(self) -> Dict[str, List[str]]:
        """Load product-wagon compatibility matrix"""
        try:
            compatibility_data = self._make_request(ENDPOINTS['product_wagon_compatibility'])
            compatibility = {}
            for item in compatibility_data:
                pid = item.get('product_id')
                wtype = item.get('wagon_type')
                if pid and wtype:
                    pid = str(pid)
                    compatibility.setdefault(pid, []).append(wtype)
            return compatibility

        except Exception as e:
            logger.error(f"Error loading compatibility: {e}")
            return {
                'PROD_A': ['TYPE_1', 'TYPE_2'],
                'PROD_B': ['TYPE_1'],
                'PROD_C': ['TYPE_3']
            }

    def _load_baseline_schedule(self) -> List[TransportationTask]:
        """Load and normalize baseline schedule from JSON dump"""
        try:
            # Load from JSON dump first
            dump_data = self._load_from_json_dump("get-optimized-plan")
            if dump_data:
                logger.info("Loaded baseline schedule from JSON dump")
                schedule_data = dump_data.get('schedule', []) if isinstance(dump_data, dict) else dump_data
            else:
                # Fallback to API
                plan_data = self._make_request(ENDPOINTS['baseline_plan'])
                schedule_data = plan_data.get('schedule', []) if isinstance(plan_data, dict) else plan_data

            tasks = []
            for item in schedule_data:
                # Handle different data formats from actual MILP output
                task_id = item.get('task_id') or item.get('id', f"TASK_{len(tasks) + 1}")
                start_time = item.get('start_time') or item.get('scheduled_start', 0)
                end_time = item.get('end_time') or item.get('scheduled_end', 0)
                
                tasks.append(TransportationTask(
                    id=str(task_id),
                    product=item.get('product_id', 'UNKNOWN'),
                    quantity=int(item.get('quantity', 0)),
                    source_stockyard=item.get('source_stockyard', 'UNKNOWN'),
                    destination_customer=item.get('destination_customer', 'UNKNOWN'),
                    wagon_type=item.get('wagon_type', 'UNKNOWN'),
                    rake_id=item.get('rake_id', 'UNKNOWN'),
                    scheduled_start=int(start_time),
                    scheduled_end=int(end_time),
                    travel_time=int(item.get('travel_time', 0)),
                    loading_time=int(item.get('loading_time', 2)),
                    unloading_time=int(item.get('unloading_time', 2))
                ))
            return tasks

        except Exception as e:
            logger.error(f"Error loading baseline schedule: {e}")
            return [
                TransportationTask(
                    id='TASK_001', product='PROD_A', quantity=300,
                    source_stockyard='STKYRD_1', destination_customer='CUST_1',
                    wagon_type='TYPE_1', rake_id='RAKE_001',
                    scheduled_start=10, scheduled_end=30,
                    travel_time=8, loading_time=4, unloading_time=2
                )
            ]

    def _load_rake_allocations(self) -> List[Rake]:
        """Load rake allocation data"""
        try:
            allocations_data = self._make_request(ENDPOINTS['rake_allocations'])
            rakes = []
            for item in allocations_data:
                rakes.append(Rake(
                    id=str(item.get('rake_id', 'UNKNOWN')),
                    wagon_count=int(item.get('wagon_count', 0)),
                    wagon_type=item.get('wagon_type', 'UNKNOWN'),
                    available_from=item.get('available_from', '2024-01-01')
                ))
            return rakes

        except Exception as e:
            logger.error(f"Error loading rake allocations: {e}")
            return [
                Rake(id='RAKE_001', wagon_count=20, wagon_type='TYPE_1', available_from='2024-01-01')
            ]

    def _load_unplanned_orders(self) -> List[Dict[str, Any]]:
        """Load unplanned orders"""
        try:
            return self._make_request(ENDPOINTS['unplanned_orders'])
        except Exception as e:
            logger.error(f"Error loading unplanned orders: {e}")
            return []
