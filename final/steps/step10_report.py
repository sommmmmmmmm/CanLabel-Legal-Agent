"""
STEP 10: Final Report Generation
output_errors 형식의 최종 리포트 생성
"""

import json
from pathlib import Path
from typing import Dict
from datetime import datetime


def execute(
    text_validation: Dict,
    number_validation: Dict,
    original_data: Dict,
    output_dir: Path
) -> Dict:
    """STEP 10: 최종 리포트 생성 (output_errors 형식)"""
    print(f"\n{'='*70}")
    print(f"STEP 10/10: Final Report Generation")
    print(f"{'='*70}")
    
    errors_list = []
    
    # ===== 텍스트 검증 오류 변환 =====
    llm_warnings = text_validation['llm_verify']['verification_result'].get('verified_warnings', [])
    for warning in llm_warnings:
        llm_ver = warning.get('llm_verification', {})
        if not llm_ver.get('is_valid'):  # TYPO
            errors_list.append({
                "location": {
                    "selector": f"ingredients[{warning.get('field', '').split('[')[-1].split(']')[0] if '[' in warning.get('field', '') else '0'}]",
                    "element_type": "ingredient"
                },
                "incorrect": {
                    "current_value": warning.get('original'),
                    "suggested_value": llm_ver.get('suggestion'),
                    "issue": "Spelling error",
                    "severity": "error",
                    "message": f"오타: '{warning.get('original')}' → '{llm_ver.get('suggestion')}'"
                },
                "reference": {
                    "regulation": "21 CFR 101.4",
                    "guidance": llm_ver.get('reasoning', 'Correct spelling required'),
                    "sources": []
                }
            })
    
    # 법적 참조 결과
    legal_items = text_validation['legal_ref']['legal_verification'].get('verified_items', [])
    for item in legal_items:
        legal_refs = item.get('legal_references', {})
        if legal_refs.get('found'):
            for detail in legal_refs.get('details', []):
                errors_list.append({
                    "location": {
                        "selector": item.get('field', ''),
                        "element_type": "ingredient"
                    },
                    "info": {
                        "item": item.get('original'),
                        "status": "Valid with legal basis",
                        "severity": "info",
                        "message": f"FDA 규정 확인됨: {detail.get('cfr_code')}"
                    },
                    "reference": {
                        "regulation": detail.get('cfr_code', ''),
                        "guidance": detail.get('summary', detail.get('title', '')),
                        "sources": [{
                            "source": detail.get('note', 'FDA regulation mapping'),
                            "category": "legal"
                        }]
                    }
                })
    
    # ===== 숫자 검증 오류 변환 =====
    
    # 필수 영양소 누락
    missing_nutrients = number_validation['nutrients']['result'].get('missing', [])
    for nutrient in missing_nutrients:
        errors_list.append({
            "location": {
                "selector": "div.nutrition-facts",
                "element_type": "nutrition-facts"
            },
            "missing": {
                "item": nutrient,
                "severity": "warning",
                "message": f"{nutrient} 필수 영양소"
            },
            "reference": {
                "regulation": "21 CFR 101.9(c)(8)(ii)",
                "guidance": f"{nutrient} is required to be listed on FDA nutrition labels per 21 CFR 101.9",
                "sources": [
                    {
                        "source": "21 CFR 101.9 (Nutrition labeling of food)",
                        "category": "legal"
                    }
                ]
            }
        })
    
    # 영양소 계산 오류
    calc_errors = number_validation['calculation']['result'].get('errors', [])
    for error in calc_errors:
        errors_list.append({
            "location": {
                "selector": "div.nutrition-facts",
                "element_type": "nutrition-facts"
            },
            "incorrect": {
                "current_value": error.get('value', ''),
                "issue": error.get('message', ''),
                "severity": error.get('severity', 'error'),
                "message": error.get('message', '')
            },
            "reference": {
                "regulation": "21 CFR 101.9",
                "guidance": "Nutrition calculations must follow FDA rounding rules and %DV calculations",
                "sources": [
                    {
                        "source": "21 CFR 101.9 (Nutrition labeling of food)",
                        "category": "legal"
                    }
                ]
            }
        })
    
    # 첨가당 형식 오류
    sugar_errors = number_validation['sugars']['result'].get('errors', [])
    for error in sugar_errors:
        errors_list.append({
            "location": {
                "selector": "div.nutrition-facts",
                "element_type": "nutrition-facts"
            },
            "incorrect": {
                "issue": error.get('message', ''),
                "severity": error.get('severity', 'error'),
                "message": error.get('message', '')
            },
            "reference": {
                "regulation": "21 CFR 101.9(c)(6)(iii)",
                "guidance": "Added sugars must be indented and formatted as 'Includes Xg Added Sugars' with %DV",
                "sources": [
                    {
                        "source": "21 CFR 101.9 (Nutrition labeling of food)",
                        "category": "legal"
                    }
                ]
            }
        })
    
    # ===== output_errors 형식의 최종 리포트 =====
    report = {
        "product_name": original_data.get('product_name'),
        "source_html": original_data.get('source_file', 'unknown.html'),
        "product_type": original_data['structured_data'].get('product_type', 'Unknown'),
        "total_errors": len(errors_list),
        "errors": errors_list
    }
    
    print(f"\n   판정: {'✅ PASS' if len(errors_list) == 0 else '⚠️ ISSUES FOUND'}")
    print(f"   총 오류/경고: {len(errors_list)}개")
    
    # 심각도별 카운트
    severity_count = {}
    for err in errors_list:
        for key in ['missing', 'incorrect', 'info']:
            if key in err:
                sev = err[key].get('severity', 'unknown')
                severity_count[sev] = severity_count.get(sev, 0) + 1
    
    if severity_count:
        print(f"   심각도별:")
        for sev, count in severity_count.items():
            print(f"      - {sev}: {count}개")
    
    # 저장
    with open(output_dir / "step10_final_report.json", 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    
    # 상세 결과도 별도 저장 (디버깅용)
    detailed_report = {
        "summary": report,
        "text_validation": text_validation,
        "number_validation": number_validation,
        "timestamp": datetime.now().isoformat()
    }
    
    with open(output_dir / "step10_detailed_report.json", 'w', encoding='utf-8') as f:
        json.dump(detailed_report, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 저장: {output_dir}/step10_final_report.json")
    print(f"✅ 저장: {output_dir}/step10_detailed_report.json")
    
    return report

