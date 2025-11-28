"""Script to download all API data to local files for debugging and analysis"""
import requests
import json
import os
import logging
from datetime import datetime
from typing import Dict, Any, List
from config import BASE_URL, ENDPOINTS

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class APIDataDownloader:
    """Downloads and saves all API data for analysis"""
    
    def __init__(self, base_url: str = BASE_URL, output_dir: str = "api_data_dump"):
        self.base_url = base_url
        self.output_dir = output_dir
        self.session = requests.Session()
        self.download_time = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Create output directory
        self.full_output_dir = os.path.join(output_dir, self.download_time)
        os.makedirs(self.full_output_dir, exist_ok=True)
        
    def download_all_data(self):
        """Download data from all endpoints"""
        logger.info(f"Starting API data download to: {self.full_output_dir}")
        
        results = {
            'download_info': {
                'timestamp': self.download_time,
                'base_url': self.base_url,
                'total_endpoints': len(ENDPOINTS),
                'successful_downloads': 0,
                'failed_downloads': 0
            },
            'endpoints': {}
        }
        
        for name, endpoint in ENDPOINTS.items():
            logger.info(f"Downloading: {name} -> {endpoint}")
            
            endpoint_result = self._download_endpoint(name, endpoint)
            results['endpoints'][name] = endpoint_result
            
            if endpoint_result['status'] == 'success':
                results['download_info']['successful_downloads'] += 1
            else:
                results['download_info']['failed_downloads'] += 1
        
        # Save summary
        self._save_summary(results)
        logger.info(f"Download complete: {results['download_info']['successful_downloads']} successful, {results['download_info']['failed_downloads']} failed")
        
        return results
    
    def _download_endpoint(self, endpoint_name: str, endpoint_path: str) -> Dict[str, Any]:
        """Download data from a single endpoint"""
        result = {
            'endpoint_name': endpoint_name,
            'endpoint_path': endpoint_path,
            'url': f"{self.base_url}{endpoint_path}",
            'status': 'unknown',
            'timestamp': datetime.now().isoformat(),
            'file_path': None,
            'data_sample': None,
            'error': None
        }
        
        try:
            # Make API request
            response = self.session.get(result['url'], timeout=30)
            response.raise_for_status()
            
            # Parse JSON response
            data = response.json()
            
            # Save to file
            filename = f"{endpoint_name.replace('/', '_')}.json"
            file_path = os.path.join(self.full_output_dir, filename)
            
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            
            result['status'] = 'success'
            result['file_path'] = file_path
            result['http_status'] = response.status_code
            result['content_type'] = response.headers.get('content-type', 'unknown')
            result['data_sample'] = self._get_data_sample(data)
            result['data_structure'] = self._analyze_data_structure(data)
            
            logger.info(f"✅ Success: {endpoint_name} -> {file_path}")
            
        except requests.exceptions.RequestException as e:
            result['status'] = 'failed'
            result['error'] = f"Request failed: {str(e)}"
            logger.error(f"❌ Failed: {endpoint_name} - {str(e)}")
            
        except json.JSONDecodeError as e:
            result['status'] = 'failed'
            result['error'] = f"JSON decode failed: {str(e)}"
            logger.error(f"❌ JSON Error: {endpoint_name} - {str(e)}")
            
        except Exception as e:
            result['status'] = 'failed'
            result['error'] = f"Unexpected error: {str(e)}"
            logger.error(f"❌ Unexpected: {endpoint_name} - {str(e)}")
        
        return result
    
    def _get_data_sample(self, data: Any, max_sample_size: int = 3) -> Any:
        """Extract a sample of the data for analysis"""
        if isinstance(data, list):
            return data[:max_sample_size] if len(data) > max_sample_size else data
        elif isinstance(data, dict):
            # For dicts, return first few key-value pairs
            sample = {}
            for i, (key, value) in enumerate(data.items()):
                if i >= max_sample_size:
                    break
                sample[key] = value
            return sample
        else:
            return data
    
    def _analyze_data_structure(self, data: Any) -> Dict[str, Any]:
        """Analyze the structure of the returned data"""
        analysis = {
            'data_type': type(data).__name__,
            'size': None,
            'keys_or_length': None,
            'sample_structure': None
        }
        
        if isinstance(data, list):
            analysis['size'] = len(data)
            analysis['keys_or_length'] = f"list with {len(data)} items"
            if data:
                analysis['sample_structure'] = self._analyze_data_structure(data[0])
                
        elif isinstance(data, dict):
            analysis['size'] = len(data)
            analysis['keys_or_length'] = list(data.keys())
            if data:
                first_key = next(iter(data.keys()))
                analysis['sample_structure'] = {
                    'first_key': first_key,
                    'first_value_type': type(data[first_key]).__name__
                }
        
        return analysis
    
    def _save_summary(self, results: Dict[str, Any]):
        """Save a summary of all downloads"""
        summary_file = os.path.join(self.full_output_dir, "DOWNLOAD_SUMMARY.json")
        
        # Create a clean summary for JSON serialization
        clean_summary = {
            'download_info': results['download_info'],
            'endpoints': {}
        }
        
        for endpoint_name, endpoint_result in results['endpoints'].items():
            # Remove the actual data sample to keep summary clean
            clean_result = {k: v for k, v in endpoint_result.items() if k != 'data_sample'}
            clean_summary['endpoints'][endpoint_name] = clean_result
        
        with open(summary_file, 'w', encoding='utf-8') as f:
            json.dump(clean_summary, f, indent=2, ensure_ascii=False)
        
        # Also create a human-readable report
        self._create_human_readable_report(results)
    
    def _create_human_readable_report(self, results: Dict[str, Any]):
        """Create a human-readable HTML report"""
        html_file = os.path.join(self.full_output_dir, "API_DATA_REPORT.html")
        
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>API Data Download Report</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; }}
                .success {{ color: green; }}
                .failed {{ color: red; }}
                .endpoint {{ margin: 10px 0; padding: 10px; border-left: 4px solid #ccc; }}
                .success-endpoint {{ border-left-color: green; background: #f0fff0; }}
                .failed-endpoint {{ border-left-color: red; background: #fff0f0; }}
                table {{ border-collapse: collapse; width: 100%; }}
                th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
                th {{ background-color: #f2f2f2; }}
            </style>
        </head>
        <body>
            <h1>API Data Download Report</h1>
            <p><strong>Timestamp:</strong> {results['download_info']['timestamp']}</p>
            <p><strong>Base URL:</strong> {results['download_info']['base_url']}</p>
            <p><strong>Results:</strong> 
                <span class="success">{results['download_info']['successful_downloads']} successful</span>, 
                <span class="failed">{results['download_info']['failed_downloads']} failed</span>
            </p>
            
            <h2>Endpoint Details</h2>
            <table>
                <tr>
                    <th>Endpoint</th>
                    <th>Status</th>
                    <th>File</th>
                    <th>Data Structure</th>
                    <th>Error</th>
                </tr>
        """
        
        for endpoint_name, endpoint_result in results['endpoints'].items():
            status_class = "success" if endpoint_result['status'] == 'success' else "failed"
            file_link = f"<a href='./{os.path.basename(endpoint_result['file_path'])}'>{os.path.basename(endpoint_result['file_path'])}</a>" if endpoint_result['file_path'] else "N/A"
            data_structure = str(endpoint_result.get('data_structure', {}).get('keys_or_length', 'N/A'))
            error = endpoint_result.get('error', 'None')
            
            html_content += f"""
                <tr>
                    <td>{endpoint_name}</td>
                    <td class="{status_class}">{endpoint_result['status']}</td>
                    <td>{file_link}</td>
                    <td>{data_structure}</td>
                    <td>{error}</td>
                </tr>
            """
        
        html_content += """
            </table>
            
            <h2>Data Quality Analysis</h2>
            <h3>Baseline Schedule Analysis</h3>
            <div id="baseline-analysis">
                <!-- This would be populated by JavaScript analyzing the actual data -->
                <p>Run the analysis script to see detailed data quality report.</p>
            </div>
            
            <script>
                // Simple analysis of the baseline data
                fetch('baseline_plan.json')
                    .then(response => response.json())
                    .then(data => {{
                        let analysis = document.getElementById('baseline-analysis');
                        if (data && data.schedule) {{
                            let tasks = data.schedule;
                            let corrupted = tasks.filter(task => 
                                task.quantity === 0 || 
                                task.source_stockyard === 'UNKNOWN' ||
                                task.start_time === 0
                            ).length;
                            
                            analysis.innerHTML = `
                                <p>Total Tasks: ${tasks.length}</p>
                                <p>Corrupted Tasks: ${corrupted}</p>
                                <p>Corruption Rate: ${(corrupted/tasks.length*100).toFixed(1)}%</p>
                                <p>Sample Task: ${JSON.stringify(tasks[0] || 'No tasks')}</p>
                            `;
                        }}
                    }})
                    .catch(error => {{
                        document.getElementById('baseline-analysis').innerHTML = 
                            '<p>Could not analyze baseline data: ' + error + '</p>';
                    }});
            </script>
        </body>
        </html>
        """
        
        with open(html_file, 'w', encoding='utf-8') as f:
            f.write(html_content)

def analyze_corrupted_data():
    """Analyze downloaded data for corruption patterns"""
    downloader = APIDataDownloader()
    results = downloader.download_all_data()
    
    # Special analysis for baseline data
    baseline_file = os.path.join(downloader.full_output_dir, "baseline_plan.json")
    if os.path.exists(baseline_file):
        with open(baseline_file, 'r') as f:
            baseline_data = json.load(f)
        
        print("\n" + "="*60)
        print("🔍 BASELINE DATA CORRUPTION ANALYSIS")
        print("="*60)
        
        if 'schedule' in baseline_data:
            tasks = baseline_data['schedule']
            print(f"Total tasks: {len(tasks)}")
            
            # Check for corruption patterns
            corrupted_tasks = []
            for i, task in enumerate(tasks):
                issues = []
                if task.get('quantity', 1) == 0:
                    issues.append("quantity=0")
                if task.get('source_stockyard') == 'UNKNOWN':
                    issues.append("source=UNKNOWN")
                if task.get('destination_customer') == 'UNKNOWN':
                    issues.append("destination=UNKNOWN")
                if task.get('start_time') == 0:
                    issues.append("start_time=0")
                
                if issues:
                    corrupted_tasks.append((i, task, issues))
            
            print(f"Corrupted tasks: {len(corrupted_tasks)}/{len(tasks)}")
            print(f"Corruption rate: {len(corrupted_tasks)/len(tasks)*100:.1f}%")
            
            if corrupted_tasks:
                print("\nCorruption examples:")
                for i, task, issues in corrupted_tasks[:3]:  # Show first 3
                    print(f"  Task {i}: {issues}")
                    print(f"    Data: {task}")
        
        else:
            print("❌ No 'schedule' key in baseline data")
            print(f"Available keys: {list(baseline_data.keys())}")
    
    return results

def main():
    """Main function to run the download and analysis"""
    print("🚀 API Data Downloader")
    print("=" * 50)
    
    # Download all data
    results = analyze_corrupted_data()
    
    # Print summary
    print("\n" + "="*50)
    print("📊 DOWNLOAD SUMMARY")
    print("="*50)
    
    download_info = results['download_info']
    print(f"Timestamp: {download_info['timestamp']}")
    print(f"Base URL: {download_info['base_url']}")
    print(f"Successful: {download_info['successful_downloads']}/{download_info['total_endpoints']}")
    print(f"Failed: {download_info['failed_downloads']}/{download_info['total_endpoints']}")
    
    # Show failed endpoints
    failed_endpoints = [
        name for name, result in results['endpoints'].items() 
        if result['status'] == 'failed'
    ]
    
    if failed_endpoints:
        print(f"\n❌ Failed endpoints: {', '.join(failed_endpoints)}")
    
    print(f"\n📁 Data saved to: {results['endpoints']['baseline_plan'].get('file_path', 'Unknown')}")

if __name__ == "__main__":
    main()