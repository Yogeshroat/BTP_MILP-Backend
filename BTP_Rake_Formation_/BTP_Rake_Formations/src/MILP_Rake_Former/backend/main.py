from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd
import os
import socket
import json

app = FastAPI(title="Enhanced Rake Optimizer Backend")

# Allow frontend access (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -------------------------------------------------------------------
# Paths
# -------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
ENTITY_DATASETS_DIR = os.path.join(BASE_DIR, "..", "data_appender", "entity_datasets")

# Helper to get all available CSV files
def list_datasets():
    return [f for f in os.listdir(ENTITY_DATASETS_DIR) if f.endswith(".csv")]

# -------------------------------------------------------------------
# Root - Only show enhanced optimizer
# -------------------------------------------------------------------
@app.get("/")
def home():
    # Show IP automatically
    ip = socket.gethostbyname(socket.gethostname())

    # Check enhanced optimizer outputs
    enhanced_available = {
        "plan": os.path.exists(os.path.join(DATA_DIR, "enhanced_optimal_rake_plan.csv")),
        "summary": os.path.exists(os.path.join(DATA_DIR, "enhanced_optimal_rake_plan_summary.json")),
        "rake_allocations": os.path.exists(os.path.join(DATA_DIR, "enhanced_rake_allocations.csv")),
        "unplanned_orders": os.path.exists(os.path.join(DATA_DIR, "unplanned_orders.csv"))
    }

    return {
        "message": "Enhanced Rake Optimizer Backend is live!",
        "available_at": f"http://{ip}:8000",
        "datasets_available": list_datasets(),
        "enhanced_optimizer_available": enhanced_available,
        "features": "Multi-stockyard allocation with priority-based constraints"
    }

# -------------------------------------------------------------------
# ENHANCED Optimizer Outputs (ONLY THESE)
# -------------------------------------------------------------------
@app.get("/get-optimized-plan")
def get_optimized_plan():
    plan_path = os.path.join(DATA_DIR, "enhanced_optimal_rake_plan.csv")
    if not os.path.exists(plan_path):
        raise HTTPException(status_code=404, detail="No enhanced optimizer plan found. Run the enhanced optimizer first.")
    df = pd.read_csv(plan_path)
    return JSONResponse(content=df.to_dict(orient="records"))

@app.get("/get-summary")
def get_summary():
    summary_path = os.path.join(DATA_DIR, "enhanced_optimal_rake_plan_summary.json")
    if not os.path.exists(summary_path):
        raise HTTPException(status_code=404, detail="No enhanced summary file found. Run the enhanced optimizer first.")
    return FileResponse(summary_path, media_type="application/json")

@app.get("/download-plan")
def download_plan():
    plan_path = os.path.join(DATA_DIR, "enhanced_optimal_rake_plan.csv")
    if not os.path.exists(plan_path):
        raise HTTPException(status_code=404, detail="No enhanced optimizer plan file found.")
    return FileResponse(plan_path, media_type="text/csv", filename="enhanced_optimal_rake_plan.csv")

@app.get("/get-rake-allocations")
def get_rake_allocations():
    allocations_path = os.path.join(DATA_DIR, "enhanced_rake_allocations.csv")
    if not os.path.exists(allocations_path):
        raise HTTPException(status_code=404, detail="No rake allocations found.")
    df = pd.read_csv(allocations_path)
    return JSONResponse(content=df.to_dict(orient="records"))

@app.get("/get-unplanned-orders")
def get_unplanned_orders():
    unplanned_path = os.path.join(DATA_DIR, "unplanned_orders.csv")
    if not os.path.exists(unplanned_path):
        raise HTTPException(status_code=404, detail="No unplanned orders data found.")
    df = pd.read_csv(unplanned_path)
    return JSONResponse(content=df.to_dict(orient="records"))

# -------------------------------------------------------------------
# Enhanced Analytics Endpoints
# -------------------------------------------------------------------
@app.get("/get-priority-analytics")
def get_priority_analytics():
    """Get analytics on how different priority orders were handled"""
    try:
        summary_path = os.path.join(DATA_DIR, "enhanced_optimal_rake_plan_summary.json")
        if not os.path.exists(summary_path):
            raise HTTPException(status_code=404, detail="No enhanced summary data found.")

        with open(summary_path, 'r') as f:
            summary = json.load(f)

        # Get detailed plan for priority analysis
        plan_path = os.path.join(DATA_DIR, "enhanced_optimal_rake_plan.csv")
        if not os.path.exists(plan_path):
            raise HTTPException(status_code=404, detail="No enhanced plan data found.")

        df = pd.read_csv(plan_path)
        priority_analysis = {}

        if 'customer_priority' in df.columns:
            # Enhanced optimizer data
            for priority in sorted(df['customer_priority'].unique()):
                priority_data = df[df['customer_priority'] == priority]
                priority_analysis[f"priority_{priority}"] = {
                    "customers_served": int(priority_data['customer_id'].nunique()),
                    "total_quantity": float(priority_data['quantity_tonnes'].sum()),
                    "total_cost": float(priority_data['total_cost'].sum()),
                    "avg_distance": float(priority_data['distance_km'].mean()),
                    "allocations_count": len(priority_data)
                }

        summary["priority_analysis"] = priority_analysis
        return JSONResponse(content=summary)

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating analytics: {str(e)}")

@app.get("/get-multi-stockyard-analysis")
def get_multi_stockyard_analysis():
    """Analyze multi-stockyard usage patterns"""
    try:
        plan_path = os.path.join(DATA_DIR, "enhanced_optimal_rake_plan.csv")
        if not os.path.exists(plan_path):
            raise HTTPException(status_code=404, detail="Enhanced optimizer data required for this analysis.")

        df = pd.read_csv(plan_path)

        # Count stockyards per customer
        customer_stockyards = df.groupby('customer_id')['cmo_stockyard_location_id'].nunique()

        analysis = {
            "total_customers": int(customer_stockyards.count()),
            "single_stockyard_customers": int((customer_stockyards == 1).sum()),
            "multi_stockyard_customers": int((customer_stockyards > 1).sum()),
            "max_stockyards_per_customer": int(customer_stockyards.max()),
            "avg_stockyards_per_customer": float(customer_stockyards.mean()),
            "stockyard_usage_distribution": customer_stockyards.value_counts().to_dict()
        }

        # Add priority breakdown for multi-stockyard usage
        if 'customer_priority' in df.columns:
            multi_stockyard_customers = customer_stockyards[customer_stockyards > 1].index
            multi_priority_analysis = df[df['customer_id'].isin(multi_stockyard_customers)].groupby('customer_priority')['customer_id'].nunique().to_dict()
            analysis["multi_stockyard_by_priority"] = multi_priority_analysis

        return JSONResponse(content=analysis)

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error in multi-stockyard analysis: {str(e)}")

@app.get("/get-wagon-type-analysis")
def get_wagon_type_analysis():
    """Analyze wagon type usage across the plan"""
    try:
        plan_path = os.path.join(DATA_DIR, "enhanced_optimal_rake_plan.csv")
        if not os.path.exists(plan_path):
            raise HTTPException(status_code=404, detail="No enhanced optimizer plan found.")

        df = pd.read_csv(plan_path)

        wagon_analysis = {}
        total_wagons = 0

        for _, row in df.iterrows():
            if pd.notna(row.get('wagons_by_type', '')):
                try:
                    wagon_data = json.loads(row['wagons_by_type'])
                    for wagon_type, count in wagon_data.items():
                        wagon_analysis[wagon_type] = wagon_analysis.get(wagon_type, 0) + count
                        total_wagons += count
                except:
                    continue

        # Calculate percentages
        if total_wagons > 0:
            for wagon_type in wagon_analysis:
                wagon_analysis[wagon_type] = {
                    "count": wagon_analysis[wagon_type],
                    "percentage": round((wagon_analysis[wagon_type] / total_wagons) * 100, 2)
                }

        return JSONResponse(content={
            "total_wagons": total_wagons,
            "wagon_type_breakdown": wagon_analysis
        })

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error in wagon type analysis: {str(e)}")

# -------------------------------------------------------------------
# Entity Dataset Endpoints
# -------------------------------------------------------------------
@app.get("/datasets")
def get_all_datasets():
    """List all available dataset files"""
    files = list_datasets()
    return {"datasets": files}

@app.get("/datasets/{dataset_name}")
def get_dataset(dataset_name: str):
    """Return a specific dataset as JSON (from entity_datasets)"""
    file_path = os.path.join(ENTITY_DATASETS_DIR, f"{dataset_name}.csv")

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"Dataset {dataset_name} not found")

    df = pd.read_csv(file_path)
    return JSONResponse(content=df.to_dict(orient="records"))

# -------------------------------------------------------------------
# Dataset endpoints
# -------------------------------------------------------------------

@app.get("/api/rake-summary-manifest-json")
async def get_rake_summary_manifest_json():
    """
    Get the rake summary manifest data from the JSON file generated by the LNS optimizer
    """
    json_file_path = r"C:\Users\divya\OneDrive\Desktop\BTP_MILP-Backend\BTP_Rake_Formation_\BTP_Rake_Formations\src\MILP_Rake_Former\LNS_optimizer\LNS_optimizer_output\rake_summary_manifest.json"

    if not os.path.exists(json_file_path):
        raise HTTPException(status_code=404, detail="Rake summary manifest JSON file not found")

    try:
        with open(json_file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return JSONResponse(content=data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading rake summary manifest JSON: {str(e)}")

@app.get("/customers")
def get_customers():
    return get_dataset("customers")

@app.get("/customer_products")
def get_customer_products():
    return get_dataset("customer_products")

@app.get("/stockyard_products")
def get_stockyard_products():
    return get_dataset("stockyard_products")

@app.get("/stockyard_locations")
def get_stockyard_locations():
    return get_dataset("stockyard_locations")

@app.get("/stockyard_customer_distances")
def get_stockyard_customer_distances():
    return get_dataset("stockyard_customer_distances")

@app.get("/bokaro_stockyard_distances")
def get_bokaro_stockyard_distances():
    return get_dataset("bokaro_stockyard_distances")

@app.get("/customer_priority")
def get_customer_priority():
    return get_dataset("customer_priority")

@app.get("/stockyard_replenishment")
def get_stockyard_replenishment():
    return get_dataset("stockyard_replenishment")

@app.get("/product_wagon_compatibility")
def get_product_wagon_compatibility():
    return get_dataset("product_wagon_compatibility")

# -------------------------------------------------------------------
# System Status Endpoint
# -------------------------------------------------------------------
@app.get("/system-status")
def system_status():
    """Check system status and data availability"""
    status = {
        "backend": "running",
        "data_directory": DATA_DIR,
        "entity_datasets_directory": ENTITY_DATASETS_DIR,
        "directories_exist": {
            "data_dir": os.path.exists(DATA_DIR),
            "entity_datasets_dir": os.path.exists(ENTITY_DATASETS_DIR)
        },
        "enhanced_optimizer_outputs": {
            "plan": os.path.exists(os.path.join(DATA_DIR, "enhanced_optimal_rake_plan.csv")),
            "summary": os.path.exists(os.path.join(DATA_DIR, "enhanced_optimal_rake_plan_summary.json")),
            "rake_allocations": os.path.exists(os.path.join(DATA_DIR, "enhanced_rake_allocations.csv")),
            "unplanned_orders": os.path.exists(os.path.join(DATA_DIR, "unplanned_orders.csv"))
        },
        "entity_datasets_count": len(list_datasets())
    }

    return JSONResponse(content=status)

# -------------------------------------------------------------------
# Auto IP print when running
# -------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    ip = socket.gethostbyname(socket.gethostname())
    print(f"✅ Enhanced Rake Optimizer API running at: http://{ip}:8000")
    print(f"📊 Available endpoints:")
    print(f"   - /get-optimized-plan (Enhanced)")
    print(f"   - /get-summary (Enhanced)")
    print(f"   - /get-rake-allocations")
    print(f"   - /get-unplanned-orders")
    print(f"   - /get-priority-analytics")
    print(f"   - /get-multi-stockyard-analysis")
    print(f"   - /get-wagon-type-analysis")
    print(f"   - /system-status")
    uvicorn.run(app, host="0.0.0.0", port=8000)