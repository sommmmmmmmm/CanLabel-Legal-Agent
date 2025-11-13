#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
FDA Label Validation Pipeline Orchestrator
모든 검증 단계를 순차적으로 실행하는 통합 실행기

사용법:
    python final/orchestrator.py html_input/chilsung_cidar.html
"""

import sys
import asyncio
from pathlib import Path
from typing import Dict, Any

# 프로젝트 루트 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Steps 임포트
from final.steps import (
    step1_html_parser,
    step2_dictionary,
    step3_spell_check,
    step4_llm_verify,
    step5_legal_ref,
    step6_unit_convert,
    step7_nutrients,
    step8_calculation,
    step9_sugar,
    step10_report
)


class ValidationOrchestrator:
    """검증 파이프라인 오케스트레이터"""
    
    def __init__(self, output_dir: str = "test_output"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.current_step = 0
        self.total_steps = 10
    
    def print_header(self):
        """파이프라인 헤더 출력"""
        print("\n" + "="*70)
        print("  FDA Label Validation Pipeline")
        print("="*70)
        print(f"  Output Directory: {self.output_dir}")
        print("="*70 + "\n")
    
    async def run(self, html_file: Path) -> Dict[str, Any]:
        """전체 파이프라인 실행"""
        self.print_header()
        
        try:
            # STEP 1-2: 기본 데이터
            step1_result = await step1_html_parser.execute(html_file, self.output_dir)
            step2_result = step2_dictionary.execute(self.output_dir)
            
            # STEP 3-5: 텍스트 검증
            step3_result = await step3_spell_check.execute(step1_result, step2_result, self.output_dir)
            step4_result = await step4_llm_verify.execute(step3_result, self.output_dir)
            step5_result = step5_legal_ref.execute(step4_result, self.output_dir)
            
            # STEP 6-9: 숫자 검증
            step6_result = step6_unit_convert.execute(step1_result, self.output_dir)
            step7_result = step7_nutrients.execute(step6_result, self.output_dir)
            step8_result = step8_calculation.execute(step6_result, self.output_dir)
            step9_result = step9_sugar.execute(step6_result, self.output_dir)
            
            # STEP 10: 최종 리포트
            step10_result = step10_report.execute(
                text_validation={
                    "spell_check": step3_result,
                    "llm_verify": step4_result,
                    "legal_ref": step5_result
                },
                number_validation={
                    "unit_conversion": step6_result,
                    "nutrients": step7_result,
                    "calculation": step8_result,
                    "sugars": step9_result
                },
                original_data=step1_result,
                output_dir=self.output_dir
            )
            
            # 완료
            print("\n" + "="*70)
            print("✅ 파이프라인 완료!")
            print("="*70)
            
            return step10_result
            
        except Exception as e:
            print(f"\n❌ 오류 발생 at STEP {self.current_step}: {e}")
            import traceback
            traceback.print_exc()
            raise


async def main():
    """메인 함수"""
    import argparse
    
    parser = argparse.ArgumentParser(description="FDA Label Validation Pipeline")
    parser.add_argument('html_file', help='HTML file to validate')
    parser.add_argument('--output', default='test_output', help='Output directory')
    
    args = parser.parse_args()
    
    html_file = Path(args.html_file)
    if not html_file.exists():
        print(f"❌ 파일을 찾을 수 없습니다: {html_file}")
        sys.exit(1)
    
    orchestrator = ValidationOrchestrator(output_dir=args.output)
    
    try:
        result = await orchestrator.run(html_file)
        
        print(f"\n{'='*70}")
        print(f"최종 결과: {'PASS' if result.get('total_errors', 0) == 0 else 'ISSUES FOUND'}")
        print(f"총 오류/경고: {result.get('total_errors', 0)}개")
        print(f"{'='*70}\n")
        
        sys.exit(0 if result.get('total_errors', 0) == 0 else 1)
        
    except KeyboardInterrupt:
        print("\n\n⚠️ 사용자 중단")
        sys.exit(130)
    except Exception as e:
        print(f"\n❌ 파이프라인 실패: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

