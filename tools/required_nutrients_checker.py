"""
Required Nutrients Checker Agent
FDA 필수 영양소 완전성 검증 에이전트
"""

from typing import Dict, List, Any


class RequiredNutrientsChecker:
    """
    FDA 필수 영양소가 모두 포함되어 있는지 검증
    
    FDA 필수 표시 영양소 (21 CFR 101.9):
    - Calories
    - Total Fat (+ Saturated Fat, Trans Fat)
    - Cholesterol
    - Sodium
    - Total Carbohydrate (+ Dietary Fiber, Total Sugars, Added Sugars)
    - Protein
    - Vitamin D, Calcium, Iron, Potassium
    """
    
    REQUIRED_NUTRIENTS = {
        # 필수 (Always required)
        "mandatory": [
            "Calories",
            "Total Fat",
            "Saturated Fat",
            "Trans Fat",
            "Cholesterol",
            "Sodium",
            "Total Carbohydrate",
            "Dietary Fiber",
            "Total Sugars",
            "Added Sugars",
            "Protein",
            "Vitamin D",
            "Calcium",
            "Iron",
            "Potassium"
        ],
        # 선택적 (Voluntary)
        "voluntary": [
            "Polyunsaturated Fat",
            "Monounsaturated Fat",
            "Vitamin A",
            "Vitamin C"
        ]
    }
    
    # 하위 항목 (indented items)
    INDENTED_ITEMS = {
        "Saturated Fat": "Total Fat",
        "Trans Fat": "Total Fat",
        "Dietary Fiber": "Total Carbohydrate",
        "Total Sugars": "Total Carbohydrate",
        "Added Sugars": "Total Sugars"  # 이중 들여쓰기
    }
    
    def __init__(self):
        """초기화"""
        self.errors = []
        self.warnings = []
    
    def validate(self, label_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        필수 영양소 완전성 검증
        
        Args:
            label_data: 라벨 데이터
        
        Returns:
            검증 결과
        """
        self.errors = []
        self.warnings = []
        
        nutrition_info = label_data.get("nutrition_info", {})
        nutrients = nutrition_info.get("nutrients", {})
        
        # Calories 체크 (nutrition_info 직속)
        if not nutrition_info.get("calories"):
            self.errors.append({
                "field": "calories",
                "type": "missing_required",
                "severity": "critical",
                "message": "Calories is required but missing",
                "action": "ADD"
            })
        
        # 필수 영양소 체크
        missing_required = []
        for nutrient in self.REQUIRED_NUTRIENTS["mandatory"]:
            # Calories는 이미 위에서 별도 체크했으므로 스킵
            if nutrient == "Calories":
                continue
            if nutrient not in nutrients:
                missing_required.append(nutrient)
                self.errors.append({
                    "field": f"nutrients.{nutrient}",
                    "type": "missing_required",
                    "severity": "critical",
                    "message": f"{nutrient} is required by FDA but missing",
                    "nutrient": nutrient,
                    "action": "ADD"
                })
        
        # 하위 항목 들여쓰기 검증
        self._validate_indentation(nutrients)
        
        # 0g 표시 항목 검증 (있어야 하는데 없는 경우)
        self._validate_zero_nutrients(nutrients)
        
        return {
            "success": len(self.errors) == 0,
            "errors": self.errors,
            "warnings": self.warnings,
            "missing_required": missing_required,
            "total_issues": len(self.errors) + len(self.warnings)
        }
    
    def _validate_indentation(self, nutrients: Dict):
        """하위 항목 들여쓰기 규칙 검증"""
        for child, parent in self.INDENTED_ITEMS.items():
            if child in nutrients:
                # 부모 항목이 있는지 확인
                if parent not in nutrients:
                    self.warnings.append({
                        "field": f"nutrients.{child}",
                        "type": "indentation_rule",
                        "severity": "warning",
                        "message": f"{child} exists but parent {parent} is missing",
                        "child": child,
                        "parent": parent
                    })
    
    def _validate_zero_nutrients(self, nutrients: Dict):
        """0g로 표시해야 하는 항목 검증"""
        # 음료의 경우 일반적으로 0인 영양소들
        typical_zero_nutrients = ["Total Fat", "Saturated Fat", "Trans Fat", "Cholesterol", "Protein"]
        
        for nutrient in typical_zero_nutrients:
            if nutrient in nutrients:
                value = str(nutrients[nutrient])
                if "0" not in value:
                    # 0이 아닌데 있는 경우 (드문 경우이므로 경고만)
                    self.warnings.append({
                        "field": f"nutrients.{nutrient}",
                        "type": "unusual_value",
                        "severity": "info",
                        "message": f"{nutrient} has non-zero value in beverage (unusual)",
                        "value": value
                    })


# 테스트 코드
if __name__ == "__main__":
    checker = RequiredNutrientsChecker()
    
    # 불완전한 라벨 데이터
    label_data = {
        "nutrition_info": {
            "calories": "140",
            "nutrients": {
                "Total Fat": "0g",
                "Sodium": "45mg",
                "Total Carbohydrate": "39g",
                "Total Sugars": "39g",
                "Protein": "0g"
                # 많은 필수 항목 누락!
            }
        }
    }
    
    result = checker.validate(label_data)
    print("✅ Required Nutrients Check:")
    print(f"  Success: {result['success']}")
    print(f"  Missing required: {len(result['missing_required'])}")
    print(f"  Errors: {len(result['errors'])}")
    print(f"  Warnings: {len(result['warnings'])}")
    
    if result['missing_required']:
        print(f"\n  Missing nutrients:")
        for nutrient in result['missing_required'][:5]:
            print(f"    - {nutrient}")
        if len(result['missing_required']) > 5:
            print(f"    ... and {len(result['missing_required']) - 5} more")







