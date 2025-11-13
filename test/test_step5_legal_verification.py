#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
STEP 5: Legal Verification
step4_warning_verified.json → Legal Verification Agent → step5_legal_references.json

법적 근거 검증:
- LLM이 언급한 FDA 규정 번호 추출
- 실제 문서에서 해당 규정 확인 (RAG 또는 매핑)
- 법적 근거 포함한 최종 검증 결과 생성
"""

import os
import sys
import json
from pathlib import Path
from datetime import datetime

# 프로젝트 루트 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from agents.legal_verification_agent import LegalVerificationAgent


def print_step(title: str):
    """단계 출력"""
    print("\n" + "="*70)
    print(f"{title}")
    print("="*70)


def save_json(data: dict, file_path: str):
    """JSON 파일 저장"""
    output_path = Path(file_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 저장 완료: {file_path}")


def step5_legal_verification():
    """
    STEP 5: 법적 참조 검증
    
    입력: test_output/step4_warning_verified.json
    출력: test_output/step5_legal_references.json
    """
    print_step("STEP 5: 법적 참조 검증 (Legal Verification)")
    
    # step4 파일 로드
    step4_file = project_root / "test_output" / "step4_warning_verified.json"
    
    if not step4_file.exists():
        print(f"❌ step4 파일을 찾을 수 없습니다: {step4_file}")
        print(f"   먼저 test_full_pipeline.py를 실행하세요.")
        return None
    
    print(f"📥 입력 파일: {step4_file}")
    
    with open(step4_file, 'r', encoding='utf-8') as f:
        step4_data = json.load(f)
    
    # 검증 항목 확인
    verified_warnings = step4_data.get('verification_result', {}).get('verified_warnings', [])
    
    print(f"\n📊 step4 요약:")
    print(f"   제품명: {step4_data.get('product_name')}")
    print(f"   검증 항목: {len(verified_warnings)}개")
    
    # 각 항목의 LLM reasoning 출력
    print(f"\n📝 LLM 검증 내용:")
    for i, item in enumerate(verified_warnings, 1):
        llm_ver = item.get('llm_verification', {})
        reasoning = llm_ver.get('reasoning', 'N/A')
        print(f"   {i}. {item.get('original')}")
        print(f"      → {reasoning[:80]}...")
    
    # Legal Verification Agent 초기화
    print(f"\n⚙️ Legal Verification Agent 초기화 중...")
    print(f"   모드: 매핑 기반 (RAG 비활성화)")
    
    agent = LegalVerificationAgent(
        use_rag=False  # 현재는 매핑만 사용 (추후 RAG 연동 가능)
    )
    
    # 법적 검증 실행
    print(f"\n🔍 법적 참조 검증 시작...")
    result = agent.verify_legal_references(step4_data)
    
    # 결과 출력
    print(f"\n📊 검증 결과:")
    
    verified_items = result['legal_verification']['verified_items']
    
    for i, item in enumerate(verified_items, 1):
        print(f"\n   [{i}] {item.get('original')}")
        
        legal_refs = item.get('legal_references', {})
        
        if legal_refs.get('found'):
            print(f"       ✅ 법적 근거 발견")
            cfr_codes = legal_refs.get('cfr_codes', [])
            print(f"       CFR 코드: {', '.join(cfr_codes)}")
            
            for detail in legal_refs.get('details', []):
                print(f"\n       📜 {detail.get('cfr_code')}")
                print(f"          제목: {detail.get('title')}")
                
                if 'summary' in detail:
                    summary = detail['summary']
                    print(f"          요약: {summary}")
                
                if 'key_points' in detail and detail['key_points']:
                    print(f"          주요 내용:")
                    for point in detail['key_points'][:2]:  # 처음 2개만
                        print(f"            - {point}")
        else:
            print(f"       ℹ️ 법적 근거 미언급 (일반적인 FDA 승인 용어)")
    
    # 통계
    stats = result['legal_verification']['stats']
    print(f"\n📈 통계:")
    print(f"   검증 항목: {stats.get('total_items')}개")
    print(f"   CFR 참조 발견: {stats.get('cfr_references_found')}개")
    print(f"   매핑 조회: {stats.get('mapping_lookups')}회")
    print(f"   RAG 조회: {stats.get('rag_lookups')}회")
    
    # 결과 저장
    output_file = project_root / "test_output" / "step5_legal_references.json"
    save_json(result, str(output_file))
    
    return result


def main():
    """메인 실행 함수"""
    print("\n" + "⚖️"*35)
    print(" STEP 5: 법적 참조 검증")
    print("⚖️"*35)
    print(f"\n프로젝트 루트: {project_root}")
    
    try:
        result = step5_legal_verification()
        
        if not result:
            print("\n❌ STEP 5 실패.")
            return
        
        # 최종 요약
        print("\n" + "="*70)
        print("✅ STEP 5 완료!")
        print("="*70)
        
        print(f"\n📁 생성된 파일:")
        print(f"   입력: test_output/step4_warning_verified.json")
        print(f"   출력: test_output/step5_legal_references.json ⭐")
        
        # 간단한 요약
        verified_items = result['legal_verification']['verified_items']
        with_legal = sum(1 for item in verified_items if item.get('legal_references', {}).get('found'))
        
        print(f"\n📊 최종 요약:")
        print(f"   제품명: {result.get('product_name')}")
        print(f"   검증 항목: {len(verified_items)}개")
        print(f"   법적 근거 발견: {with_legal}개")
        print(f"   법적 근거 없음: {len(verified_items) - with_legal}개")
        
        print("\n" + "="*70)
        print("🎉 다음 단계: step5_legal_references.json을 다음 agent로 전달")
        print("="*70)
        
    except KeyboardInterrupt:
        print("\n\n⚠️ 사용자 중단")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ 오류 발생: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()

