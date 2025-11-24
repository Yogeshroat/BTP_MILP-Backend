"""
SAIL Bokaro - Main Script to Run Data Generation and Optimization
This script:
1. Generates all entity datasets
2. Runs MILP optimization
3. Generates optimal rake formation plan
"""

from src.MILP_Rake_Former.data_appender.entity_data_generator import export_entity_datasets
from src.MILP_Rake_Former.MILP_optimizer.milp_rake_optimizer import RakeFormationOptimizer


def main():
    """Main execution function"""
    print("="*80)
    print("SAIL BOKARO - COMPLETE RAKE FORMATION OPTIMIZATION PIPELINE")
    print("="*80)
    
    # Step 1: Generate entity datasets
    print("\n" + "="*80)
    print("STEP 1: GENERATING ENTITY DATASETS")
    print("="*80)
    
    try:
        entity_data = export_entity_datasets(output_dir='data_appender/entity_datasets')
        print("\n✓ Entity datasets generated successfully")
    except Exception as e:
        print(f"\n❌ Error generating entity datasets: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # Step 2: Run optimization
    print("\n" + "="*80)
    print("STEP 2: RUNNING MILP OPTIMIZATION")
    print("="*80)
    
    try:
        optimizer = RakeFormationOptimizer(data_dir='data_appender/entity_datasets')
        optimizer.build_model()
        success = optimizer.optimize()
        
        if success:
            solution_df, summary = optimizer.generate_plan('optimal_rake_plan.csv')
            
            print("\n" + "="*80)
            print("OPTIMIZATION COMPLETE!")
            print("="*80)
            print("\n📁 Output Files:")
            print("  - optimal_rake_plan.csv (Detailed allocation plan)")
            print("  - optimal_rake_plan_summary.json (Summary statistics)")
            print("\n📊 Key Results:")
            print(f"  - Total Cost: ₹{summary['total_cost']:,.2f}")
            print(f"  - Rakes Used: {summary['total_rakes_used']}")
            print(f"  - Wagons Used: {summary['total_wagons_used']}")
            print(f"  - Customers Served: {summary['customers_served']}")
        else:
            print("\n❌ Optimization failed. Please check the model and constraints.")
            
    except Exception as e:
        print(f"\n❌ Error during optimization: {e}")
        import traceback
        traceback.print_exc()
        return
    
    print("\n" + "="*80)
    print("PIPELINE COMPLETE!")
    print("="*80)


if __name__ == "__main__":
    main()

