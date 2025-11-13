#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Warning Verification Agent 단독 테스트
warnings JSON만 있으면 LLM 검증 가능
"""

import sys
import json
import asyncio
from pathlib import Path

# 프로젝트 루트 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from agents.warning_verification_agent import WarningVerificationAgent


async def test_with_custom_warnings():
    """커스텀 warnings로 테스트"""
    
    print("="*70)
    print("Warning Verification Agent - 단독 테스트")
    print("="*70)
    
    # 테스트용 warnings (step3에서 올 수 있는 형태)
    test_warnings = [
        {
            "field": "ingredients[5]",
            "type": "unknown_term",
            "severity": "medium",
            "original": "Natural Flavor (Lemon Lime Flavor)",
            "message": "Not found in dictionary"
        }
    ]
    
    print(f"\n📥 입력 warnings: {len(test_warnings)}개")
    for i, w in enumerate(test_warnings, 1):
        print(f"   {i}. {w['original']}")
    
    # Agent 초기화
    print(f"\n⚙️ Warning Verification Agent 초기화 중...")
    agent = WarningVerificationAgent(
        llm_model="gpt-4o-mini",
        cache_enabled=True
    )
    
    # 검증 실행
    print(f"\n🔍 LLM 검증 시작...")
    result = await agent.verify_warnings(
        warnings=test_warnings,
        product_type="Carbonated Soft Drink"
    )
    
    # 결과 출력
    print(f"\n📊 검증 결과:")
    print(f"   총 경고: {result['total_warnings']}개")
    
    for i, verified in enumerate(result['verified_warnings'], 1):
        llm_ver = verified.get('llm_verification', {})
        
        print(f"\n   [{i}] {verified['original']}")
        
        if llm_ver.get('is_valid'):
            print(f"       ✅ VALID - FDA 승인 용어")
            print(f"       신뢰도: {llm_ver.get('confidence', 0):.0%}")
        else:
            suggestion = llm_ver.get('suggestion')
            if suggestion:
                print(f"       ❌ TYPO → '{suggestion}'")
            else:
                print(f"       ⚠️ UNKNOWN")
        
        print(f"       소스: {llm_ver.get('source', 'N/A')}")
        print(f"       이유: {llm_ver.get('reasoning', '')[:100]}...")
    
    # 통계
    stats = result['stats']
    print(f"\n   📈 통계:")
    print(f"      검증 완료: {stats.get('verified_valid', 0)}개 VALID")
    print(f"      오타 발견: {stats.get('verified_typo', 0)}개 TYPO")
    print(f"      LLM 호출: {stats.get('llm_calls', 0)}회")
    print(f"      총 비용: ${stats.get('total_cost_usd', 0):.6f}")
    print(f"      소요 시간: {stats.get('total_time_ms', 0)}ms")
    
    # 결과 저장
    output_file = project_root / "test_output" / "warning_verification_result.json"
    output_data = {
        "test_type": "custom_warnings",
        "input_warnings": test_warnings,
        "verification_result": result
    }
    
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    print(f"\n✅ 결과 저장: {output_file}")
    print("="*70)


async def test_from_step3_file():
    """step3_spell_checked.json 파일에서 warnings 로드하여 테스트"""
    
    print("\n" + "="*70)
    print("step3_spell_checked.json 파일 기반 테스트")
    print("="*70)
    
    # step3 파일 로드
    step3_file = project_root / "test_output" / "step3_spell_checked.json"
    
    if not step3_file.exists():
        print(f"\n❌ 파일 없음: {step3_file}")
        return
    
    with open(step3_file, 'r', encoding='utf-8') as f:
        step3_data = json.load(f)
    
    warnings = step3_data.get('validation_result', {}).get('warnings', [])
    
    if not warnings:
        print(f"\n⚠️ warnings가 비어있습니다.")
        print(f"   step3에서 모든 항목이 검증 통과했습니다.")
        print(f"\n💡 테스트용 warnings를 직접 생성하려면 test_with_custom_warnings()를 사용하세요.")
        return
    
    print(f"\n📥 step3 warnings: {len(warnings)}개")
    for i, w in enumerate(warnings, 1):
        print(f"   {i}. {w.get('original')}")
    
    # Agent 초기화
    agent = WarningVerificationAgent(
        llm_model="gpt-4o-mini",
        cache_enabled=True
    )
    
    # 검증 실행
    print(f"\n🔍 LLM 검증 시작...")
    result = await agent.verify_warnings(
        warnings=warnings,
        product_type=step3_data.get('product_type', 'Food Product')
    )
    
    # 결과 출력
    print(f"\n📊 검증 결과:")
    for i, verified in enumerate(result['verified_warnings'], 1):
        llm_ver = verified.get('llm_verification', {})
        print(f"\n   [{i}] {verified['original']}")
        
        if llm_ver.get('is_valid'):
            print(f"       ✅ VALID")
        else:
            print(f"       ❌ TYPO → {llm_ver.get('suggestion', 'N/A')}")
    
    print("="*70)


async def main():
    """메인 함수"""
    print("\n" + "🧪"*35)
    print(" Warning Verification Agent 테스트")
    print("🧪"*35)
    
    # 1. 커스텀 warnings로 테스트
    await test_with_custom_warnings()
    
    # 2. step3 파일 기반 테스트 (선택)
    # await test_from_step3_file()


if __name__ == "__main__":
    asyncio.run(main())

