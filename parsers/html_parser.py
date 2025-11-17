"""
HTML Parser for RAG System
HTML 라벨 문서를 파싱하여 텍스트와 메타데이터를 추출

지원:
1. BeautifulSoup - HTML 파싱
2. 구조화된 영양 라벨 정보 추출
3. 제품별 메타데이터 추출
"""

import os
from pathlib import Path
from typing import Dict, List, Any, Optional
import json
import re

try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False
    print("⚠️ BeautifulSoup not installed. Run: pip install beautifulsoup4")


class HTMLDocument:
    """HTML 문서 클래스"""
    
    def __init__(self, 
                 file_path: str,
                 product_name: str,
                 text: str,
                 structured_data: Dict[str, Any],
                 metadata: Dict[str, Any]):
        self.file_path = file_path
        self.product_name = product_name
        self.text = text
        self.structured_data = structured_data
        self.metadata = metadata
        self.file_name = Path(file_path).name
    
    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "file_path": self.file_path,
            "file_name": self.file_name,
            "product_name": self.product_name,
            "text": self.text,
            "text_length": len(self.text),
            "structured_data": self.structured_data,
            "metadata": self.metadata
        }


class HTMLParser:
    """
    HTML 파서
    
    기능:
    1. HTML 라벨 파일 파싱
    2. 영양성분, 원재료, 제조사 정보 추출
    3. 구조화된 데이터 생성
    4. RAG 임베딩용 텍스트 생성
    """
    
    def __init__(self, 
                 html_dir: str = "html_input",
                 cache_dir: str = "data/cache",
                 use_cache: bool = True):
        """
        Args:
            html_dir: HTML 파일이 있는 디렉토리
            cache_dir: 캐시 디렉토리
            use_cache: 캐시 사용 여부
        """
        if not HAS_BS4:
            raise ImportError("BeautifulSoup4 required. Run: pip install beautifulsoup4")
        
        self.html_dir = Path(html_dir)
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        self.use_cache = use_cache
        
        print(f"✅ HTML Parser initialized")
        print(f"   📁 HTML directory: {self.html_dir}")
    
    def parse_html_file(self, file_path: Path) -> Optional[HTMLDocument]:
        """
        HTML 파일 파싱
        
        Args:
            file_path: HTML 파일 경로
            
        Returns:
            HTMLDocument 객체 또는 None
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                html_content = f.read()
            
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # 제품명 추출 (파일명에서)
            product_name = file_path.stem.replace('_', ' ').title()
            
            # 구조화된 데이터 추출
            structured_data = self._extract_structured_data(soup)
            
            # RAG용 텍스트 생성
            rag_text = self._generate_rag_text(product_name, structured_data)
            
            # 메타데이터
            metadata = {
                "source_file": str(file_path),
                "product_type": structured_data.get("product_type", "Unknown"),
                "has_nutrition_facts": bool(structured_data.get("nutrition_facts")),
                "has_ingredients": bool(structured_data.get("ingredients")),
                "ingredient_count": len(structured_data.get("ingredients", []))
            }
            
            return HTMLDocument(
                file_path=str(file_path),
                product_name=product_name,
                text=rag_text,
                structured_data=structured_data,
                metadata=metadata
            )
            
        except Exception as e:
            print(f"❌ Error parsing {file_path}: {e}")
            return None
    
    def _extract_structured_data(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """HTML에서 구조화된 데이터 추출"""
        data = {}
        
        # 1. Nutrition Facts 추출
        nutrition_facts = {}
        nutrition_section = soup.find('div', class_='nutrition-facts')
        if nutrition_section:
            # Serving size
            serving_divs = nutrition_section.find_all('div', class_='serving-size')
            if len(serving_divs) >= 2:
                # 공백 유지: " " 구분자로 join
                nutrition_facts['serving_size'] = " ".join(serving_divs[1].get_text().split())
                nutrition_facts['servings_per_container'] = " ".join(serving_divs[0].get_text().split())
            
            # Calories
            calories_div = nutrition_section.find('div', class_='calories')
            if calories_div:
                calories_text = calories_div.get_text(strip=True)
                calories_match = re.search(r'Calories\s*(\d+)', calories_text)
                if calories_match:
                    nutrition_facts['calories'] = calories_match.group(1)
            
            # Nutrients - 제대로 파싱
            nutrients = {}
            nutrient_divs = nutrition_section.find_all('div', class_='nutrient')
            for div in nutrient_divs:
                spans = div.find_all('span')
                if len(spans) >= 2:
                    # 첫 번째 span: 영양소 이름 + 값 (예: "Total Fat 0g")
                    left_span_text = spans[0].get_text(separator=' ', strip=True)
                    # 두 번째 span: %DV (예: "0%")
                    right_span_text = spans[1].get_text(strip=True)
                    
                    # 영양소 이름 추출 (strong 태그 안의 텍스트)
                    strong_tag = spans[0].find('strong')
                    if strong_tag:
                        nutrient_name = strong_tag.get_text(strip=True)
                        # 값 추출 (strong 제거 후 남은 텍스트)
                        full_text = spans[0].get_text(separator=' ', strip=True)
                        nutrient_value = full_text.replace(nutrient_name, '', 1).strip()
                    else:
                        # Added Sugars 특별 처리 (예: "Includes 27g Added Sugars")
                        if left_span_text.startswith("Includes") and "Added Sugars" in left_span_text:
                            nutrient_name = "Added Sugars"
                            # "Includes 27g Added Sugars" -> "27g"
                            amount_match = re.search(r'(\d+g?)', left_span_text)
                            nutrient_value = amount_match.group(1) if amount_match else ""
                        else:
                            # 일반 영양소: 숫자 전까지를 이름으로 추출
                            # 예: "Total Sugars 27g" -> name="Total Sugars", value="27g"
                            match = re.match(r'^([A-Za-z\s]+?)\s+(\d+.*)', left_span_text)
                            if match:
                                nutrient_name = match.group(1).strip()
                                nutrient_value = match.group(2).strip()
                            else:
                                # 매칭 실패시 전체 텍스트를 이름으로 사용
                                nutrient_name = left_span_text
                                nutrient_value = ""
                    
                    # 저장: 영양소 이름을 키로 사용
                    if nutrient_name:
                        nutrients[nutrient_name] = {
                            "amount": nutrient_value,
                            "daily_value": right_span_text if right_span_text else None
                        }
                elif len(spans) == 1:
                    # span이 하나만 있는 경우 (예: Total Sugars)
                    full_text = spans[0].get_text(separator=' ', strip=True)
                    # 이름과 값 분리 시도
                    match = re.match(r'([A-Za-z\s]+?)\s+(\d+.*)', full_text)
                    if match:
                        nutrient_name = match.group(1).strip()
                        nutrient_value = match.group(2).strip()
                        nutrients[nutrient_name] = {
                            "amount": nutrient_value,
                            "daily_value": None
                        }
            
            nutrition_facts['nutrients'] = nutrients
        
        data['nutrition_facts'] = nutrition_facts
        
        # 2. Ingredients 추출
        ingredients_section = soup.find('div', class_='section-title', string='INGREDIENTS:')
        if ingredients_section:
            ingredients_text = ingredients_section.find_next('div').get_text(strip=True)
            # Split by comma or period
            ingredients = [ing.strip() for ing in re.split(r'[,.]', ingredients_text) if ing.strip()]
            data['ingredients'] = ingredients
        
        # 3. Manufacturer 추출
        manufacturer_section = soup.find('div', class_='section-title', string='MANUFACTURED BY:')
        if manufacturer_section:
            manufacturer_text = manufacturer_section.find_next('div').get_text(strip=True)
            data['manufacturer'] = manufacturer_text
        
        # 4. Storage 추출
        storage_section = soup.find('div', class_='section-title', string='STORAGE:')
        if storage_section:
            storage_text = storage_section.find_next('div').get_text(strip=True)
            data['storage'] = storage_text
        
        # 5. Cautions 추출
        cautions_section = soup.find('div', class_='section-title', string='CAUTIONS:')
        if cautions_section:
            cautions = []
            next_div = cautions_section.find_next('div')
            while next_div and next_div.get('class') != ['section-title']:
                text = next_div.get_text(strip=True)
                if text and text.startswith('•'):
                    cautions.append(text[1:].strip())
                next_div = next_div.find_next_sibling('div')
            data['cautions'] = cautions
        
        # 6. Product Info 추출
        product_info_section = soup.find('div', class_='section-title', string='PRODUCT INFO:')
        if product_info_section:
            # Type 추출
            product_type_div = product_info_section.find_next('div')
            if product_type_div:
                type_text = product_type_div.get_text(strip=True)
                type_match = re.search(r'Type:\s*(.+)', type_text)
                if type_match:
                    data['product_type'] = type_match.group(1)
            
            # Best Before 추출 (Product Info 섹션 내 모든 div 검색)
            section_parent = product_info_section.parent
            if section_parent:
                for div in section_parent.find_all('div'):
                    text = div.get_text(strip=True)
                    if 'Best Before' in text:
                        best_before_match = re.search(r'Best Before:\s*(.+)', text)
                        if best_before_match:
                            data['best_before'] = best_before_match.group(1)
                        break
        
        return data
    
    def _generate_rag_text(self, product_name: str, structured_data: Dict[str, Any]) -> str:
        """
        RAG 임베딩용 텍스트 생성
        
        구조화된 형태로 생성하여 검색 품질 향상
        """
        lines = [
            f"# Product Label Information: {product_name}",
            ""
        ]
        
        # Product Type
        if structured_data.get('product_type'):
            lines.append(f"## Product Type")
            lines.append(f"{structured_data['product_type']}")
            lines.append("")
        
        # Nutrition Facts
        if structured_data.get('nutrition_facts'):
            nf = structured_data['nutrition_facts']
            lines.append("## Nutrition Facts")
            
            if nf.get('serving_size'):
                lines.append(f"Serving size: {nf['serving_size']}")
            if nf.get('servings_per_container'):
                lines.append(f"Servings per container: {nf['servings_per_container']}")
            if nf.get('calories'):
                lines.append(f"Calories: {nf['calories']}")
            
            if nf.get('nutrients'):
                lines.append("\nNutrients:")
                for nutrient_name, nutrient_data in nf['nutrients'].items():
                    if isinstance(nutrient_data, dict):
                        amount = nutrient_data.get('amount', '')
                        dv = nutrient_data.get('daily_value', '')
                        if dv:
                            lines.append(f"  - {nutrient_name}: {amount} ({dv} DV)")
                        else:
                            lines.append(f"  - {nutrient_name}: {amount}")
                    else:
                        # 하위 호환성 (이전 형식)
                        lines.append(f"  - {nutrient_data}")
            lines.append("")
        
        # Ingredients
        if structured_data.get('ingredients'):
            lines.append("## Ingredients")
            lines.append(", ".join(structured_data['ingredients']))
            lines.append("")
        
        # Manufacturer
        if structured_data.get('manufacturer'):
            lines.append("## Manufacturer")
            lines.append(structured_data['manufacturer'])
            lines.append("")
        
        # Storage
        if structured_data.get('storage'):
            lines.append("## Storage Instructions")
            lines.append(structured_data['storage'])
            lines.append("")
        
        # Cautions
        if structured_data.get('cautions'):
            lines.append("## Cautions and Warnings")
            for caution in structured_data['cautions']:
                lines.append(f"  - {caution}")
            lines.append("")
        
        # Best Before
        if structured_data.get('best_before'):
            lines.append("## Best Before")
            lines.append(structured_data['best_before'])
            lines.append("")
        
        return "\n".join(lines)
    
    def parse_all_html_files(self) -> List[HTMLDocument]:
        """
        디렉토리의 모든 HTML 파일 파싱
        
        Returns:
            HTMLDocument 리스트
        """
        documents = []
        
        if not self.html_dir.exists():
            print(f"❌ HTML directory not found: {self.html_dir}")
            return documents
        
        html_files = list(self.html_dir.glob("*.html"))
        print(f"📁 Found {len(html_files)} HTML files")
        
        for html_file in html_files:
            print(f"   ⚙️ Parsing: {html_file.name}")
            
            # 캐시 확인
            cache_file = self.cache_dir / f"{html_file.stem}_parsed.json"
            
            if self.use_cache and cache_file.exists():
                try:
                    with open(cache_file, 'r', encoding='utf-8') as f:
                        cached_data = json.load(f)
                    doc = HTMLDocument(
                        file_path=cached_data['file_path'],
                        product_name=cached_data['product_name'],
                        text=cached_data['text'],
                        structured_data=cached_data['structured_data'],
                        metadata=cached_data['metadata']
                    )
                    documents.append(doc)
                    print(f"      ✅ Loaded from cache")
                    continue
                except Exception as e:
                    print(f"      ⚠️ Cache read error: {e}")
            
            # 파싱
            doc = self.parse_html_file(html_file)
            if doc:
                documents.append(doc)
                
                # 캐시 저장
                if self.use_cache:
                    try:
                        with open(cache_file, 'w', encoding='utf-8') as f:
                            json.dump(doc.to_dict(), f, indent=2, ensure_ascii=False)
                    except Exception as e:
                        print(f"      ⚠️ Cache write error: {e}")
                
                print(f"      ✅ Parsed ({len(doc.text)} chars)")
        
        print(f"\n✅ Parsed {len(documents)} HTML documents")
        return documents
    
    def export_to_json(self, documents: List[HTMLDocument], output_file: str):
        """
        파싱된 문서를 JSON으로 저장
        
        Args:
            documents: HTMLDocument 리스트
            output_file: 출력 파일 경로
        """
        output_data = [doc.to_dict() for doc in documents]
        
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        print(f"✅ Exported to: {output_path}")


def main():
    """테스트 및 예제"""
    parser = HTMLParser(html_dir="html_input")
    
    # 모든 HTML 파일 파싱
    documents = parser.parse_all_html_files()
    
    # 결과 출력
    print("\n" + "="*60)
    print("📊 Parsing Results")
    print("="*60)
    
    for doc in documents:
        print(f"\n🏷️ {doc.product_name}")
        print(f"   Product Type: {doc.structured_data.get('product_type', 'N/A')}")
        print(f"   Ingredients: {len(doc.structured_data.get('ingredients', []))} items")
        print(f"   Text Length: {len(doc.text)} chars")
        print(f"   Sample Text (first 200 chars):")
        print(f"   {doc.text[:200]}...")
    
    # JSON 저장
    parser.export_to_json(documents, "data/parsed_html_documents.json")
    
    print("\n" + "="*60)
    print("✅ HTML Parsing Complete!")
    print("="*60)


if __name__ == "__main__":
    main()


