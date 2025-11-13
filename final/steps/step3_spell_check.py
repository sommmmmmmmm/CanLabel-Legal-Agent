"""STEP 3: Spell Check (Dictionary-based)"""
import sys, json
from pathlib import Path
from typing import Dict
from datetime import datetime

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from agents.old.spell_checker_agent import HybridSpellChecker

async def execute(parsed_data: Dict, dictionary: Dict, output_dir: Path) -> Dict:
    print(f"\n{'='*70}")
    print(f"STEP 3/10: Spell Check (Dictionary)")
    print(f"{'='*70}")
    
    spell_checker = HybridSpellChecker(use_llm_fallback=False, cache_enabled=True)
    
    # 사전 로드
    spell_checker.dictionary_checker.VALID_INGREDIENTS.update(dictionary['ingredients'])
    spell_checker.dictionary_checker.VALID_ALLERGENS.update(dictionary['allergens'])
    spell_checker.dictionary_checker.NUTRITION_TERMS.update(dictionary['nutrition_terms'])
    spell_checker.dictionary_checker.full_dictionary.update(dictionary['ingredients'])
    spell_checker.dictionary_checker.full_dictionary.update(dictionary['allergens'])
    spell_checker.dictionary_checker.full_dictionary.update(dictionary['nutrition_terms'])
    
    ingredients = parsed_data['structured_data'].get('ingredients', [])
    label_data = {
        "product_name": parsed_data['product_name'],
        "ingredients": ingredients,
        "nutrition_info": {"nutrients": {}}
    }
    
    result = await spell_checker.check(label_data)
    
    print(f"   경고: {result['total_warnings']}개")
    
    output_data = {
        "timestamp": datetime.now().isoformat(),
        "product_name": parsed_data['product_name'],
        "product_type": parsed_data['structured_data'].get('product_type', 'N/A'),
        "validation_result": result,
        "original_ingredients": ingredients,
        "structured_data": parsed_data['structured_data']
    }
    
    with open(output_dir / "step3_spell_checked.json", 'w', encoding='utf-8') as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 저장: {output_dir}/step3_spell_checked.json")
    return output_data

