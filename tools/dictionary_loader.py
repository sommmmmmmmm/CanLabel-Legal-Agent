#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
PDF 기반 사전 로더 (Dictionary Loader)
FDA 규정 PDF 문서에서 성분, 알레르겐, 영양정보 용어를 추출하여 동적 사전을 생성합니다.
"""

from typing import Dict, List, Set, Optional
import os
import json
import pickle
from pathlib import Path
import re
from datetime import datetime, timedelta

try:
    from langchain_community.document_loaders import PyPDFLoader
    from langchain.text_splitter import RecursiveCharacterTextSplitter
    HAS_LANGCHAIN = True
except ImportError:
    HAS_LANGCHAIN = False
    print("Warning: langchain not installed. Install with: pip install langchain langchain-community pypdf")


class DictionaryLoader:
    """
    PDF 문서에서 사전을 추출하는 로더
    
    기능:
    - FDA 규정 PDF에서 성분 목록 추출
    - 알레르겐 목록 추출
    - 영양정보 표준 용어 추출
    - 캐싱으로 성능 최적화
    """
    
    # 성분 추출 패턴
    INGREDIENT_PATTERNS = [
        r'(?:ingredient|component|additive|substance)(?:s)?:\s*([a-z][a-z\s\-,]+)',
        r'([a-z][a-z\s]+(?:syrup|acid|extract|color|oil|powder|concentrate))',
        r'(?:including|such as|e\.g\.|like):\s*([a-z][a-z\s\-,]+)',
    ]
    
    # 알레르겐 키워드
    ALLERGEN_KEYWORDS = [
        "major food allergen", "allergen", "allergenic", 
        "milk", "egg", "fish", "shellfish", "tree nut", "peanut", 
        "wheat", "soybean", "sesame"
    ]
    
    # 영양정보 용어 패턴
    NUTRITION_PATTERNS = [
        r'(total\s+\w+)',
        r'(saturated\s+\w+)',
        r'(trans\s+\w+)',
        r'(added\s+\w+)',
        r'(dietary\s+\w+)',
        r'(vitamin\s+[a-z\d]+)',
    ]
    
    def __init__(self, 
                 data_dir: str = "data",
                 cache_dir: str = ".cache",
                 cache_ttl_hours: int = 24):
        """
        Args:
            data_dir: PDF 문서가 있는 디렉토리
            cache_dir: 캐시 파일 저장 디렉토리
            cache_ttl_hours: 캐시 유효 시간 (시간)
        """
        self.data_dir = Path(data_dir)
        self.cache_dir = Path(cache_dir)
        self.cache_ttl = timedelta(hours=cache_ttl_hours)
        
        # 캐시 디렉토리 생성
        self.cache_dir.mkdir(exist_ok=True)
        
        if not HAS_LANGCHAIN:
            print("Warning: PDF loading will not work without langchain")
    
    def load_dictionary_from_pdfs(self, 
                                  pdf_paths: List[str] = None,
                                  use_cache: bool = True) -> Dict[str, Set[str]]:
        """
        PDF 파일들에서 사전을 추출합니다.
        
        Args:
            pdf_paths: PDF 파일 경로 리스트 (없으면 자동 탐색)
            use_cache: 캐시 사용 여부
        
        Returns:
            {
                "ingredients": Set[str],
                "allergens": Set[str],
                "nutrition_terms": Set[str]
            }
        """
        # 캐시 확인
        if use_cache:
            cached = self._load_from_cache()
            if cached:
                print(f"✅ 캐시에서 사전 로드 완료")
                return cached
        
        # PDF 경로 자동 탐색
        if pdf_paths is None:
            pdf_paths = self._find_pdf_files()
        
        if not pdf_paths:
            print("⚠️  PDF 파일을 찾을 수 없습니다. 기본 사전을 사용합니다.")
            return self._get_default_dictionary()
        
        print(f"📚 {len(pdf_paths)}개 PDF 파일에서 사전 추출 중...")
        
        # PDF에서 텍스트 추출
        all_text = ""
        for pdf_path in pdf_paths:
            try:
                text = self._extract_text_from_pdf(pdf_path)
                all_text += "\n\n" + text
                print(f"  ✓ {Path(pdf_path).name}")
            except Exception as e:
                print(f"  ✗ {Path(pdf_path).name}: {str(e)}")
        
        # 사전 추출
        dictionary = {
            "ingredients": self._extract_ingredients(all_text),
            "allergens": self._extract_allergens(all_text),
            "nutrition_terms": self._extract_nutrition_terms(all_text)
        }
        
        print(f"\n추출 결과:")
        print(f"  - 성분: {len(dictionary['ingredients'])}개")
        print(f"  - 알레르겐: {len(dictionary['allergens'])}개")
        print(f"  - 영양정보 용어: {len(dictionary['nutrition_terms'])}개")
        
        # 캐시 저장
        if use_cache:
            self._save_to_cache(dictionary)
        
        return dictionary
    
    def _find_pdf_files(self) -> List[str]:
        """data 디렉토리에서 PDF 파일을 찾습니다."""
        pdf_files = []
        
        if not self.data_dir.exists():
            return pdf_files
        
        # 재귀적으로 PDF 찾기
        for pdf_path in self.data_dir.rglob("*.pdf"):
            pdf_files.append(str(pdf_path))
        
        return pdf_files
    
    def _extract_text_from_pdf(self, pdf_path: str) -> str:
        """PDF에서 텍스트를 추출합니다."""
        if not HAS_LANGCHAIN:
            raise ImportError("langchain is required for PDF loading")
        
        loader = PyPDFLoader(pdf_path)
        pages = loader.load()
        
        # 모든 페이지의 텍스트 결합
        text = "\n\n".join([page.page_content for page in pages])
        return text
    
    def _extract_ingredients(self, text: str) -> Set[str]:
        """텍스트에서 성분명을 추출합니다."""
        ingredients = set()
        
        # 소문자로 변환
        text_lower = text.lower()
        
        # 패턴 매칭
        for pattern in self.INGREDIENT_PATTERNS:
            matches = re.finditer(pattern, text_lower, re.IGNORECASE | re.MULTILINE)
            for match in matches:
                # 매칭된 텍스트를 쉼표로 분리
                items = match.group(1).split(',')
                for item in items:
                    cleaned = item.strip()
                    # 유효한 성분명 필터링 (3자 이상, 알파벳 포함)
                    if len(cleaned) >= 3 and re.search(r'[a-z]', cleaned):
                        ingredients.add(cleaned)
        
        # 일반적인 성분 추가 (하드코딩된 기본값과 병합)
        ingredients.update(self._get_common_ingredients())
        
        return ingredients
    
    def _extract_allergens(self, text: str) -> Set[str]:
        """텍스트에서 알레르겐을 추출합니다."""
        allergens = set()
        
        text_lower = text.lower()
        
        # FDA Big 9 알레르겐 찾기
        for keyword in self.ALLERGEN_KEYWORDS:
            if keyword in text_lower:
                allergens.add(keyword)
        
        # 기본 알레르겐 추가
        allergens.update([
            "milk", "eggs", "fish", "shellfish", "tree nuts", "peanuts",
            "wheat", "soybeans", "sesame",
            "soy", "egg", "dairy", "nuts", "crustacean shellfish"
        ])
        
        return allergens
    
    def _extract_nutrition_terms(self, text: str) -> Set[str]:
        """텍스트에서 영양정보 용어를 추출합니다."""
        terms = set()
        
        text_lower = text.lower()
        
        # 패턴 매칭
        for pattern in self.NUTRITION_PATTERNS:
            matches = re.finditer(pattern, text_lower, re.IGNORECASE)
            for match in matches:
                term = match.group(1).strip()
                if len(term) >= 4:
                    terms.add(term)
        
        # 기본 영양정보 용어 추가
        terms.update([
            "calories", "total fat", "saturated fat", "trans fat",
            "cholesterol", "sodium", "total carbohydrate", "dietary fiber",
            "total sugars", "added sugars", "protein", "vitamin d", "calcium",
            "iron", "potassium", "serving size", "servings per container",
            "amount per serving", "percent daily value", "daily value"
        ])
        
        return terms
    
    def _get_common_ingredients(self) -> Set[str]:
        """일반적인 성분 기본 세트를 반환합니다."""
        return {
            "water", "carbonated water", "sugar", "salt", "oil",
            "high fructose corn syrup", "corn syrup", "glucose", "fructose",
            "citric acid", "phosphoric acid", "malic acid", "ascorbic acid",
            "aspartame", "sucralose", "acesulfame potassium", "acesulfame k",
            "saccharin", "stevia", "erythritol", "xylitol", "sorbitol",
            "caramel color", "yellow 5", "yellow 6", "red 40", "blue 1", "blue 2",
            "beta-carotene", "turmeric", "annatto", "carmine", "cochineal extract",
            "natural flavors", "artificial flavors", "natural flavor", "artificial flavor",
            "vanilla extract", "citrus extract",
            "sodium benzoate", "potassium sorbate", "sodium citrate", "potassium citrate",
            "calcium disodium edta", "bht", "bha", "tbhq",
            "caffeine",
            "lecithin", "soy lecithin", "sunflower lecithin",
            "guar gum", "xanthan gum", "carrageenan", "pectin", "gelatin",
            "orange juice", "lemon juice", "apple juice", "grape juice",
            "orange juice concentrate", "lemon juice concentrate",
            "natural caffeine", "modified corn starch", "corn starch",
            "maltodextrin", "dextrose", "lactose", "whey", "milk",
        }
    
    def _get_default_dictionary(self) -> Dict[str, Set[str]]:
        """기본 사전을 반환합니다 (PDF 로드 실패시)."""
        return {
            "ingredients": self._get_common_ingredients(),
            "allergens": {
                "milk", "eggs", "fish", "shellfish", "tree nuts", "peanuts",
                "wheat", "soybeans", "sesame",
                "soy", "egg", "dairy", "nuts", "crustacean shellfish"
            },
            "nutrition_terms": {
                "calories", "total fat", "saturated fat", "trans fat",
                "cholesterol", "sodium", "total carbohydrate", "dietary fiber",
                "total sugars", "added sugars", "protein", "vitamin d", "calcium",
                "iron", "potassium", "serving size", "servings per container",
                "amount per serving", "percent daily value", "daily value"
            }
        }
    
    def _get_cache_path(self) -> Path:
        """캐시 파일 경로를 반환합니다."""
        return self.cache_dir / "spell_check_dictionary.pkl"
    
    def _load_from_cache(self) -> Optional[Dict[str, Set[str]]]:
        """캐시에서 사전을 로드합니다."""
        cache_path = self._get_cache_path()
        
        if not cache_path.exists():
            return None
        
        # 캐시 유효 기간 확인
        cache_age = datetime.now() - datetime.fromtimestamp(cache_path.stat().st_mtime)
        if cache_age > self.cache_ttl:
            print(f"⏰ 캐시가 만료되었습니다 (생성: {cache_age.total_seconds() / 3600:.1f}시간 전)")
            return None
        
        try:
            with open(cache_path, 'rb') as f:
                dictionary = pickle.load(f)
            return dictionary
        except Exception as e:
            print(f"⚠️  캐시 로드 실패: {str(e)}")
            return None
    
    def _save_to_cache(self, dictionary: Dict[str, Set[str]]):
        """캐시에 사전을 저장합니다."""
        cache_path = self._get_cache_path()
        
        try:
            with open(cache_path, 'wb') as f:
                pickle.dump(dictionary, f)
            print(f"💾 캐시 저장 완료: {cache_path}")
        except Exception as e:
            print(f"⚠️  캐시 저장 실패: {str(e)}")
    
    def clear_cache(self):
        """캐시를 삭제합니다."""
        cache_path = self._get_cache_path()
        if cache_path.exists():
            cache_path.unlink()
            print(f"🗑️  캐시 삭제 완료")
        else:
            print(f"ℹ️  캐시 파일이 없습니다")
    
    def export_dictionary(self, 
                         dictionary: Dict[str, Set[str]], 
                         output_path: str = "dictionary.json"):
        """사전을 JSON 파일로 내보냅니다."""
        # Set을 List로 변환
        export_data = {
            key: sorted(list(value)) 
            for key, value in dictionary.items()
        }
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, indent=2, ensure_ascii=False)
        
        print(f"📤 사전 내보내기 완료: {output_path}")
    
    def load_from_json(self, json_path: str) -> Dict[str, Set[str]]:
        """JSON 파일에서 사전을 불러옵니다."""
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # List를 Set으로 변환
        dictionary = {
            key: set(value) 
            for key, value in data.items()
        }
        
        print(f"📥 사전 불러오기 완료: {json_path}")
        return dictionary


if __name__ == "__main__":
    # 테스트
    print("=" * 70)
    print("  PDF 기반 사전 로더 테스트")
    print("=" * 70)
    
    loader = DictionaryLoader(data_dir="data", cache_dir=".cache")
    
    # 1. PDF에서 사전 로드
    print("\n[1] PDF에서 사전 추출")
    print("-" * 70)
    dictionary = loader.load_dictionary_from_pdfs(use_cache=True)
    
    # 2. 샘플 출력
    print("\n[2] 추출된 성분 샘플 (최대 20개)")
    print("-" * 70)
    for i, ingredient in enumerate(sorted(list(dictionary['ingredients']))[:20], 1):
        print(f"  {i}. {ingredient}")
    
    print("\n[3] 추출된 알레르겐")
    print("-" * 70)
    for allergen in sorted(dictionary['allergens']):
        print(f"  - {allergen}")
    
    print("\n[4] 영양정보 용어 샘플 (최대 15개)")
    print("-" * 70)
    for i, term in enumerate(sorted(list(dictionary['nutrition_terms']))[:15], 1):
        print(f"  {i}. {term}")
    
    # 3. JSON 내보내기
    print("\n[5] JSON 내보내기")
    print("-" * 70)
    loader.export_dictionary(dictionary, "dictionary_export.json")
    
    print("\n✅ 테스트 완료")











