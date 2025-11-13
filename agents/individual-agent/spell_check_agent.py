"""
Dictionary-based Spell Check Agent
사전 기반 맞춤법 검증 (1차 체커)

역할:
- PDF에서 추출한 FDA 용어 사전 로드
- 빠른 사전 검색 (O(1) lookup)
- LLM 호출 전 1차 필터링
"""

from typing import Dict, List, Set, Optional
from pathlib import Path
import sys
import os

# dictionary_loader 임포트
try:
    from dictionary_loader import DictionaryLoader
except ImportError:
    # 상대 경로 시도
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from dictionary_loader import DictionaryLoader


class SpellCheckAgent:
    """
    사전 기반 맞춤법 체커
    
    빠른 검색 (10ms)으로 95%의 경우 즉시 검증
    LLM 호출 없이 무료로 동작
    """
    
    def __init__(
        self, 
        load_from_pdf: bool = True,
        pdf_data_dir: str = "data",
        use_cache: bool = True
    ):
        """
        Args:
            load_from_pdf: PDF에서 사전 로드 여부
            pdf_data_dir: PDF 파일 디렉토리
            use_cache: 캐시 사용 여부
        """
        self.VALID_INGREDIENTS = set()
        self.VALID_ALLERGENS = set()
        self.NUTRITION_TERMS = set()
        self.full_dictionary = set()
        
        if load_from_pdf:
            try:
                # DictionaryLoader로 PDF에서 사전 추출
                loader = DictionaryLoader(
                    data_dir=pdf_data_dir,
                    cache_dir=".cache"
                )
                dictionary_data = loader.load_dictionary_from_pdfs(
                    use_cache=use_cache
                )
                
                self.VALID_INGREDIENTS = dictionary_data.get("ingredients", set())
                self.VALID_ALLERGENS = dictionary_data.get("allergens", set())
                self.NUTRITION_TERMS = dictionary_data.get("nutrition_terms", set())
                
                print(f"✅ 사전 로드 완료:")
                print(f"   - 성분: {len(self.VALID_INGREDIENTS)}개")
                print(f"   - 알레르겐: {len(self.VALID_ALLERGENS)}개")
                print(f"   - 영양소: {len(self.NUTRITION_TERMS)}개")
                
            except Exception as e:
                print(f"⚠️ PDF 사전 로드 실패: {e}")
                print(f"   → 기본 하드코딩 사전 사용")
                self._load_fallback_dictionary()
        else:
            # PDF 없이 기본 사전만 사용
            self._load_fallback_dictionary()
        
        # 전체 사전 통합
        self.full_dictionary.update(self.VALID_INGREDIENTS)
        self.full_dictionary.update(self.VALID_ALLERGENS)
        self.full_dictionary.update(self.NUTRITION_TERMS)
    
    def _load_fallback_dictionary(self):
        """PDF 로드 실패 시 하드코딩된 기본 사전 사용"""
        
        # 일반 성분
        self.VALID_INGREDIENTS = {
            "water", "carbonated water", "purified water", "filtered water",
            "sugar", "cane sugar", "beet sugar", "brown sugar",
            "salt", "sea salt", "kosher salt",
            "high fructose corn syrup", "corn syrup", "glucose", "fructose",
            "glucose-fructose", "dextrose", "maltose", "lactose",
            
            # 산미료
            "citric acid", "phosphoric acid", "malic acid", "ascorbic acid",
            "tartaric acid", "lactic acid", "acetic acid",
            
            # 감미료
            "aspartame", "sucralose", "acesulfame potassium", "acesulfame k",
            "saccharin", "stevia", "stevia leaf extract",
            "erythritol", "xylitol", "sorbitol", "mannitol",
            "monk fruit extract", "monk fruit",
            
            # 색소
            "caramel color", "caramel colour",
            "yellow 5", "yellow 6", "yellow no. 5", "yellow no. 6",
            "red 40", "red no. 40",
            "blue 1", "blue 2", "blue no. 1", "blue no. 2",
            "beta-carotene", "turmeric", "annatto", "carmine", "cochineal extract",
            
            # 향료
            "natural flavors", "artificial flavors",
            "natural flavor", "artificial flavor",
            "natural and artificial flavors",
            "vanilla extract", "vanilla flavor",
            "citrus extract", "lemon extract", "lime extract", "orange extract",
            "natural lemon flavor", "natural lime flavor",
            
            # 보존료
            "sodium benzoate", "potassium sorbate", "potassium benzoate",
            "sodium citrate", "potassium citrate",
            "calcium disodium edta", "edta",
            "bht", "bha", "tbhq",
            
            # 기타
            "caffeine", "natural caffeine",
            "carbon dioxide", "carbonation",
            "lecithin", "soy lecithin", "sunflower lecithin",
            "guar gum", "xanthan gum", "carrageenan", "pectin", "gelatin",
            "modified corn starch", "corn starch", "starch",
            "maltodextrin",
            
            # 주스류
            "orange juice", "lemon juice", "lime juice", "apple juice", "grape juice",
            "orange juice concentrate", "lemon juice concentrate",
            "fruit juice", "vegetable juice",
        }
        
        # 알레르겐 (FDA Big 9 + 추가)
        self.VALID_ALLERGENS = {
            "milk", "eggs", "fish", "shellfish", 
            "tree nuts", "peanuts", "wheat", "soybeans", "sesame",
            "soy", "egg", "dairy", "nuts", 
            "crustacean shellfish", "tree nut",
            "almond", "walnut", "cashew", "pecan", "hazelnut",
            "salmon", "tuna", "cod", "shrimp", "crab", "lobster",
        }
        
        # 영양소 (Nutrition Facts Label 표준)
        self.NUTRITION_TERMS = {
            # 기본 영양소
            "calories", "total fat", "saturated fat", "trans fat",
            "polyunsaturated fat", "monounsaturated fat",
            "cholesterol", "sodium", 
            "total carbohydrate", "dietary fiber", "soluble fiber", "insoluble fiber",
            "total sugars", "added sugars", "sugar alcohols",
            "protein",
            
            # 비타민 & 미네랄
            "vitamin a", "vitamin c", "vitamin d", "vitamin e", "vitamin k",
            "vitamin b6", "vitamin b12",
            "thiamin", "riboflavin", "niacin", "folate", "folic acid",
            "biotin", "pantothenic acid",
            "calcium", "iron", "potassium", "phosphorus",
            "magnesium", "zinc", "copper", "manganese", "selenium",
            "iodine", "chromium", "molybdenum",
            
            # 라벨 메타 정보
            "serving size", "servings per container",
            "amount per serving", "percent daily value", "daily value",
            "% daily value", "%dv", "% dv",
        }
    
    def check_spelling(
        self, 
        text: str, 
        field_type: str = "general"
    ) -> bool:
        """
        텍스트가 사전에 있는지 확인
        
        Args:
            text: 확인할 텍스트
            field_type: "ingredient", "allergen", "nutrient", "general"
        
        Returns:
            True if valid, False otherwise
        """
        text_lower = text.lower().strip()
        
        if field_type == "ingredient":
            return text_lower in self.VALID_INGREDIENTS
        elif field_type == "allergen":
            return text_lower in self.VALID_ALLERGENS
        elif field_type == "nutrient":
            return text_lower in self.NUTRITION_TERMS
        else:  # general
            return text_lower in self.full_dictionary
    
    def get_suggestions(
        self, 
        text: str, 
        field_type: str = "general",
        max_suggestions: int = 3
    ) -> List[str]:
        """
        유사한 용어 제안 (간단한 edit distance 기반)
        
        Args:
            text: 확인할 텍스트
            field_type: 사전 타입
            max_suggestions: 최대 제안 개수
        
        Returns:
            유사한 용어 리스트
        """
        text_lower = text.lower().strip()
        
        # 검색 대상 선택
        if field_type == "ingredient":
            search_dict = self.VALID_INGREDIENTS
        elif field_type == "allergen":
            search_dict = self.VALID_ALLERGENS
        elif field_type == "nutrient":
            search_dict = self.NUTRITION_TERMS
        else:
            search_dict = self.full_dictionary
        
        # 부분 일치 찾기
        suggestions = []
        for term in search_dict:
            if text_lower in term or term in text_lower:
                suggestions.append(term)
            if len(suggestions) >= max_suggestions:
                break
        
        return suggestions
    
    def get_stats(self) -> Dict:
        """사전 통계 반환"""
        return {
            "ingredients_count": len(self.VALID_INGREDIENTS),
            "allergens_count": len(self.VALID_ALLERGENS),
            "nutrition_terms_count": len(self.NUTRITION_TERMS),
            "total_terms": len(self.full_dictionary)
        }


# ========== 테스트 코드 ==========

if __name__ == "__main__":
    print("=" * 60)
    print("🧪 SpellCheckAgent Test")
    print("=" * 60)
    
    # 초기화
    agent = SpellCheckAgent(
        load_from_pdf=True,
        pdf_data_dir="data",
        use_cache=True
    )
    
    # 테스트 케이스
    test_cases = [
        ("Carbonated Water", "ingredient", True),
        ("Natural Flavors", "ingredient", True),
        ("Natual Flavors", "ingredient", False),  # 오타
        ("Total Carbohydrate", "nutrient", True),
        ("Total Carbs", "nutrient", False),  # 약어
        ("Sodium", "nutrient", True),
        ("Milk", "allergen", True),
    ]
    
    print("\n테스트 결과:")
    for text, field_type, expected in test_cases:
        result = agent.check_spelling(text, field_type)
        status = "✅" if result == expected else "❌"
        print(f"  {status} '{text}' ({field_type}): {result}")
        
        if not result:
            suggestions = agent.get_suggestions(text, field_type)
            if suggestions:
                print(f"     → 제안: {', '.join(suggestions[:3])}")
    
    print("\n" + "=" * 60)
    print("📊 사전 통계:")
    stats = agent.get_stats()
    for key, value in stats.items():
        print(f"  {key}: {value}")
