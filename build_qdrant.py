#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Qdrant Builder
data/ 폴더의 모든 PDF 문서를 파싱하여 Qdrant에 임베딩
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from typing import List, Dict, Any
import uuid

load_dotenv()

# Qdrant + OpenAI
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from openai import OpenAI

# PDF Parser와 Chunker
from parsers.pdf_parser import PDFParser
from data.optimized_chunker import OptimizedChunker


def get_embedding(text: str, openai_client: OpenAI) -> List[float]:
    """OpenAI로 텍스트 임베딩 생성"""
    response = openai_client.embeddings.create(
        model="text-embedding-3-small",
        input=text
    )
    return response.data[0].embedding


def build_qdrant(
    data_dir: str = "data",
    qdrant_path: str = "data/qdrant",
    collection_name: str = "fda_regulations",
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
    overwrite: bool = False,
    use_cloud: bool = False,
    qdrant_url: str = None,
    qdrant_api_key: str = None
):
    """
    Qdrant 빌드
    
    Args:
        data_dir: PDF 파일들이 있는 디렉토리
        qdrant_path: Qdrant 저장 경로 (로컬 모드)
        collection_name: 컬렉션 이름
        chunk_size: 청크 크기
        chunk_overlap: 청크 오버랩
        overwrite: 기존 컬렉션 덮어쓰기 여부
        use_cloud: Qdrant Cloud 사용 여부
        qdrant_url: Qdrant Cloud URL
        qdrant_api_key: Qdrant Cloud API 키
    """
    
    print("="*80)
    print("Qdrant Builder")
    print("="*80)
    print()
    
    # 1. PDF 파싱
    print("📚 Step 1: PDF 파싱...")
    parser = PDFParser(
        data_dir=data_dir,
        cache_dir=f"{data_dir}/cache",
        use_cache=True,
        prefer_pdfplumber=True,
        use_smart_chunking=False  # 수동으로 청킹할 것임
    )
    
    documents = parser.parse_all()
    
    if not documents:
        print("❌ PDF 문서를 찾을 수 없습니다.")
        return
    
    print(f"✅ {len(documents)}개 문서 파싱 완료\n")
    
    # 2. 청킹
    print("✂️  Step 2: 문서 청킹...")
    chunker = OptimizedChunker(chunk_size=chunk_size, overlap=chunk_overlap)
    
    all_chunks = []
    for doc in documents:
        # 청크 생성
        chunks = chunker.chunk(
            text=doc.text,
            metadata={
                'source': doc.file_name,
                'category': doc.category,
                'file_path': doc.file_path
            }
        )
        all_chunks.extend(chunks)
    
    print(f"✅ {len(all_chunks)}개 청크 생성 완료\n")
    
    # 3. Qdrant 초기화
    print("🟢 Step 3: Qdrant 초기화...")
    
    if use_cloud:
        print(f"   ☁️  Qdrant Cloud 연결: {qdrant_url}")
        qdrant_client = QdrantClient(
            url=qdrant_url,
            api_key=qdrant_api_key or os.getenv("QDRANT_API_KEY")
        )
    else:
        print(f"   💾 로컬 Qdrant: {qdrant_path}")
        qdrant_path_obj = Path(qdrant_path)
        qdrant_path_obj.mkdir(parents=True, exist_ok=True)
        
        # Backup 기존 DB (overwrite 시)
        if overwrite and qdrant_path_obj.exists():
            import shutil
            import time
            backup_path = f"{qdrant_path}_backup_{int(time.time())}"
            print(f"   📦 기존 DB 백업: {backup_path}")
            if qdrant_path_obj.is_dir() and any(qdrant_path_obj.iterdir()):
                shutil.copytree(qdrant_path, backup_path)
        
        qdrant_client = QdrantClient(path=str(qdrant_path))
    
    # OpenAI 클라이언트
    openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    
    # 컬렉션 생성 또는 재생성
    collections = qdrant_client.get_collections().collections
    collection_exists = any(c.name == collection_name for c in collections)
    
    if collection_exists:
        if overwrite:
            print(f"   🗑️  기존 컬렉션 삭제: {collection_name}")
            qdrant_client.delete_collection(collection_name=collection_name)
            collection_exists = False
        else:
            print(f"   ⚠️  컬렉션이 이미 존재합니다: {collection_name}")
            print(f"   --overwrite 플래그를 사용하여 덮어쓰기")
            return
    
    if not collection_exists:
        print(f"   ✅ 컬렉션 생성: {collection_name}")
        # text-embedding-3-small은 1536 차원
        qdrant_client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=1536, distance=Distance.COSINE),
        )
    
    # 4. 임베딩 및 저장
    print("\n🚀 Step 4: 임베딩 및 저장...")
    print(f"   총 {len(all_chunks)}개 청크 처리 중...\n")
    
    batch_size = 100  # 배치 크기
    total_batches = (len(all_chunks) - 1) // batch_size + 1
    
    for i in range(0, len(all_chunks), batch_size):
        batch = all_chunks[i:i+batch_size]
        batch_num = i // batch_size + 1
        
        print(f"   📦 Batch {batch_num}/{total_batches} 처리 중... ", end="", flush=True)
        
        # 배치 임베딩 생성
        points = []
        for chunk in batch:
            try:
                # 임베딩 생성
                embedding = get_embedding(chunk['text'], openai_client)
                
                # Point 생성
                point = PointStruct(
                    id=str(uuid.uuid4()),
                    vector=embedding,
                    payload={
                        'text': chunk['text'],
                        'source': chunk.get('source', 'unknown'),
                        'category': chunk.get('category', 'unknown'),
                        'chunk_index': chunk['chunk_index'],
                        'length': chunk['length']
                    }
                )
                points.append(point)
                
            except Exception as e:
                print(f"\n   ❌ 청크 처리 실패: {e}")
                continue
        
        # Qdrant에 업로드
        try:
            qdrant_client.upsert(
                collection_name=collection_name,
                points=points
            )
            print(f"✅ ({len(points)}개)")
        except Exception as e:
            print(f"\n   ❌ Batch {batch_num} 업로드 실패: {e}")
    
    # 5. 검증
    print(f"\n✅ Step 5: 검증...")
    collection_info = qdrant_client.get_collection(collection_name=collection_name)
    final_count = collection_info.points_count
    print(f"   총 {final_count}개 문서 저장됨")
    
    # 카테고리별 통계
    categories = set(chunk.get('category', 'unknown') for chunk in all_chunks)
    print(f"\n📊 카테고리별 통계:")
    for category in sorted(categories):
        count = sum(1 for chunk in all_chunks if chunk.get('category') == category)
        print(f"   - {category}: {count}개 청크")
    
    print("\n" + "="*80)
    print("✅ Qdrant 빌드 완료!")
    print(f"📁 저장 위치: {qdrant_path if not use_cloud else qdrant_url}")
    print(f"📚 컬렉션: {collection_name}")
    print(f"📄 총 문서 수: {final_count}")
    print("="*80)


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Build Qdrant from PDF documents")
    parser.add_argument("--data-dir", default="data", help="Data directory")
    parser.add_argument("--qdrant-path", default="data/qdrant", help="Qdrant path (local mode)")
    parser.add_argument("--collection", default="fda_regulations", help="Collection name")
    parser.add_argument("--chunk-size", type=int, default=1000, help="Chunk size")
    parser.add_argument("--chunk-overlap", type=int, default=200, help="Chunk overlap")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing collection")
    parser.add_argument("--cloud", action="store_true", help="Use Qdrant Cloud")
    parser.add_argument("--url", help="Qdrant Cloud URL")
    parser.add_argument("--api-key", help="Qdrant Cloud API key")
    
    args = parser.parse_args()
    
    build_qdrant(
        data_dir=args.data_dir,
        qdrant_path=args.qdrant_path,
        collection_name=args.collection,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        overwrite=args.overwrite,
        use_cloud=args.cloud,
        qdrant_url=args.url,
        qdrant_api_key=args.api_key
    )

