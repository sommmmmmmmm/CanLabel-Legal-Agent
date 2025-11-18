#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
단위 변환 에이전트 (Unit Conversion Agent)
한국 라벨 → 미국 FDA 라벨 단위 변환 (ml→fl oz, g→oz, kcal→calories 등)
"""

from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
import re


@dataclass
class ConversionResult:
    """단위 변환 결과"""
    success: bool
    converted_data: Dict = field(default_factory=dict)
    conversions: List[Dict] = field(default_factory=list)
    errors: List[Dict] = field(default_factory=list)
    warnings: List[Dict] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        """딕셔너리로 변환"""
        return {
            "success": self.success,
            "converted_data": self.converted_data,
            "conversions": self.conversions,
            "errors": self.errors,
            "warnings": self.warnings,
            "summary": {
                "total_conversions": len(self.conversions),
                "error_count": len(self.errors),
                "warning_count": len(self.warnings)
            }
        }


class UnitConversionAgent:
    """
    단위 변환 에이전트
    
    주요 변환:
    1. 용량: ml → fl oz
    2. 중량: g → oz, kg → lb
    3. 영양성분 단위 (필요시)
    4. 온도: °C → °F (제품 보관 온도 등)
    5. RACC (Reference Amounts Customarily Consumed) 기준 Serving Size 계산
    """
    
    # ========== 변환 상수 ==========
    
    # 용량 변환
    ML_TO_FL_OZ = 0.033814  # 1ml = 0.033814 fl oz
    L_TO_FL_OZ = 33.814     # 1L = 33.814 fl oz
    
    # 중량 변환
    G_TO_OZ = 0.035274      # 1g = 0.035274 oz
    KG_TO_LB = 2.20462      # 1kg = 2.20462 lb
    MG_TO_MG = 1.0          # mg는 동일
    
    # 온도 변환
    # F = C * 9/5 + 32
    
    # 에너지
    KCAL_TO_CAL = 1.0       # 한국의 kcal = 미국의 calories (동일)
    KJ_TO_CAL = 0.239006    # 1kJ = 0.239 calories
    
    # ========== RACC (FDA 기준 표준 제공량) ==========
    # Reference Amounts Customarily Consumed (21 CFR 101.12)
    
    RACC_BEVERAGES = {
        "carbonated_beverage": 8.45,    # 8.45 fl oz (250ml) - 탄산음료 캔
    }
    
    # ========== 제품 타입 감지 키워드 ==========
    
    PRODUCT_TYPE_KEYWORDS = {
        "carbonated_beverage": ["cola", "soda", "coke", "pepsi", "sprite", "fanta", "탄산", "콜라", "사이다"],
    }
    
    def __init__(self, 
                 default_product_type: str = "carbonated_beverage",
                 rounding_precision: int = 1):
        """
        Args:
            default_product_type: 기본 제품 타입
            rounding_precision: 반올림 소수점 자리수
        """
        self.default_product_type = default_product_type
        self.rounding_precision = rounding_precision
    
    def convert(self, label_data: Dict) -> ConversionResult:
        """
        라벨 데이터를 한국 단위에서 미국 단위로 변환합니다.
        
        Args:
            label_data: 한국 라벨 데이터
                {
                    "product_name": str,
                    "volume": str (예: "355ml", "500ml", "1.5L"),
                    "nutrition_info": {
                        "serving_size": str,
                        "calories": str,
                        "nutrients": {
                            "탄수화물": "39g",
                            "당류": "39g",
                            ...
                        }
                    }
                }
        
        Returns:
            ConversionResult: 변환 결과
        """
        result = ConversionResult(success=True, converted_data={})
        
        # 원본 데이터 복사
        converted = label_data.copy()
        
        # 1. 제품 타입 감지
        product_type = self._detect_product_type(label_data)
        converted["detected_product_type"] = product_type
        
        # 2. 용량 변환 (volume)
        if "volume" in label_data:
            self._convert_volume(label_data["volume"], converted, result)
        
        # 3. 영양정보 변환
        if "nutrition_info" in label_data:
            self._convert_nutrition_info(
                label_data["nutrition_info"],
                converted,
                result,
                product_type
            )
        
        # 4. 제품 중량 변환 (해당시)
        if "weight" in label_data:
            self._convert_weight(label_data["weight"], converted, result)
        
        # 5. 온도 변환 (보관 조건 등)
        if "storage_temperature" in label_data:
            self._convert_temperature(label_data["storage_temperature"], converted, result)
        
        result.converted_data = converted
        result.success = len(result.errors) == 0
        
        return result
    
    def _detect_product_type(self, label_data: Dict) -> str:
        """제품 타입을 자동 감지합니다."""
        product_name = label_data.get("product_name", "").lower()
        
        # 키워드 매칭
        for product_type, keywords in self.PRODUCT_TYPE_KEYWORDS.items():
            for keyword in keywords:
                if keyword in product_name:
                    return product_type
        
        # 용량으로 판단 (음료일 가능성)
        if "volume" in label_data:
            return "carbonated_beverage"  # 기본값
        
        return self.default_product_type
    
    def _convert_volume(self, volume_str: str, converted: Dict, result: ConversionResult):
        """용량을 ml → fl oz로 변환"""
        try:
            # "355ml", "500 ml", "1.5L" 등 파싱
            match = re.match(r'([\d.]+)\s*(ml|l|ML|L)', volume_str.strip(), re.IGNORECASE)
            
            if not match:
                result.errors.append({
                    "field": "volume",
                    "message": f"용량 형식을 인식할 수 없습니다: {volume_str}",
                    "severity": "error"
                })
                return
            
            value = float(match.group(1))
            unit = match.group(2).lower()
            
            # 변환
            if unit == "ml":
                fl_oz = value * self.ML_TO_FL_OZ
            elif unit == "l":
                fl_oz = value * self.L_TO_FL_OZ
            else:
                result.errors.append({
                    "field": "volume",
                    "message": f"지원하지 않는 단위: {unit}",
                    "severity": "error"
                })
                return
            
            # 반올림
            fl_oz_rounded = round(fl_oz, self.rounding_precision)
            
            # 일반적인 캔/병 크기에 맞춰 조정
            fl_oz_rounded = self._round_to_common_size(fl_oz_rounded)
            
            converted["volume"] = f"{fl_oz_rounded} fl oz"
            converted["volume_ml"] = value if unit == "ml" else value * 1000
            
            result.conversions.append({
                "field": "volume",
                "original": volume_str,
                "converted": f"{fl_oz_rounded} fl oz",
                "original_value": value,
                "original_unit": unit,
                "converted_value": fl_oz_rounded,
                "converted_unit": "fl oz"
            })
            
        except Exception as e:
            result.errors.append({
                "field": "volume",
                "message": f"용량 변환 중 오류: {str(e)}",
                "severity": "error"
            })
    
    def _round_to_common_size(self, fl_oz: float) -> float:
        """일반적인 음료 크기로 반올림"""
        common_sizes = [8, 12, 16, 16.9, 20, 24, 32, 33.8, 64]
        
        # 가장 가까운 일반 크기 찾기
        closest = min(common_sizes, key=lambda x: abs(x - fl_oz))
        
        # 5% 이내면 일반 크기로 조정
        if abs(closest - fl_oz) / fl_oz < 0.05:
            return closest
        
        return round(fl_oz, 1)
    
    def _convert_nutrition_info(self, 
                                nutrition_info: Dict, 
                                converted: Dict, 
                                result: ConversionResult,
                                product_type: str):
        """영양정보를 변환합니다."""
        converted_nutrition = {}
        
        # 전체 용량 추출 (동적 serving size 계산용)
        total_volume_ml = None
        if "volume_ml" in converted:
            total_volume_ml = converted["volume_ml"]
        elif "volume" in converted:
            # "12 fl oz" 형식에서 ml 추출 시도
            volume_str = converted.get("volume", "")
            if "ml" in volume_str.lower():
                match = re.search(r'([\d.]+)\s*ml', volume_str, re.IGNORECASE)
                if match:
                    total_volume_ml = float(match.group(1))
        
        # 1. Serving Size 계산 (실제 용량 고려)
        if "serving_size" in nutrition_info:
            self._convert_serving_size(
                nutrition_info["serving_size"],
                converted_nutrition,
                result,
                product_type,
                total_volume_ml
            )
        
        # 2. Calories 변환 (kcal → calories, 사실상 동일)
        if "calories" in nutrition_info:
            calories_str = nutrition_info["calories"]
            # "140kcal", "140 kcal", "140" 등 파싱
            calories_value = self._parse_number(calories_str)
            if calories_value is not None:
                converted_nutrition["calories"] = int(calories_value)
                result.conversions.append({
                    "field": "calories",
                    "original": calories_str,
                    "converted": f"{int(calories_value)} calories",
                    "note": "kcal = calories (동일)"
                })
        
        # 3. 영양소 변환
        if "nutrients" in nutrition_info:
            converted_nutrition["nutrients"] = {}
            self._convert_nutrients(
                nutrition_info["nutrients"],
                converted_nutrition["nutrients"],
                result
            )
        
        # 4. Servings per container 계산
        if "volume" in converted and "serving_size" in converted_nutrition:
            self._calculate_servings_per_container(
                converted,
                converted_nutrition,
                result
            )
        
        converted["nutrition_info"] = converted_nutrition
    
    def _convert_serving_size(self, 
                             serving_size_str: str, 
                             converted_nutrition: Dict,
                             result: ConversionResult,
                             product_type: str,
                             total_volume_ml: Optional[float] = None):
        """Serving Size를 실제 용량을 고려하여 동적으로 계산"""
        
        # 기본 RACC 값
        racc_ml = 250  # FDA RACC for carbonated beverages
        
        # 실제 용량 기반 동적 계산
        if total_volume_ml:
            serving_ml = self._calculate_smart_serving_size(total_volume_ml, product_type)
            note = f"Calculated based on actual volume ({total_volume_ml}ml)"
        else:
            # 용량 정보 없으면 RACC 사용
            serving_ml = racc_ml
            note = f"FDA RACC (no volume info available)"
        
        # ml → fl oz 변환
        serving_fl_oz = round(serving_ml * self.ML_TO_FL_OZ, 2)
        
        converted_nutrition["serving_size"] = f"{serving_fl_oz} fl oz"
        converted_nutrition["serving_size_ml"] = round(serving_ml)
        
        result.conversions.append({
            "field": "serving_size",
            "original": serving_size_str,
            "converted": f"{serving_fl_oz} fl oz ({round(serving_ml)}ml)",
            "racc_applied": total_volume_ml is None,
            "racc_value": racc_ml if not total_volume_ml else None,
            "calculated_value": serving_ml if total_volume_ml else None,
            "note": note
        })
    
    def _calculate_smart_serving_size(self, total_volume_ml: float, product_type: str) -> float:
        """
        실제 용량을 고려한 스마트 serving size 계산
        
        FDA 가이드라인:
        - 355ml 이하 (12 fl oz 캔): 전체를 1회 제공량으로
        - 355-591ml (12-20 fl oz): 약 1.5-2회 제공량
        - 591ml 이상 (20 fl oz+): RACC 기준 (250ml) 유지
        
        Args:
            total_volume_ml: 전체 용량 (ml)
            product_type: 제품 타입
        
        Returns:
            serving size (ml)
        """
        
        # 소형 캔/병 (≤ 360ml): 전체를 1회 제공량으로
        if total_volume_ml <= 360:
            return total_volume_ml
        
        # 중형 병 (360-500ml): 절반을 1회 제공량으로
        elif total_volume_ml <= 500:
            return round(total_volume_ml / 2, 0)
        
        # 대형 병 (500-750ml): 약 2-3회 제공량 (250ml 기준)
        elif total_volume_ml <= 750:
            return 250
        
        # 초대형 (750ml+): RACC 유지 (250ml)
        else:
            return 250
    
    def _convert_nutrients(self, 
                          nutrients: Dict, 
                          converted_nutrients: Dict,
                          result: ConversionResult):
        """영양소 항목 변환 (주로 이름 변환)"""
        
        # 한국어 → 영어 매핑
        nutrient_mapping = {
            "탄수화물": "Total Carbohydrate",
            "당류": "Total Sugars",
            "추가당": "Added Sugars",
            "식이섬유": "Dietary Fiber",
            "단백질": "Protein",
            "지방": "Total Fat",
            "포화지방": "Saturated Fat",
            "트랜스지방": "Trans Fat",
            "콜레스테롤": "Cholesterol",
            "나트륨": "Sodium",
            "칼륨": "Potassium",
            "칼슘": "Calcium",
            "철분": "Iron",
            "비타민A": "Vitamin A",
            "비타민C": "Vitamin C",
            "비타민D": "Vitamin D",
            "카페인": "Caffeine",
        }
        
        for nutrient_kr, value_str in nutrients.items():
            # 영어 이름으로 변환
            nutrient_en = nutrient_mapping.get(nutrient_kr, nutrient_kr)
            
            # 값 파싱 (단위 포함)
            # "39g", "45mg", "0g" 등
            match = re.match(r'([\d.]+)\s*(g|mg|mcg|μg)?', value_str.strip(), re.IGNORECASE)
            
            if match:
                value = float(match.group(1))
                unit = match.group(2) if match.group(2) else ""
                
                # 미국 라벨은 g, mg 그대로 사용
                converted_nutrients[nutrient_en] = f"{int(value) if value.is_integer() else value}{unit}"
                
                result.conversions.append({
                    "field": f"nutrients.{nutrient_kr}",
                    "original": f"{nutrient_kr}: {value_str}",
                    "converted": f"{nutrient_en}: {converted_nutrients[nutrient_en]}",
                })
            else:
                # 파싱 실패
                converted_nutrients[nutrient_en] = value_str
                result.warnings.append({
                    "field": f"nutrients.{nutrient_kr}",
                    "message": f"영양소 값 형식을 파싱할 수 없습니다: {value_str}",
                    "severity": "warning"
                })
    
    def _calculate_servings_per_container(self,
                                         converted: Dict,
                                         converted_nutrition: Dict,
                                         result: ConversionResult):
        """Servings per container 계산"""
        try:
            # Volume에서 fl oz 추출
            volume_match = re.match(r'([\d.]+)\s*fl oz', converted["volume"])
            if not volume_match:
                return
            
            total_fl_oz = float(volume_match.group(1))
            
            # Serving size에서 fl oz 추출
            serving_match = re.match(r'([\d.]+)\s*fl oz', converted_nutrition["serving_size"])
            if not serving_match:
                return
            
            serving_fl_oz = float(serving_match.group(1))
            
            # 계산
            servings = total_fl_oz / serving_fl_oz
            servings_rounded = round(servings, 1)
            
            # 1 미만이면 1로 설정
            if servings_rounded < 1:
                servings_rounded = 1
            
            converted_nutrition["servings_per_container"] = servings_rounded
            
            result.conversions.append({
                "field": "servings_per_container",
                "calculated": servings_rounded,
                "formula": f"{total_fl_oz} fl oz / {serving_fl_oz} fl oz per serving",
                "note": "Automatically calculated"
            })
            
        except Exception as e:
            result.warnings.append({
                "field": "servings_per_container",
                "message": f"서빙 수 계산 실패: {str(e)}",
                "severity": "warning"
            })
    
    def _convert_weight(self, weight_str: str, converted: Dict, result: ConversionResult):
        """중량을 g → oz, kg → lb로 변환"""
        try:
            match = re.match(r'([\d.]+)\s*(g|kg|G|KG)', weight_str.strip(), re.IGNORECASE)
            
            if not match:
                result.errors.append({
                    "field": "weight",
                    "message": f"중량 형식을 인식할 수 없습니다: {weight_str}",
                    "severity": "error"
                })
                return
            
            value = float(match.group(1))
            unit = match.group(2).lower()
            
            if unit == "g":
                oz = value * self.G_TO_OZ
                converted["weight"] = f"{round(oz, 1)} oz"
            elif unit == "kg":
                lb = value * self.KG_TO_LB
                converted["weight"] = f"{round(lb, 2)} lb"
            
            result.conversions.append({
                "field": "weight",
                "original": weight_str,
                "converted": converted["weight"]
            })
            
        except Exception as e:
            result.errors.append({
                "field": "weight",
                "message": f"중량 변환 중 오류: {str(e)}",
                "severity": "error"
            })
    
    def _convert_temperature(self, temp_str: str, converted: Dict, result: ConversionResult):
        """온도를 °C → °F로 변환"""
        try:
            match = re.match(r'([-\d.]+)\s*°?C', temp_str.strip(), re.IGNORECASE)
            
            if not match:
                result.errors.append({
                    "field": "storage_temperature",
                    "message": f"온도 형식을 인식할 수 없습니다: {temp_str}",
                    "severity": "error"
                })
                return
            
            celsius = float(match.group(1))
            fahrenheit = celsius * 9/5 + 32
            
            converted["storage_temperature"] = f"{round(fahrenheit, 1)}°F"
            
            result.conversions.append({
                "field": "storage_temperature",
                "original": temp_str,
                "converted": converted["storage_temperature"],
                "formula": "F = C × 9/5 + 32"
            })
            
        except Exception as e:
            result.errors.append({
                "field": "storage_temperature",
                "message": f"온도 변환 중 오류: {str(e)}",
                "severity": "error"
            })
    
    def _parse_number(self, value_str: str) -> Optional[float]:
        """문자열에서 숫자 추출"""
        try:
            # "140kcal", "39g", "45mg" 등에서 숫자만 추출
            match = re.search(r'([\d.]+)', value_str)
            if match:
                return float(match.group(1))
        except:
            pass
        return None
    
    def batch_convert(self, labels: List[Dict]) -> List[ConversionResult]:
        """
        여러 라벨을 일괄 변환합니다.
        
        Args:
            labels: 라벨 데이터 리스트
        
        Returns:
            변환 결과 리스트
        """
        return [self.convert(label) for label in labels]


if __name__ == "__main__":
    # 테스트
    agent = UnitConversionAgent()
    
    test_label = {
        "product_name": "코카콜라",
        "volume": "355ml",
        "nutrition_info": {
            "serving_size": "355ml (1캔)",
            "calories": "140kcal",
            "nutrients": {
                "탄수화물": "39g",
                "당류": "39g",
                "단백질": "0g",
                "지방": "0g",
                "나트륨": "45mg",
                "카페인": "34mg"
            }
        },
        "storage_temperature": "4°C"
    }
    
    result = agent.convert(test_label)
    
    print("=" * 70)
    print("단위 변환 결과")
    print("=" * 70)
    print(f"변환 성공: {result.success}")
    print(f"총 변환 항목: {len(result.conversions)}개")
    print()
    
    print("변환된 데이터:")
    print("-" * 70)
    import json
    print(json.dumps(result.converted_data, indent=2, ensure_ascii=False))
    
    print("\n변환 내역:")
    print("-" * 70)
    for conv in result.conversions:
        if "original" in conv:
            print(f"  {conv['field']}: {conv['original']} → {conv['converted']}")
        else:
            print(f"  {conv['field']}: {conv.get('note', 'calculated')}")





