"""STEP 5: Legal Reference Verification"""
import sys, json
from pathlib import Path
from typing import Dict

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from agents.legal_verification_agent import LegalVerificationAgent
from agents.legal_reference_agent import HTMLRAGValidator

def execute(step4_data: Dict, output_dir: Path) -> Dict:
    print(f"\n{'='*70}")
    print(f"STEP 5/10: Legal Reference Verification (RAG 활성화)")
    print(f"{'='*70}")
    
    # RAG Agent 초기화
    try:
        print("🔍 RAG 시스템 초기화 중...")
        rag_agent = HTMLRAGValidator(chromadb_path="data/chromadb")
        agent = LegalVerificationAgent(use_rag=True, rag_agent=rag_agent)
        print("✅ RAG 활성화 완료\n")
    except Exception as e:
        print(f"⚠️ RAG 초기화 실패: {e}")
        print("   Fallback: 하드코딩된 매핑 사용\n")
        agent = LegalVerificationAgent(use_rag=False)
    
    result = agent.verify_legal_references(step4_data)
    
    verified_items = result['legal_verification']['verified_items']
    with_legal = sum(1 for item in verified_items if item.get('legal_references', {}).get('found'))
    stats = result['legal_verification']['stats']
    
    print(f"   법적 근거 발견: {with_legal}개")
    print(f"   RAG 조회: {stats['rag_lookups']}회")
    print(f"   매핑 조회: {stats['mapping_lookups']}회")
    
    with open(output_dir / "step5_legal_references.json", 'w', encoding='utf-8') as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 저장: {output_dir}/step5_legal_references.json")
    return result

