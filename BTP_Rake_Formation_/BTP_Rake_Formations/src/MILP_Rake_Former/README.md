# SAIL Bokaro - Rake Formation Optimization System

This system generates structured entity datasets and uses Mixed Integer Linear Programming (MILP) to optimize rake formation and product allocation for SAIL Bokaro Steel Plant operations.

## Overview

The system consists of three main components:

1. **Entity Data Generator** (`entity_data_generator.py`): Generates structured entity datasets
2. **MILP Optimizer** (`milp_rake_optimizer.py`): Solves the optimization problem using Gurobi
3. **Main Pipeline** (`run_optimization.py`): Orchestrates the complete workflow

## Entity Datasets Generated

### 1. CMO Stockyard Entities

- **cmo_stockyards.csv**: CMO stockyard master data
- **cmo_stockyard_locations.csv**: Stockyard location details
  - `cmo_stockyard_location_id`: Unique location identifier
  - `cmo_stockyard_id`: Associated stockyard ID
- **cmo_stockyard_products.csv**: Products available at each stockyard
  - Product ID, name, loading cost
  - Quantity available in warehouse (tonnes)
  - Quantity that can be loaded per wagon
  - Type of wagon required
- **cmo_stockyard_rakes.csv**: Rakes available at each stockyard
- **cmo_stockyard_wagons.csv**: Wagons available at each stockyard
  - Available number
  - Type (BOXN, BCN, BOST, BRH, BOY)
  - Size (capacity in tonnes)

### 2. Customer Entities

- **customers.csv**: Customer master data
- **customer_locations.csv**: Customer location details
  - `customer_id`: Unique customer identifier
  - `customer_location_id`: Unique location identifier
- **customer_products.csv**: Products required by each customer
  - Product ID, name
  - Quantity required (tonnes)
  - Priority weight (1=High, 2=Medium, 3=Low)

### 3. Distance Matrices

- **stockyard_customer_distances.csv**: Distance (km) between CMO stockyards and customer locations
- **bokaro_stockyard_distances.csv**: Distance (km) between Bokaro Steel Plant and CMO stockyards

## Constraints Implemented

1. **Demand Satisfaction**: All customer product demands must be met
2. **Stockyard Availability**: Cannot exceed available product quantity at stockyards
3. **Rake Capacity**: Total wagons in a rake cannot exceed rake capacity (40-58 wagons)
4. **Wagon Availability**: Cannot use more wagons than available at each stockyard
5. **Wagon Size Limits**: Products must use compatible wagon types
6. **Quantity-Wagon Relationship**: Quantity transported must match wagon capacity utilization

## Optimization Objective

Minimize total delivery cost, which includes:
- **Transportation Cost**: Distance-based cost (₹0.1 per tonne-km)
- **Loading Cost**: Product-specific loading cost per wagon
- **Priority Penalty**: Penalty for not meeting high-priority customer demands

## Installation

### Prerequisites

```bash
pip install pandas numpy gurobipy
```

**Note**: Gurobi requires a license. You can:
- Get a free academic license from [Gurobi](https://www.gurobi.com/academia/academic-program-and-licenses/)
- Use a commercial license
- Or modify the code to use an alternative solver (PuLP with CBC, CPLEX, etc.)

## Usage

### Option 1: Run Complete Pipeline

```bash
cd BTP_Rake_Formations/src/DataSet
python run_optimization.py
```

This will:
1. Generate all entity datasets
2. Run MILP optimization
3. Generate optimal rake formation plan

### Option 2: Run Components Separately

#### Step 1: Generate Entity Datasets

```bash
python entity_data_generator.py
```

This creates all entity CSV and JSON files in the `entity_datasets/` directory.

#### Step 2: Run Optimization

```bash
python milp_rake_optimizer.py
```

This loads the entity datasets and solves the optimization problem.

## Output Files

### Entity Datasets (`entity_datasets/`)

All generated entity datasets in CSV and JSON formats:
- CMO stockyard entities (5 files)
- Customer entities (3 files)
- Distance matrices (2 files)

### Optimization Results

- **optimal_rake_plan.csv**: Detailed allocation plan showing:
  - Which rake carries which product
  - From which stockyard to which customer
  - Quantity, wagons used, distances, costs
  
- **optimal_rake_plan_summary.json**: Summary statistics:
  - Total rakes used
  - Total wagons used
  - Total cost breakdown
  - Customers served
  - Products delivered

## Example Output

```
OPTIMAL PLAN SUMMARY
================================================================================
Total Rakes Used: 15
Total Allocations: 42
Total Quantity: 12,450.50 tonnes
Total Wagons Used: 245
Total Cost: ₹1,234,567.89
  - Transport Cost: ₹987,654.32
  - Loading Cost: ₹246,913.57
Customers Served: 18
Products Delivered: 5
Stockyards Utilized: 6
```

## Model Formulation

### Decision Variables

- `x[r,s,p,c]`: Binary variable = 1 if rake r from stockyard s carries product p to customer c
- `y[r,s,p,c]`: Continuous variable = quantity (tonnes) of product p transported
- `w[r,s,p,c]`: Integer variable = number of wagons used

### Constraints

1. **Demand**: Σ y[r,s,p,c] ≥ demand[c,p] for all customers c and products p
2. **Availability**: Σ y[r,s,p,c] ≤ availability[s,p] for all stockyards s and products p
3. **Rake Capacity**: Σ w[r,s,p,c] ≤ capacity[r] for all rakes r
4. **Wagon Availability**: Σ w[r,s,p,c] ≤ wagons_available[s,type] for all stockyards s and wagon types
5. **Quantity-Wagon**: y[r,s,p,c] = w[r,s,p,c] × qty_per_wagon[s,p]

### Objective

Minimize: Σ (transport_cost + loading_cost + priority_penalty)

## Customization

### Adjusting Parameters

1. **Number of Stockyards**: Edit `num_stockyards` in `generate_cmo_stockyard_entities()`
2. **Number of Customers**: Edit `num_customers` in `generate_customer_entities()`
3. **Cost Parameters**: Modify in `build_model()` method:
   - Transportation cost per tonne-km
   - Priority penalty multiplier

### Adding Constraints

Add new constraints in the `build_model()` method of `RakeFormationOptimizer` class.

## Troubleshooting

### Gurobi License Issues

If you don't have Gurobi, you can modify the code to use PuLP:

```python
from pulp import LpProblem, LpMinimize, LpVariable, lpSum
# Replace Gurobi code with PuLP equivalents
```

### Memory Issues

For large problems, reduce:
- Number of stockyards
- Number of customers
- Number of products

### Infeasible Solutions

Check:
- Customer demands don't exceed total stockyard availability
- Wagon availability is sufficient
- Rake capacities are reasonable

## File Structure

```
DataSet/
├── entity_data_generator.py      # Entity dataset generator
├── milp_rake_optimizer.py        # MILP optimization model
├── run_optimization.py           # Main pipeline script
├── README.md                      # This file
├── entity_datasets/              # Generated entity datasets
│   ├── cmo_stockyards.csv
│   ├── cmo_stockyard_locations.csv
│   ├── cmo_stockyard_products.csv
│   ├── cmo_stockyard_rakes.csv
│   ├── cmo_stockyard_wagons.csv
│   ├── customers.csv
│   ├── customer_locations.csv
│   ├── customer_products.csv
│   ├── stockyard_customer_distances.csv
│   └── bokaro_stockyard_distances.csv
└── optimal_rake_plan.csv          # Optimization results
```

## License

This code is part of the BTP Rake Formation project for SAIL Bokaro Steel Plant.

## Contact

For questions or issues, please refer to the project documentation or contact the development team.

