"""STEP 6: Unit Conversion"""
import sys, json
from pathlib import Path
from typing import Dict
from datetime import datetime

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from tools.unit_conversion import UnitConversionAgent

def execute(parsed_data: Dict, output_dir: Path) -> Dict:
    print(f"\n{'='*70}")
    print(f"STEP 6/10: Unit Conversion")
    print(f"{'='*70}")
    
    agent = UnitConversionAgent()
    
    # 영양소 데이터 형식 변환 (dict → string)
    nutrition_facts = parsed_data['structured_data'].get('nutrition_facts', {})
    nutrients = nutrition_facts.get('nutrients', {})
    
    # unit_conversion이 기대하는 형식으로 변환
    converted_nutrients = {}
    for nutrient_name, nutrient_data in nutrients.items():
        if isinstance(nutrient_data, dict):
            # dict 형식: {"amount": "0g", "daily_value": "0%"}
            converted_nutrients[nutrient_name] = nutrient_data.get('amount', '')
        else:
            # 이미 string 형식
            converted_nutrients[nutrient_name] = nutrient_data
    
    label_data = {
        "product_name": parsed_data['product_name'],
        "nutrition_info": {
            **nutrition_facts,
            "nutrients": converted_nutrients  # 변환된 형식 사용
        },
        "serving_info": {
            "serving_size": nutrition_facts.get('serving_size'),
            "servings_per_container": nutrition_facts.get('servings_per_container')
        }
    }
    
    result = agent.convert(label_data)
    
    # ConversionResult 객체의 속성 직접 접근
    print(f"   변환: {len(result.conversions)}개")
    print(f"   경고: {len(result.warnings)}개")
    
    output_data = result.to_dict()
    output_data['timestamp'] = datetime.now().isoformat()
    output_data['original_data'] = parsed_data
    
    with open(output_dir / "step6_unit_converted.json", 'w', encoding='utf-8') as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 저장: {output_dir}/step6_unit_converted.json")
    return output_data

