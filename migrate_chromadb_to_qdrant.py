#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ChromaDB → Qdrant 마이그레이션 스크립트
기존 ChromaDB 데이터를 Qdrant로 이전
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from typing import List
import uuid

load_dotenv()

# ChromaDB
import chromadb
from chromadb.utils import embedding_functions as chroma_ef

# Qdrant
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct

# OpenAI
from openai import OpenAI


def migrate_chromadb_to_qdrant(
    chromadb_path: str = "data/chromadb",
    qdrant_path: str = "data/qdrant",
    collection_name: str = "fda_regulations"
):
    """
    ChromaDB 데이터를 Qdrant로 마이그레이션
    
    Args:
        chromadb_path: ChromaDB 경로
        qdrant_path: Qdrant 저장 경로
        collection_name: 컬렉션 이름
    """
    
    print("="*80)
    print("ChromaDB → Qdrant 마이그레이션")
    print("="*80)
    print()
    
    # 1. ChromaDB 연결
    print("📚 Step 1: ChromaDB 로딩...")
    try:
        chroma_client = chromadb.PersistentClient(path=chromadb_path)
        
        # OpenAI embedding function
        openai_ef = chroma_ef.OpenAIEmbeddingFunction(
            api_key=os.getenv("OPENAI_API_KEY"),
            model_name="text-embedding-3-small"
        )
        
        chroma_collection = chroma_client.get_collection(
            name=collection_name,
            embedding_function=openai_ef
        )
        
        chroma_count = chroma_collection.count()
        print(f"✅ ChromaDB 로딩 완료: {chroma_count}개 문서\n")
        
    except Exception as e:
        print(f"❌ ChromaDB 로딩 실패: {e}")
        return
    
    # 2. ChromaDB에서 모든 데이터 가져오기
    print("📤 Step 2: ChromaDB 데이터 추출...")
    try:
        # 모든 문서 가져오기
        all_data = chroma_collection.get(
            include=['embeddings', 'documents', 'metadatas']
        )
        
        total_docs = len(all_data['ids'])
        print(f"✅ {total_docs}개 문서 추출 완료\n")
        
    except Exception as e:
        print(f"❌ 데이터 추출 실패: {e}")
        return
    
    # 3. Qdrant 초기화
    print("🟢 Step 3: Qdrant 초기화...")
    try:
        Path(qdrant_path).mkdir(parents=True, exist_ok=True)
        qdrant_client = QdrantClient(path=qdrant_path)
        
        # 기존 컬렉션 확인
        collections = qdrant_client.get_collections().collections
        if any(c.name == collection_name for c in collections):
            print(f"   ⚠️  기존 컬렉션 삭제: {collection_name}")
            qdrant_client.delete_collection(collection_name=collection_name)
        
        # 컬렉션 생성
        print(f"   ✅ 컬렉션 생성: {collection_name}")
        qdrant_client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=1536, distance=Distance.COSINE),
        )
        
    except Exception as e:
        print(f"❌ Qdrant 초기화 실패: {e}")
        return
    
    # 4. 데이터 마이그레이션
    print("\n🚀 Step 4: 데이터 마이그레이션...")
    
    batch_size = 100
    total_batches = (total_docs - 1) // batch_size + 1
    migrated_count = 0
    
    for batch_idx in range(0, total_docs, batch_size):
        batch_end = min(batch_idx + batch_size, total_docs)
        batch_num = batch_idx // batch_size + 1
        
        print(f"   📦 Batch {batch_num}/{total_batches} 처리 중... ", end="", flush=True)
        
        points = []
        for i in range(batch_idx, batch_end):
            try:
                # ChromaDB 데이터
                doc_id = all_data['ids'][i]
                embedding = all_data['embeddings'][i]
                document = all_data['documents'][i]
                metadata = all_data['metadatas'][i] if all_data['metadatas'] else {}
                
                # Qdrant Point 생성
                point = PointStruct(
                    id=str(uuid.uuid4()),  # 새 UUID 생성
                    vector=embedding,
                    payload={
                        'text': document,
                        'source': metadata.get('source', 'unknown'),
                        'category': metadata.get('category', 'unknown'),
                        'chunk_index': metadata.get('chunk_index', 0),
                        'length': metadata.get('length', len(document)),
                        'original_id': doc_id  # 원본 ID 보존
                    }
                )
                points.append(point)
                
            except Exception as e:
                print(f"\n   ⚠️  문서 {i} 처리 실패: {e}")
                continue
        
        # Qdrant에 업로드
        try:
            qdrant_client.upsert(
                collection_name=collection_name,
                points=points
            )
            migrated_count += len(points)
            print(f"✅ ({len(points)}개)")
        except Exception as e:
            print(f"\n   ❌ Batch {batch_num} 업로드 실패: {e}")
    
    # 5. 검증
    print(f"\n✅ Step 5: 검증...")
    try:
        qdrant_info = qdrant_client.get_collection(collection_name=collection_name)
        qdrant_count = qdrant_info.points_count
        
        print(f"   ChromaDB: {chroma_count}개")
        print(f"   Qdrant: {qdrant_count}개")
        print(f"   마이그레이션: {migrated_count}개")
        
        if qdrant_count == chroma_count:
            print(f"\n   🎉 완벽한 마이그레이션!")
        else:
            print(f"\n   ⚠️  일부 문서 누락 ({chroma_count - qdrant_count}개)")
        
    except Exception as e:
        print(f"❌ 검증 실패: {e}")
    
    print("\n" + "="*80)
    print("✅ 마이그레이션 완료!")
    print(f"📁 Qdrant 경로: {qdrant_path}")
    print(f"📚 컬렉션: {collection_name}")
    print(f"📄 총 문서 수: {migrated_count}")
    print("="*80)


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Migrate ChromaDB to Qdrant")
    parser.add_argument("--chromadb-path", default="data/chromadb", help="ChromaDB path")
    parser.add_argument("--qdrant-path", default="data/qdrant", help="Qdrant path")
    parser.add_argument("--collection", default="fda_regulations", help="Collection name")
    
    args = parser.parse_args()
    
    migrate_chromadb_to_qdrant(
        chromadb_path=args.chromadb_path,
        qdrant_path=args.qdrant_path,
        collection_name=args.collection
    )

