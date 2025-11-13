"""
STEP 2: Dictionary Loading
FDA 용어 사전 로드
"""

import sys
import json
from pathlib import Path
from typing import Dict
from datetime import datetime

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from dictionary_loader import DictionaryLoader


def execute(output_dir: Path) -> Dict:
    """STEP 2: Dictionary 로드"""
    print(f"\n{'='*70}")
    print(f"STEP 2/10: Dictionary Loading")
    print(f"{'='*70}")
    
    loader = DictionaryLoader(
        data_dir=str(project_root / "data"),
        cache_dir=str(project_root / ".cache")
    )
    
    dictionary = loader.load_dictionary_from_pdfs(use_cache=True)
    
    print(f"   성분: {len(dictionary['ingredients'])}개")
    print(f"   알레르겐: {len(dictionary['allergens'])}개")
    print(f"   영양소 용어: {len(dictionary['nutrition_terms'])}개")
    
    dict_export = {
        "ingredients": sorted(list(dictionary['ingredients'])),
        "allergens": sorted(list(dictionary['allergens'])),
        "nutrition_terms": sorted(list(dictionary['nutrition_terms'])),
        "stats": {
            "total_ingredients": len(dictionary['ingredients']),
            "total_allergens": len(dictionary['allergens']),
            "total_nutrition_terms": len(dictionary['nutrition_terms']),
            "generated_at": datetime.now().isoformat()
        }
    }
    
    output_file = output_dir / "step2_dictionary.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(dict_export, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 저장: {output_file}")
    
    return dictionary

