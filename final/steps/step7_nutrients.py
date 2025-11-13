"""STEP 7: Required Nutrients Check"""
import sys, json
from pathlib import Path
from typing import Dict
from datetime import datetime

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from tools.required_nutrients_checker import RequiredNutrientsChecker

def execute(converted_data: Dict, output_dir: Path) -> Dict:
    print(f"\n{'='*70}")
    print(f"STEP 7/10: Required Nutrients Check")
    print(f"{'='*70}")
    
    checker = RequiredNutrientsChecker()
    label_data = converted_data.get('converted_data', {})
    result = checker.validate(label_data)  # check → validate
    
    print(f"   필수 영양소: {len(result.get('present', []))}개 존재")
    print(f"   누락: {len(result.get('missing', []))}개")
    
    output_data = {
        "timestamp": datetime.now().isoformat(),
        "result": result,
        "converted_data": converted_data
    }
    
    with open(output_dir / "step7_nutrients_checked.json", 'w', encoding='utf-8') as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 저장: {output_dir}/step7_nutrients_checked.json")
    return output_data

