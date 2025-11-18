#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Qdrant 연결 테스트 스크립트
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

try:
    from qdrant_client import QdrantClient
    from openai import OpenAI
    
    print("✅ 모듈 import 성공\n")
    
    # Qdrant 연결 테스트
    print("🟢 Qdrant 연결 테스트...")
    qdrant_path = "data/qdrant"
    
    if not Path(qdrant_path).exists():
        print(f"❌ Qdrant 데이터 없음: {qdrant_path}")
        print("   먼저 실행: python3 build_qdrant.py --overwrite")
        exit(1)
    
    client = QdrantClient(path=qdrant_path)
    print("✅ Qdrant 클라이언트 생성 성공")
    
    # 컬렉션 확인
    collections = client.get_collections()
    print(f"   컬렉션: {[c.name for c in collections.collections]}")
    
    if not collections.collections:
        print("❌ 컬렉션 없음")
        exit(1)
    
    collection_name = collections.collections[0].name
    collection_info = client.get_collection(collection_name=collection_name)
    print(f"   {collection_name}: {collection_info.points_count}개 문서\n")
    
    # OpenAI 연결 테스트
    print("🔵 OpenAI 연결 테스트...")
    openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    
    # 임베딩 생성 테스트
    test_text = "What are FDA requirements?"
    response = openai_client.embeddings.create(
        model="text-embedding-3-small",
        input=test_text
    )
    embedding = response.data[0].embedding
    print(f"✅ 임베딩 생성 성공 (차원: {len(embedding)})\n")
    
    # 검색 테스트
    print("🔍 Qdrant 검색 테스트...")
    search_results = client.query_points(
        collection_name=collection_name,
        query=embedding,
        limit=3
    )
    
    if not search_results.points:
        print("❌ 검색 결과 없음")
        exit(1)
    
    print(f"✅ 검색 성공: {len(search_results.points)}개 결과")
    
    for i, point in enumerate(search_results.points):
        text = point.payload.get('text', '')[:100]
        source = point.payload.get('source', 'Unknown')
        score = getattr(point, 'score', 'N/A')
        print(f"   {i+1}. {source} (score: {score})")
        print(f"      {text}...\n")
    
    print("="*60)
    print("🎉 모든 테스트 통과!")
    print("="*60)
    
except ImportError as e:
    print(f"❌ 모듈 import 실패: {e}")
    print("\n설치 필요:")
    print("  pip3 install qdrant-client openai")
    exit(1)
    
except Exception as e:
    print(f"❌ 에러 발생: {e}")
    import traceback
    traceback.print_exc()
    exit(1)

