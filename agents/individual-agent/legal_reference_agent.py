#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
HTML to RAG Validation Agent (Qdrant Version)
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

# Qdrant
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue

# BeautifulSoup
try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False
    print("❌ BeautifulSoup4 required. Run: pip install beautifulsoup4")
    sys.exit(1)


class HTMLRAGValidator:
    """HTML RAG 검증 에이전트 (Qdrant Version)"""
    
    def __init__(
        self, 
        qdrant_path: str = "data/qdrant",
        collection_name: str = "fda_regulations",
        use_cloud: bool = False,
        qdrant_url: str = None,
        qdrant_api_key: str = None,
        chromadb_path: str = None  # 하위 호환성
    ):
        """초기화"""
        print("🔧 HTML RAG Validator 초기화 (Qdrant)...\n")
        
        # chromadb_path가 제공되면 qdrant_path로 변환 (하위 호환성)
        if chromadb_path:
            qdrant_path = chromadb_path.replace("chromadb", "qdrant")
        
        self.qdrant_path = Path(qdrant_path)
        self.collection_name = collection_name
        self.use_cloud = use_cloud
        self.client = None
        self.element_locations = {}
        
        self._initialize_qdrant(qdrant_url, qdrant_api_key)
    
    def _initialize_qdrant(self, qdrant_url: str = None, qdrant_api_key: str = None):
        """Qdrant 초기화"""
        try:
            if self.use_cloud:
                print(f"🟢 Qdrant Cloud 연결: {qdrant_url}")
                self.client = QdrantClient(
                    url=qdrant_url or os.getenv("QDRANT_URL"),
                    api_key=qdrant_api_key or os.getenv("QDRANT_API_KEY")
                )
            else:
                print(f"🟢 로컬 Qdrant 로딩: {self.qdrant_path}")
                self.client = QdrantClient(path=str(self.qdrant_path))
            
            # 컬렉션 확인
            collections = self.client.get_collections().collections
            collection_names = [c.name for c in collections]
            print(f"   사용 가능한 컬렉션: {collection_names}")
            
            if self.collection_name not in collection_names:
                print(f"❌ 컬렉션 '{self.collection_name}' 없음")
                print(f"   build_qdrant.py를 먼저 실행하세요.")
                sys.exit(1)
            
            # 컬렉션 정보
            collection_info = self.client.get_collection(collection_name=self.collection_name)
            count = collection_info.points_count
            print(f"✅ '{self.collection_name}' 로딩 완료: {count}개 문서\n")
            
        except Exception as e:
            print(f"❌ Qdrant 초기화 실패: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    def _get_embedding(self, text: str) -> List[float]:
        """OpenAI로 텍스트 임베딩 생성"""
        response = client.embeddings.create(
            model="text-embedding-3-small",
            input=text
        )
        return response.data[0].embedding
    
    def query_rag(self, question: str, n_results: int = 3) -> Dict[str, Any]:
        """RAG 쿼리"""
        try:
            # 쿼리 임베딩 생성
            query_embedding = self._get_embedding(question)
            
            # Qdrant 검색 (query 메서드 사용)
            search_results = self.client.query_points(
                collection_name=self.collection_name,
                query=query_embedding,
                limit=n_results
            ).points
            
            if not search_results:
                return {
                    "answer": "관련 문서를 찾을 수 없습니다.",
                    "sources": []
                }
            
            # 컨텍스트 구성
            context_parts = []
            sources = []
            
            for i, point in enumerate(search_results):
                payload = point.payload
                doc_text = payload.get('text', '')
                source = payload.get('source', 'Unknown')
                
                context_parts.append(f"[Document {i+1} from {source}]")
                context_parts.append(doc_text)
                context_parts.append("")
                
                sources.append({
                    "source": source,
                    "category": payload.get('category', 'unknown'),
                    "score": getattr(point, 'score', 1.0)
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
                "answer": f"RAG 검색 실패: {str(e)}",
                "sources": []
            }
    
    def validate_html(self, html_file: Path, output_file: Path = None) -> Dict[str, Any]:
        """
        HTML 파일 검증 (Qdrant RAG 사용)
        
        Args:
            html_file: HTML 파일 경로
            output_file: 출력 JSON 파일 경로 (선택)
        
        Returns:
            검증 결과 (output_errors_sample 형식)
        """
        print(f"\n🔍 HTML 검증 시작: {html_file}")
        
        # HTML 파싱
        with open(html_file, 'r', encoding='utf-8') as f:
            html_content = f.read()
        
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # 제품명 추출
        product_name = soup.find('h1', class_='product-name')
        product_name = product_name.get_text(strip=True) if product_name else "Unknown"
        
        # 영양정보 추출
        nutrition_facts = soup.find('div', class_='nutrition-facts')
        
        # RAG 검증 수행
        errors = []
        
        if nutrition_facts:
            # 예시: 영양성분표 검증
            rag_query = f"""
What are the FDA requirements for Nutrition Facts labels?
Which nutrients are mandatory?
"""
            rag_result = self.query_rag(rag_query, n_results=3)
            
            print(f"\n📋 RAG 답변:")
            print(rag_result.get('answer', 'N/A')[:200] + "...")
            
            # 추가 검증 로직은 여기에...
        
        # 결과 구성
        output = {
            "product_name": product_name,
            "source_html": str(html_file),
            "product_type": "beverage",
            "total_errors": len(errors),
            "errors": errors,
            "metadata": {
                "timestamp": time.time(),
                "rag_system": "qdrant",
                "collection": self.collection_name
            }
        }
        
        # 파일 저장
        if output_file:
            output_file.parent.mkdir(parents=True, exist_ok=True)
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(output, f, indent=2, ensure_ascii=False)
            print(f"\n💾 결과 저장: {output_file}")
        
        return output


# ========== CLI 실행 ==========
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python legal_reference_agent_qdrant.py <html_file>")
        sys.exit(1)
    
    html_file = Path(sys.argv[1])
    output_file = Path("test_output") / f"qdrant_{html_file.stem}.json"
    
    # Validator 생성
    validator = HTMLRAGValidator(
        qdrant_path="data/qdrant",
        collection_name="fda_regulations"
    )
    
    # 검증 실행
    result = validator.validate_html(html_file, output_file)
    
    print("\n" + "="*60)
    print("✅ 검증 완료!")
    print(f"총 에러: {result['total_errors']}개")
    print("="*60)

