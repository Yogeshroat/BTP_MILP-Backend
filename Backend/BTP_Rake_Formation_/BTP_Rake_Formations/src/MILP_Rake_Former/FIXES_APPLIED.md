# Fixes Applied to Resolve Infeasibility Issues

## Problem
The MILP model was returning infeasible solutions because the constraints were too strict and the data had some feasibility issues.

## Issues Identified

1. **Demand exceeds availability** for some products:
   - PROD_HRP_001: Demand 7069 tonnes > Availability 7068 tonnes
   - PROD_SLB_001: Demand 8956 tonnes > Availability 7145 tonnes  
   - PROD_CRS_001: Demand 8952 tonnes > Availability 6392 tonnes

2. **Wagon availability constraints**: Some stockyards don't have enough wagons to transport all available products.

3. **Overly restrictive constraints**: The quantity-wagon relationship constraints were too strict.

## Fixes Applied

### 1. Added Slack Variables for Demand
- Changed demand constraints from hard (must meet 100%) to soft (allow partial fulfillment)
- Added slack variables that track unmet demand
- Added penalty in objective function for unmet demand (higher penalty for high-priority customers)

### 2. Relaxed Quantity-Wagon Constraints
- Removed strict lower bound on quantity per wagon
- Only enforce upper bound (can't exceed wagon capacity)
- Let the objective function naturally prefer efficient wagon utilization
- This prevents infeasibility from overly strict utilization requirements

### 3. Improved Wagon Availability Constraints
- Fixed aggregation logic to properly group wagons by stockyard and wagon type
- Ensure wagons are counted correctly across all products using the same wagon type

### 4. Added Feasibility Checking
- Added `check_feasibility()` method to diagnose issues before building the model
- Prints warnings about demand/availability mismatches
- Helps identify data issues early

### 5. Added IIS (Irreducible Inconsistent Subsystem) Computation
- If model is still infeasible, computes IIS to identify conflicting constraints
- Helps debug which constraints are causing infeasibility

## Current Model Characteristics

### Decision Variables
- `x[r,s,p,c]`: Binary - whether rake r from stockyard s carries product p to customer c
- `y[r,s,p,c]`: Continuous - quantity (tonnes) transported
- `w[r,s,p,c]`: Integer - number of wagons used
- `slack[c,p]`: Continuous - unmet demand (with penalty)

### Constraints
1. **Demand (Soft)**: `delivered + slack >= demand` (allows partial fulfillment)
2. **Stockyard Availability**: Cannot exceed available quantities
3. **Rake Capacity**: Wagons per rake ≤ rake capacity
4. **Wagon Availability**: Cannot exceed available wagons (by type)
5. **Quantity-Wagon (Upper Bound)**: `quantity <= wagons * capacity_per_wagon`
6. **Binary Linking**: If x=0, then y=0 and w=0

### Objective
Minimize: `transport_cost + loading_cost + priority_penalty`
- Transport cost: Distance-based
- Loading cost: Product-specific per wagon
- Priority penalty: Higher penalty for unmet high-priority demand

## How to Use

1. **Run feasibility check first**:
   ```python
   optimizer = RakeFormationOptimizer()
   optimizer.check_feasibility()
   ```

2. **Build and solve**:
   ```python
   optimizer.build_model()
   optimizer.optimize()
   ```

3. **If still infeasible**, check the IIS output to identify conflicting constraints.

## Next Steps if Still Infeasible

1. **Adjust data generation**: Increase stockyard product availability or reduce customer demands
2. **Increase wagon availability**: Generate more wagons at stockyards
3. **Relax constraints further**: Make wagon availability constraints soft (with slack)
4. **Check data consistency**: Ensure all products have compatible wagons available

## Notes

- The model now allows partial fulfillment of demand (with penalty)
- Wagon utilization is not strictly enforced (only upper bound)
- The objective function will naturally prefer efficient solutions
- High-priority customers get higher penalty for unmet demand, so their demands are prioritized

