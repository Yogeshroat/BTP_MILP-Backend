# System Overview - Rake Formation Optimization

## What Has Been Created

This system provides a complete solution for optimizing rake formation and product allocation for SAIL Bokaro Steel Plant using Mixed Integer Linear Programming (MILP).

## Components

### 1. Entity Data Generator (`entity_data_generator.py`)

Generates structured entity datasets as separate files:

#### CMO Stockyard Entities
- **Stockyards**: Master data for CMO stockyards
- **Locations**: Stockyard location details with IDs
- **Products**: Products available at each stockyard with:
  - Product ID, name, loading cost
  - Quantity available in warehouse
  - Quantity per wagon
  - Required wagon type
- **Rakes**: Available rakes at each stockyard
- **Wagons**: Available wagons with type and size

#### Customer Entities
- **Customers**: Customer master data
- **Locations**: Customer location details with IDs
- **Products**: Customer product requirements with:
  - Product ID, name
  - Quantity required
  - Priority weight

#### Distance Matrices
- **Stockyard-Customer**: Distance between CMO stockyards and customer locations
- **Bokaro-Stockyard**: Distance between Bokaro Steel Plant and CMO stockyards

### 2. MILP Optimizer (`milp_rake_optimizer.py`)

Implements the optimization model with:

#### Decision Variables
- Binary: Whether a rake carries a product to a customer
- Continuous: Quantity transported
- Integer: Number of wagons used

#### Constraints
1. **Demand Satisfaction**: All customer demands must be met
2. **Stockyard Availability**: Cannot exceed available quantities
3. **Rake Capacity**: Wagons per rake ≤ rake capacity
4. **Wagon Availability**: Cannot exceed available wagons
5. **Wagon Size Limits**: Products use compatible wagon types
6. **Quantity-Wagon Relationship**: Quantity = wagons × capacity

#### Objective
Minimize total delivery cost:
- Transportation cost (distance-based)
- Loading cost (product-specific)
- Priority penalty (for unmet high-priority demands)

### 3. Main Pipeline (`run_optimization.py`)

Orchestrates the complete workflow:
1. Generates all entity datasets
2. Runs MILP optimization
3. Generates optimal plan

## Key Features

✅ **Structured Entity Storage**: Each dataset stored separately as requested
✅ **Complete Constraints**: All operational constraints implemented
✅ **Optimal Planning**: MILP finds optimal solution considering:
   - Nearest stockyard availability
   - Wagon size limits
   - Rake availability
   - Cost minimization
✅ **Cost Calculation**: Comprehensive cost tracking
✅ **Priority Handling**: High-priority customers prioritized

## Data Flow

```
Entity Generator → Entity Datasets → MILP Optimizer → Optimal Plan
     ↓                    ↓                ↓                ↓
  CSV/JSON          Separate Files    Gurobi Solver    CSV + Summary
```

## Output Structure

### Entity Datasets (`entity_datasets/`)
- 10 CSV files (also available as JSON)
- Organized by entity type
- Ready for database import

### Optimization Results
- `optimal_rake_plan.csv`: Detailed allocation plan
- `optimal_rake_plan_summary.json`: Summary statistics

## Usage Example

```python
# Run complete pipeline
python run_optimization.py

# Or run components separately
python entity_data_generator.py  # Generate data
python milp_rake_optimizer.py     # Optimize
```

## Model Characteristics

- **Type**: Mixed Integer Linear Programming (MILP)
- **Solver**: Gurobi Optimizer
- **Variables**: Binary, Continuous, Integer
- **Constraints**: Linear
- **Objective**: Minimize cost

## Constraints Explained

1. **Wagon Size Limit**: Each product has a required wagon type, and wagons have size limits
2. **Rake Availability**: Only available rakes can be used
3. **Product Availability**: Cannot transport more than available at stockyard
4. **Demand Fulfillment**: All customer demands must be satisfied
5. **Capacity Limits**: Rakes have maximum wagon capacity

## Optimization Logic

The optimizer:
1. Checks product availability at each stockyard
2. Finds nearest stockyard for each customer-product pair
3. Calculates required wagons based on quantity and wagon capacity
4. Assigns rakes considering:
   - Rake capacity
   - Wagon availability
   - Distance (cost)
   - Priority weights
5. Minimizes total delivery cost

## Next Steps

1. **Run the system**: Execute `run_optimization.py`
2. **Review results**: Check `optimal_rake_plan.csv`
3. **Customize**: Adjust parameters as needed
4. **Extend**: Add more constraints or objectives

## Requirements

- Python 3.7+
- pandas
- numpy
- gurobipy (requires license)
- math (standard library)

## Notes

- Gurobi requires a license (free academic license available)
- For production, consider using alternative solvers if needed
- All distances calculated using Haversine formula
- Randomness added to simulate real-world variations

