"""STEP 8: Nutrition Calculation Validation"""
import sys, json
from pathlib import Path
from typing import Dict
from datetime import datetime

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from tools.nutrition_calculation import NutritionCalculationValidator

def execute(converted_data: Dict, output_dir: Path) -> Dict:
    print(f"\n{'='*70}")
    print(f"STEP 8/10: Nutrition Calculation Validation")
    print(f"{'='*70}")
    
    validator = NutritionCalculationValidator()
    label_data = converted_data.get('converted_data', {})
    result = validator.validate(label_data)
    
    print(f"   오류: {len(result.get('errors', []))}개")
    print(f"   경고: {len(result.get('warnings', []))}개")
    
    output_data = {
        "timestamp": datetime.now().isoformat(),
        "result": result,
        "converted_data": converted_data
    }
    
    with open(output_dir / "step8_calculation_validated.json", 'w', encoding='utf-8') as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 저장: {output_dir}/step8_calculation_validated.json")
    return output_data

