"""
Added Sugars Breakdown Agent
Added Sugars 분리 및 형식 적용 에이전트
"""

from typing import Dict, List, Any, Optional


class AddedSugarsBreakdown:
    """
    Total Sugars와 Added Sugars를 분리하고 올바른 형식으로 표시
    
    FDA 규정:
    - Added Sugars는 Total Sugars 아래에 들여쓰기하여 표시
    - "Includes Xg Added Sugars"
    - %DV 표시 필수
    """
    
    # Added Sugars Daily Value
    ADDED_SUGARS_DV = 50  # 50g
    
    def __init__(self):
        """초기화"""
        self.errors = []
        self.warnings = []
    
    def process(self, label_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Added Sugars 분리 및 형식 처리
        
        Args:
            label_data: 라벨 데이터
        
        Returns:
            처리 결과
        """
        self.errors = []
        self.warnings = []
        
        nutrition_info = label_data.get("nutrition_info", {})
        nutrients = nutrition_info.get("nutrients", {})
        
        total_sugars = nutrients.get("Total Sugars")
        added_sugars = nutrients.get("Added Sugars")
        
        if not total_sugars:
            self.errors.append({
                "field": "nutrients.Total Sugars",
                "type": "missing_required",
                "severity": "critical",
                "message": "Total Sugars is required"
            })
            return self._create_result(None)
        
        # Total Sugars 값 추출
        total_sugars_amount = self._extract_number(total_sugars)
        
        # Added Sugars 처리
        if added_sugars:
            added_sugars_amount = self._extract_number(added_sugars)
        else:
            # Added Sugars가 없으면 Total Sugars와 동일하다고 가정 (음료의 경우)
            added_sugars_amount = total_sugars_amount
            self.warnings.append({
                "field": "nutrients.Added Sugars",
                "type": "missing_breakdown",
                "severity": "warning",
                "message": "Added Sugars not specified, assuming all sugars are added"
            })
        
        # Added Sugars가 Total Sugars보다 많은 경우
        if added_sugars_amount > total_sugars_amount:
            self.errors.append({
                "field": "nutrients.Added Sugars",
                "type": "invalid_value",
                "severity": "critical",
                "message": f"Added Sugars ({added_sugars_amount}g) cannot exceed Total Sugars ({total_sugars_amount}g)",
                "added": added_sugars_amount,
                "total": total_sugars_amount
            })
            added_sugars_amount = total_sugars_amount  # 보정
        
        # %DV 계산
        added_sugars_dv = round((added_sugars_amount / self.ADDED_SUGARS_DV) * 100)
        
        # %DV 검증 (현재 라벨에 이미 %DV가 표시된 경우)
        if added_sugars and isinstance(added_sugars, dict):
            current_dv_str = added_sugars.get("daily_value", "")
            if current_dv_str:
                # 현재 %DV 추출 (예: "27%" -> 27)
                import re
                dv_match = re.search(r'(\d+)%', str(current_dv_str))
                if dv_match:
                    current_dv = int(dv_match.group(1))
                    if current_dv != added_sugars_dv:
                        self.errors.append({
                            "field": "nutrients.Added Sugars",
                            "type": "incorrect_dv",
                            "severity": "warning",
                            "message": f"Added Sugars %DV is incorrect: {current_dv}% (should be {added_sugars_dv}%)",
                            "current": f"{current_dv}%",
                            "correct": f"{added_sugars_dv}%"
                        })
        
        # 형식화된 표시 생성
        formatted_display = self._format_sugars_display(
            total_sugars_amount,
            added_sugars_amount,
            added_sugars_dv
        )
        
        return self._create_result(formatted_display)
    
    def _format_sugars_display(self, total: float, added: float, dv_percent: int) -> Dict[str, Any]:
        """FDA 형식에 맞는 표시 생성"""
        return {
            "Total Sugars": f"{int(total)}g",
            "Added Sugars": {
                "amount": f"{int(added)}g",
                "dv_percent": f"{dv_percent}%",
                "display": f"Includes {int(added)}g Added Sugars {dv_percent}%",
                "indented": True  # 들여쓰기 필요
            }
        }
    
    def _extract_number(self, value: str) -> float:
        """문자열에서 숫자 추출"""
        if isinstance(value, (int, float)):
            return float(value)
        
        import re
        match = re.search(r'[\d.]+', str(value))
        if match:
            return float(match.group())
        return 0.0
    
    def _create_result(self, formatted_display: Optional[Dict]) -> Dict[str, Any]:
        """결과 객체 생성"""
        return {
            "success": len(self.errors) == 0,
            "errors": self.errors,
            "warnings": self.warnings,
            "formatted_display": formatted_display,
            "total_issues": len(self.errors) + len(self.warnings)
        }


# 테스트 코드
if __name__ == "__main__":
    agent = AddedSugarsBreakdown()
    
    # 테스트 데이터
    label_data = {
        "nutrition_info": {
            "nutrients": {
                "Total Sugars": "39g",
                "Added Sugars": "39g"  # 모든 당이 첨가당
            }
        }
    }
    
    result = agent.process(label_data)
    print("✅ Added Sugars Breakdown:")
    print(f"  Success: {result['success']}")
    
    if result['formatted_display']:
        display = result['formatted_display']
        print(f"\n  Total Sugars: {display['Total Sugars']}")
        print(f"    {display['Added Sugars']['display']}")
    
    print(f"\n  Errors: {len(result['errors'])}")
    print(f"  Warnings: {len(result['warnings'])}")







