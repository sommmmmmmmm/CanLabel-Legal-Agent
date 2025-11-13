"""STEP 9: Added Sugars Format Check"""
import sys, json
from pathlib import Path
from typing import Dict
from datetime import datetime

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from tools.added_sugars_breakdown import AddedSugarsBreakdown

def execute(converted_data: Dict, output_dir: Path) -> Dict:
    print(f"\n{'='*70}")
    print(f"STEP 9/10: Added Sugars Format Check")
    print(f"{'='*70}")
    
    breakdown = AddedSugarsBreakdown()
    label_data = converted_data.get('converted_data', {})
    result = breakdown.process(label_data)
    
    print(f"   오류: {len(result.get('errors', []))}개")
    print(f"   경고: {len(result.get('warnings', []))}개")
    
    output_data = {
        "timestamp": datetime.now().isoformat(),
        "result": result,
        "converted_data": converted_data
    }
    
    with open(output_dir / "step9_sugars_checked.json", 'w', encoding='utf-8') as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 저장: {output_dir}/step9_sugars_checked.json")
    return output_data

