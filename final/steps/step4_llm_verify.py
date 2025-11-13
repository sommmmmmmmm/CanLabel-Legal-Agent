"""STEP 4: LLM Warning Verification"""
import sys, json
from pathlib import Path
from typing import Dict
from datetime import datetime

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from agents.warning_verification_agent import WarningVerificationAgent

async def execute(step3_data: Dict, output_dir: Path) -> Dict:
    print(f"\n{'='*70}")
    print(f"STEP 4/10: LLM Warning Verification")
    print(f"{'='*70}")
    
    warnings = step3_data['validation_result'].get('warnings', [])
    
    if not warnings:
        print("   ✅ 검증할 경고 없음")
        return {
            "timestamp": datetime.now().isoformat(),
            "product_name": step3_data['product_name'],
            "total_warnings": 0,
            "verification_result": {"verified_warnings": []},
            "step3_data": step3_data
        }
    
    agent = WarningVerificationAgent(llm_model="gpt-4o-mini", cache_enabled=True)
    result = await agent.verify_warnings(warnings=warnings, product_type=step3_data.get('product_type', 'Food Product'))
    
    print(f"   검증 완료: {result['total_warnings']}개")
    stats = result.get('stats', {})
    print(f"   VALID: {stats.get('verified_valid', 0)}개, TYPO: {stats.get('verified_typo', 0)}개")
    
    output_data = {
        "timestamp": datetime.now().isoformat(),
        "product_name": step3_data['product_name'],
        "product_type": step3_data.get('product_type', 'N/A'),
        "total_warnings": result['total_warnings'],
        "verification_result": result,
        "original_data": step3_data
    }
    
    with open(output_dir / "step4_warning_verified.json", 'w', encoding='utf-8') as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 저장: {output_dir}/step4_warning_verified.json")
    return output_data

