"""
Error Adapters for Tool Results
Tool 결과를 표준 output_errors 형식으로 변환하는 Adapter 패턴

책임 분리:
- Tool: 검증 로직만 담당 (재사용 가능)
- Adapter: 출력 형식 변환 담당 (유연한 형식 변경)
"""

from typing import Dict, List, Any
from abc import ABC, abstractmethod


class ErrorAdapter(ABC):
    """Base class for error adapters"""
    
    @abstractmethod
    def convert(self, tool_result: Dict, args: Dict = None) -> List[Dict]:
        """
        Tool 결과를 output_errors 형식으로 변환
        
        Args:
            tool_result: Tool의 반환값
            args: Tool 호출 시 사용된 인자
        
        Returns:
            List[Dict]: 표준화된 에러 목록
        """
        pass


class RequiredNutrientsAdapter(ErrorAdapter):
    """check_required_nutrients tool의 결과 변환"""
    
    # Helper methods (기존 Agent의 메서드들)
    NUTRIENT_EXAMPLES = {
        "Vitamin D": "Vitamin D 0mcg (0%)",
        "Calcium": "Calcium 0mg (0%)",
        "Iron": "Iron 0mg (0%)",
        "Potassium": "Potassium 0mg (0%)",
        "Saturated Fat": "Saturated Fat 0g (0%)",
        "Trans Fat": "Trans Fat 0g",
        "Cholesterol": "Cholesterol 0mg (0%)",
        "Dietary Fiber": "Dietary Fiber 0g (0%)",
        "Total Sugars": "Total Sugars 0g",
        "Added Sugars": "Includes 0g Added Sugars (0%)",
        "Protein": "Protein 0g"
    }
    
    NUTRIENT_CFR = {
        "Saturated Fat": "21 CFR 101.9(c)(2)",
        "Trans Fat": "21 CFR 101.9(c)(2)",
        "Cholesterol": "21 CFR 101.9(c)(3)",
        "Dietary Fiber": "21 CFR 101.9(c)(6)(i)",
        "Total Sugars": "21 CFR 101.9(c)(6)(ii)",
        "Added Sugars": "21 CFR 101.9(c)(6)(iii)",
        "Vitamin D": "21 CFR 101.9(c)(8)(iv)",
        "Calcium": "21 CFR 101.9(c)(8)(iv)",
        "Iron": "21 CFR 101.9(c)(8)(iv)",
        "Potassium": "21 CFR 101.9(c)(8)(iv)"
    }
    
    def convert(self, tool_result: Dict, args: Dict = None) -> List[Dict]:
        errors = []
        missing_nutrients = tool_result.get("missing", [])
        
        for nutrient in missing_nutrients:
            # Severity 결정
            severity = "critical" if nutrient in ["Calories", "Total Fat", "Sodium", "Saturated Fat", "Trans Fat"] else "warning"
            
            # Position 결정
            position_info, instruction = self._get_position_info(nutrient)
            
            # Error entry 생성
            error_entry = {
                "location": {
                    "selector": "div.nutrition-facts",
                    "element_type": "nutrition-facts"
                },
                "missing": {
                    "item": nutrient,
                    "severity": severity,
                    "message": f"{nutrient} is required per 21 CFR 101.9"
                },
                "answer": {
                    "action": "add",
                    "suggestion": f"Add '{self._get_example(nutrient)}' to Nutrition Facts label",
                    "example": self._get_example(nutrient),
                    "instruction": instruction,
                    "position": position_info
                },
                "reference": {
                    "regulation": self._get_cfr(nutrient),
                    "guidance": self._get_guidance(nutrient),
                    "sources": [
                        {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                    ]
                }
            }
            
            # Trans Fat 특수 처리
            if nutrient == "Trans Fat":
                error_entry["answer"]["note"] = "Trans Fat does not require %DV"
            
            errors.append(error_entry)
        
        return errors
    
    def _get_position_info(self, nutrient: str) -> tuple:
        """영양소 위치 정보 반환"""
        if nutrient == "Saturated Fat":
            return "Under Total Fat, indented", "Insert this line under 'Total Fat' and indent it"
        elif nutrient == "Trans Fat":
            return "Under Saturated Fat, indented", "Insert this line under 'Saturated Fat' and indent it"
        elif nutrient == "Dietary Fiber":
            return "Under Total Carbohydrate, indented", "Insert this line under 'Total Carbohydrate' and indent it"
        elif nutrient in ["Vitamin D", "Calcium", "Iron", "Potassium"]:
            return "After Protein, at the bottom section", f"Add this line at the bottom of the nutrient list, after Protein"
        else:
            return "In appropriate section", f"Add '{self._get_example(nutrient)}' to Nutrition Facts"
    
    def _get_example(self, nutrient: str) -> str:
        return self.NUTRIENT_EXAMPLES.get(nutrient, f"{nutrient} 0g")
    
    def _get_cfr(self, nutrient: str) -> str:
        return self.NUTRIENT_CFR.get(nutrient, "21 CFR 101.9")
    
    def _get_guidance(self, nutrient: str) -> str:
        return f"{nutrient} must be declared on the Nutrition Facts label per FDA regulations."


class UnitConversionAdapter(ErrorAdapter):
    """convert_units tool의 결과 변환"""
    
    def convert(self, tool_result: Dict, args: Dict = None) -> List[Dict]:
        errors = []
        
        if not tool_result.get("success"):
            return errors
        
        conversions = tool_result.get("conversions", [])
        
        for conversion in conversions:
            field = conversion.get("field", "")
            original = conversion.get("original", "N/A")
            converted = conversion.get("converted", "N/A")
            
            # Serving size만 에러로 보고
            if "serving" in field.lower():
                errors.append({
                    "location": {
                        "selector": "div.nutrition-facts",
                        "element_type": "serving-size"
                    },
                    "incorrect": {
                        "current_value": original,
                        "issue": "Serving size format needs adjustment",
                        "severity": "critical",
                        "message": "Serving size should include both US and metric units"
                    },
                    "answer": {
                        "action": "replace",
                        "current": original,
                        "suggested": converted,
                        "instruction": f"Change serving size from '{original}' to '{converted}'"
                    },
                    "reference": {
                        "regulation": "21 CFR 101.9(b)(5)",
                        "guidance": "Serving sizes must be expressed in both household measures and metric measures, with household measures listed first.",
                        "sources": [
                            {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                        ]
                    }
                })
                break  # Only report once
        
        return errors


class AddedSugarsAdapter(ErrorAdapter):
    """check_added_sugars_format tool의 결과 변환"""
    
    def convert(self, tool_result: Dict, args: Dict = None) -> List[Dict]:
        errors = []
        
        if tool_result.get("is_valid"):
            return errors
        
        suggested_format = tool_result.get("required_format", "Includes Xg Added Sugars Y%")
        formatted_display = tool_result.get("formatted_display", {})
        
        # Extract example
        total_sugars_amount = "Xg"
        added_sugars_display = suggested_format
        
        if formatted_display:
            if "Total Sugars" in formatted_display:
                total_sugars_amount = formatted_display["Total Sugars"]
            if "Added Sugars" in formatted_display and isinstance(formatted_display["Added Sugars"], dict):
                added_sugars_display = formatted_display["Added Sugars"].get("display", suggested_format)
        
        errors.append({
            "location": {
                "selector": "div.nutrition-facts .nutrient-added-sugars",
                "element_type": "nutrient"
            },
            "incorrect": {
                "current_value": tool_result.get("current_format", ""),
                "issue": "Incorrect Added Sugars format",
                "severity": "warning",
                "message": "Added Sugars must follow FDA required format"
            },
            "answer": {
                "action": "reformat",
                "current": tool_result.get("current_format", ""),
                "suggested": suggested_format,
                "instruction": f"Change format to: '{suggested_format}' (indented under Total Sugars)",
                "example": f"Total Sugars {total_sugars_amount}\n  {added_sugars_display}"
            },
            "reference": {
                "regulation": "21 CFR 101.9(c)(6)(iii)",
                "guidance": "Added sugars must be indented and formatted as 'Includes Xg Added Sugars' with %DV in parentheses.",
                "sources": [
                    {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                ]
            }
        })
        
        return errors


class LabelFormattingAdapter(ErrorAdapter):
    """check_label_formatting tool의 결과 변환"""
    
    def convert(self, tool_result: Dict, args: Dict = None) -> List[Dict]:
        errors = []
        
        # Errors 처리
        for error in tool_result.get("errors", []):
            errors.append({
                "location": {
                    "selector": "div.nutrition-facts",
                    "element_type": "formatting"
                },
                "incorrect": {
                    "current_value": error.get("current", "N/A"),
                    "issue": error.get("message", "Formatting issue"),
                    "severity": error.get("severity", "warning"),
                    "message": error.get("message", "")
                },
                "answer": {
                    "action": "adjust",
                    "current": error.get("current", "N/A"),
                    "suggested": error.get("required", "N/A"),
                    "instruction": f"Adjust {error.get('field', 'formatting')} to meet FDA requirements"
                },
                "reference": {
                    "regulation": error.get("regulation", "21 CFR 101.9(d)"),
                    "guidance": f"Label formatting must meet FDA requirements for {error.get('field', 'visibility')}",
                    "sources": [
                        {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                    ]
                }
            })
        
        # Warnings 처리
        for warning in tool_result.get("warnings", []):
            errors.append({
                "location": {
                    "selector": "div.nutrition-facts",
                    "element_type": "formatting"
                },
                "incorrect": {
                    "current_value": warning.get("current", "N/A"),
                    "issue": warning.get("message", "Formatting warning"),
                    "severity": warning.get("severity", "info"),
                    "message": warning.get("message", "")
                },
                "answer": {
                    "action": "adjust",
                    "current": warning.get("current", "N/A"),
                    "suggested": warning.get("required", "N/A"),
                    "instruction": f"Consider adjusting {warning.get('field', 'formatting')} for better compliance"
                },
                "reference": {
                    "regulation": warning.get("regulation", "21 CFR 101.9(d)"),
                    "guidance": f"Recommended formatting for {warning.get('field', 'readability')}",
                    "sources": [
                        {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                    ]
                }
            })
        
        return errors


class AdapterFactory:
    """Adapter 선택 팩토리"""
    
    _adapters = {
        "check_required_nutrients": RequiredNutrientsAdapter(),
        "convert_units": UnitConversionAdapter(),
        "check_added_sugars_format": AddedSugarsAdapter(),
        "check_label_formatting": LabelFormattingAdapter(),
        # dictionary_lookup, rag_lookup, calculate_nutrition은 에러 생성 안 함
    }
    
    @classmethod
    def get_adapter(cls, tool_name: str) -> ErrorAdapter:
        """Tool 이름으로 적절한 Adapter 반환"""
        return cls._adapters.get(tool_name)

