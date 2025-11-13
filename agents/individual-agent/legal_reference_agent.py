#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
HTML to RAG Validation Agent
HTML 파일을 input으로 받아 RAG 검증 후 지정된 구조의 JSON 출력

구조:
- location: selector + element_type
- missing / incorrect 구분
- reference: regulation + guidance + sources
"""

import os
import sys
import json
import time
import re
from pathlib import Path
from typing import Dict, List, Any, Optional
from dotenv import load_dotenv

load_dotenv()

# OpenAI
from openai import OpenAI
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# ChromaDB
import chromadb
from chromadb.utils import embedding_functions

# BeautifulSoup
try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False
    print("❌ BeautifulSoup4 required. Run: pip install beautifulsoup4")
    sys.exit(1)


class HTMLRAGValidator:
    """HTML RAG 검증 에이전트"""
    
    def __init__(self, chromadb_path: str = "data/chromadb"):
        """초기화"""
        print("🔧 HTML RAG Validator 초기화...\n")
        
        self.chromadb_path = Path(chromadb_path)
        self.client = None
        self.collection = None
        self.element_locations = {}
        
        self._initialize_chromadb()
    
    def _initialize_chromadb(self):
        """ChromaDB 초기화"""
        try:
            print(f"🔵 ChromaDB 로딩: {self.chromadb_path}")
            
            # Persistent client
            self.client = chromadb.PersistentClient(path=str(self.chromadb_path))
            
            # OpenAI embedding
            openai_ef = embedding_functions.OpenAIEmbeddingFunction(
                api_key=os.getenv("OPENAI_API_KEY"),
                model_name="text-embedding-3-small"
            )
            
            # 컬렉션 목록
            collections = self.client.list_collections()
            print(f"   사용 가능한 컬렉션: {[c.name for c in collections]}")
            
            if not collections:
                print("❌ ChromaDB 컬렉션 없음")
                sys.exit(1)
            
            # 첫 번째 컬렉션 사용
            collection_name = collections[0].name
            self.collection = self.client.get_collection(
                name=collection_name,
                embedding_function=openai_ef
            )
            
            count = self.collection.count()
            print(f"✅ '{collection_name}' 로딩 완료: {count}개 문서\n")
            
        except Exception as e:
            print(f"❌ ChromaDB 초기화 실패: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    def query_rag(self, question: str, n_results: int = 3) -> Dict[str, Any]:
        """RAG 쿼리"""
        try:
            # ChromaDB 검색
            results = self.collection.query(
                query_texts=[question],
                n_results=n_results
            )
            
            if not results['documents'][0]:
                return {
                    "answer": "관련 문서를 찾을 수 없습니다.",
                    "sources": []
                }
            
            # 컨텍스트 구성
            context_parts = []
            sources = []
            
            for i, (doc, metadata) in enumerate(zip(results['documents'][0], results['metadatas'][0])):
                source = metadata.get('source', 'Unknown')
                context_parts.append(f"[Document {i+1} from {source}]")
                context_parts.append(doc)
                context_parts.append("")
                
                sources.append({
                    "source": source,
                    "category": metadata.get('category', 'unknown')
                })
            
            context = "\n".join(context_parts)
            
            # LLM 답변 생성
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": """You are an FDA food labeling regulations expert.
Answer questions based on the provided FDA documents.
Be specific and cite regulation references (e.g., 21 CFR 101.9)."""
                    },
                    {
                        "role": "user",
                        "content": f"""FDA Documents Context:
{context}

Question: {question}

Provide a detailed answer with specific FDA regulation references."""
                    }
                ],
                temperature=0.3,
                max_tokens=800
            )
            
            answer = response.choices[0].message.content
            
            return {
                "answer": answer,
                "sources": sources
            }
            
        except Exception as e:
            print(f"      ⚠️  RAG 오류: {e}")
            return {
                "answer": f"쿼리 실패: {str(e)}",
                "sources": []
            }
    
    def get_css_selector(self, element) -> str:
        """CSS selector 생성"""
        if not element:
            return ""
        
        # 간단한 selector 생성
        classes = element.get("class", [])
        if classes:
            return f"{element.name}.{'.'.join(classes)}"
        return element.name
    
    def parse_html(self, html_file: Path) -> tuple[BeautifulSoup, Dict[str, Any]]:
        """HTML 파싱 + 기본 데이터 추출"""
        with open(html_file, 'r', encoding='utf-8') as f:
            html_content = f.read()
        
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # 기본 정보 추출
        label_data = {
            "product_name": html_file.stem.replace('_', ' ').title(),
            "product_type": None,
            "nutrition_facts": {},
            "ingredients": {}
        }
        
        # Product Type
        product_info_section = soup.find('div', class_='section-title', string='PRODUCT INFO:')
        if product_info_section:
            type_div = product_info_section.find_next('div')
            if type_div and 'Type:' in type_div.get_text():
                type_match = re.search(r'Type:\s*(.+)', type_div.get_text(strip=True))
                if type_match:
                    label_data["product_type"] = type_match.group(1)
        
        # Nutrition Facts 섹션 찾기
        nutrition_section = soup.find('div', class_='nutrition-facts')
        if nutrition_section:
            # 영양소 파싱
            nutrient_divs = nutrition_section.find_all('div', class_='nutrient')
            for div in nutrient_divs:
                text = div.get_text(strip=True).lower()
                if 'vitamin d' in text or 'calcium' in text or 'iron' in text or 'potassium' in text:
                    # 이미 있는 경우
                    if 'vitamin d' in text:
                        label_data["nutrition_facts"]["vitamin_d"] = True
                    elif 'calcium' in text:
                        label_data["nutrition_facts"]["calcium"] = True
                    elif 'iron' in text:
                        label_data["nutrition_facts"]["iron"] = True
                    elif 'potassium' in text:
                        label_data["nutrition_facts"]["potassium"] = True
        
        # Ingredients 섹션
        ingredients_section = soup.find('div', class_='section-title', string='INGREDIENTS:')
        if ingredients_section:
            ingredients_div = ingredients_section.find_next('div')
            if ingredients_div:
                ingredients_text = ingredients_div.get_text(strip=True)
                label_data["ingredients"]["text"] = ingredients_text
        
        return soup, label_data
    
    def validate_html(self, html_file: Path) -> Dict[str, Any]:
        """HTML 파일 검증"""
        product_name = html_file.stem.replace('_', ' ').title()
        print(f"📄 처리 중: {product_name}")
        
        # 1. HTML 파싱
        print(f"  ├─ HTML 파싱...")
        soup, label_data = self.parse_html(html_file)
        print(f"  │  └─ ✅ 완료")
        
        # 2. RAG 검증
        print(f"  ├─ RAG 검증...")
        errors = []
        
        # Nutrition Facts 검증
        nutrition_section = soup.find('div', class_='nutrition-facts')
        nutrition_selector = self.get_css_selector(nutrition_section) if nutrition_section else "div.nutrition-facts"
        
        # 권장 영양소 체크
        optional_nutrients = {
            "vitamin_d": "Vitamin D",
            "calcium": "Calcium",
            "iron": "Iron",
            "potassium": "Potassium"
        }
        
        missing_nutrients = [name for key, name in optional_nutrients.items() 
                           if not label_data["nutrition_facts"].get(key)]
        
        if missing_nutrients:
            rag = self.query_rag(
                f"Are {', '.join(missing_nutrients)} required on FDA nutrition labels?"
            )
            
            for key, name in optional_nutrients.items():
                if not label_data["nutrition_facts"].get(key):
                    errors.append({
                        "location": {
                            "selector": nutrition_selector,
                            "element_type": "nutrition-facts"
                        },
                        "missing": {
                            "item": name,
                            "severity": "warning",
                            "message": f"{name} 권장 영양소"
                        },
                        "reference": {
                            "regulation": "21 CFR 101.9(c)(8)(ii)",
                            "guidance": rag["answer"][:200] + "...",
                            "sources": rag["sources"][:2]
                        }
                    })
        
        # Ingredients 검증
        ingredients_section = soup.find('div', class_='section-title', string='INGREDIENTS:')
        if ingredients_section:
            section_parent = ingredients_section.parent
            section_selector = self.get_css_selector(section_parent) if section_parent else "div.section"
            
            # 성분 순서
            if label_data["ingredients"].get("text"):
                rag_order = self.query_rag(
                    "In what order must ingredients be listed on FDA labels?"
                )
                
                errors.append({
                    "location": {
                        "selector": section_selector,
                        "element_type": "ingredients-section"
                    },
                    "incorrect": {
                        "current_value": label_data["ingredients"]["text"],
                        "issue": "성분 순서가 무게 순서대로 나열되어야 함",
                        "severity": "info",
                        "message": f"성분 순서 확인 ({len(label_data['ingredients']['text'].split(','))}개)"
                    },
                    "reference": {
                        "regulation": "21 CFR 101.4(a)",
                        "guidance": rag_order["answer"][:200] + "...",
                        "sources": rag_order["sources"][:2]
                    }
                })
            
            # 알레르겐 정보
            rag_allergen = self.query_rag(
                "What are FDA allergen labeling requirements?"
            )
            
            errors.append({
                "location": {
                    "selector": section_selector,
                    "element_type": "ingredients-section"
                },
                "missing": {
                    "item": "Allergen information",
                    "severity": "info",
                    "message": "알레르겐 정보 권장"
                },
                "reference": {
                    "regulation": "FALCPA",
                    "guidance": rag_allergen["answer"][:200] + "...",
                    "sources": rag_allergen["sources"][:2]
                }
            })
        
        print(f"  │  └─ ✅ 검증 완료 ({len(errors)} errors)")
        
        # 3. 최종 JSON 구성
        result = {
            "product_name": label_data["product_name"],
            "source_html": html_file.name,
            "product_type": label_data["product_type"],
            "total_errors": len(errors),
            "errors": errors
        }
        
        print(f"  └─ ✅ 완료")
        print()
        
        return result
    
    def process_html_files(self, html_input_dir: str, output_dir: str):
        """HTML 파일들 일괄 처리"""
        html_dir = Path(html_input_dir)
        out_dir = Path(output_dir)
        out_dir.mkdir(exist_ok=True)
        
        html_files = sorted(html_dir.glob("*.html"))
        
        if not html_files:
            print(f"❌ HTML 파일 없음: {html_dir}")
            return
        
        print("="*60)
        print(f"🚀 HTML 파일 처리 시작: {len(html_files)}개")
        print("="*60)
        print()
        
        for i, html_file in enumerate(html_files, 1):
            print(f"[{i}/{len(html_files)}]")
            
            result = self.validate_html(html_file)
            
            # JSON 저장
            output_file = out_dir / f"{html_file.stem}_errors.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, indent=2, ensure_ascii=False)
            
            print(f"💾 저장: {output_file.name}\n")
            time.sleep(0.3)  # API 레이트 리밋
        
        print("="*60)
        print(f"✅ 완료: {len(html_files)}개 파일 처리됨")
        print(f"💾 출력: {out_dir.absolute()}")
        print("="*60)


def main():
    """메인 실행"""
    try:
        validator = HTMLRAGValidator(chromadb_path="data/chromadb")
        
        validator.process_html_files(
            html_input_dir="html_input",
            output_dir="output_errors"
        )
        
    except KeyboardInterrupt:
        print("\n\n⚠️ 사용자 중단")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ 오류 발생: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()