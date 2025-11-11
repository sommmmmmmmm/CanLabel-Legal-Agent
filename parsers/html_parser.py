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
                nutrition_facts['serving_size'] = serving_divs[1].get_text(strip=True)
                nutrition_facts['servings_per_container'] = serving_divs[0].get_text(strip=True)
            
            # Calories
            calories_div = nutrition_section.find('div', class_='calories')
            if calories_div:
                calories_text = calories_div.get_text(strip=True)
                calories_match = re.search(r'Calories\s*(\d+)', calories_text)
                if calories_match:
                    nutrition_facts['calories'] = calories_match.group(1)
            
            # Nutrients
            nutrients = {}
            nutrient_divs = nutrition_section.find_all('div', class_='nutrient')
            for div in nutrient_divs:
                text = div.get_text(strip=True)
                # Parse nutrient name and value
                if text:
                    nutrients[len(nutrients)] = text
            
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
            product_type_div = product_info_section.find_next('div')
            if product_type_div:
                type_text = product_type_div.get_text(strip=True)
                type_match = re.search(r'Type:\s*(.+)', type_text)
                if type_match:
                    data['product_type'] = type_match.group(1)
            
            # Best before
            best_before_div = product_info_section.find_next('div', string=re.compile(r'Best Before'))
            if best_before_div:
                data['best_before'] = best_before_div.get_text(strip=True)
        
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
                for nutrient_text in nf['nutrients'].values():
                    lines.append(f"  - {nutrient_text}")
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


