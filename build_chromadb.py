#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ChromaDB Builder
data/ 폴더의 모든 PDF 문서를 파싱하여 ChromaDB에 임베딩
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ChromaDB + OpenAI
import chromadb
from chromadb.utils import embedding_functions

# PDF Parser와 Chunker
from parsers.pdf_parser import PDFParser
from data.optimized_chunker import OptimizedChunker


def build_chromadb(
    data_dir: str = "data",
    chromadb_path: str = "data/chromadb",
    collection_name: str = "fda_regulations",
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
    overwrite: bool = False
):
    """
    ChromaDB 빌드
    
    Args:
        data_dir: PDF 파일들이 있는 디렉토리
        chromadb_path: ChromaDB 저장 경로
        collection_name: 컬렉션 이름
        chunk_size: 청크 크기
        chunk_overlap: 청크 오버랩
        overwrite: 기존 컬렉션 덮어쓰기 여부
    """
    
    print("="*80)
    print("ChromaDB Builder")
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
    
    # 3. ChromaDB 초기화
    print("🔵 Step 3: ChromaDB 초기화...")
    chromadb_path_obj = Path(chromadb_path)
    
    # Backup 기존 DB (overwrite 시)
    if overwrite and chromadb_path_obj.exists():
        import shutil
        import time
        backup_path = f"{chromadb_path}_backup_{int(time.time())}"
        print(f"   📦 기존 DB 백업: {backup_path}")
        shutil.copytree(chromadb_path, backup_path)
    
    # ChromaDB 클라이언트
    client = chromadb.PersistentClient(path=str(chromadb_path))
    
    # OpenAI Embedding Function
    openai_ef = embedding_functions.OpenAIEmbeddingFunction(
        api_key=os.getenv("OPENAI_API_KEY"),
        model_name="text-embedding-3-small"
    )
    
    # 컬렉션 생성 또는 가져오기
    try:
        if overwrite:
            # 기존 컬렉션 삭제
            try:
                client.delete_collection(name=collection_name)
                print(f"   🗑️  기존 컬렉션 삭제됨")
            except:
                pass
        
        collection = client.create_collection(
            name=collection_name,
            embedding_function=openai_ef,
            metadata={"description": "FDA Regulations and Guidelines"}
        )
        print(f"   ✅ 컬렉션 생성: {collection_name}\n")
    except Exception as e:
        print(f"   ⚠️  컬렉션이 이미 존재합니다. 기존 컬렉션 사용.")
        collection = client.get_collection(
            name=collection_name,
            embedding_function=openai_ef
        )
    
    # 4. 임베딩 및 저장
    print("🚀 Step 4: 임베딩 및 저장...")
    print(f"   총 {len(all_chunks)}개 청크 처리 중...\n")
    
    batch_size = 100  # ChromaDB 배치 크기
    
    for i in range(0, len(all_chunks), batch_size):
        batch = all_chunks[i:i+batch_size]
        
        # 배치 데이터 준비
        ids = [f"{chunk.get('source', 'unknown')}_{chunk['chunk_index']}" for chunk in batch]
        documents_text = [chunk['text'] for chunk in batch]
        metadatas = []
        
        for chunk in batch:
            metadata = {
                'source': chunk.get('source', 'unknown'),
                'category': chunk.get('category', 'unknown'),
                'chunk_index': chunk['chunk_index'],
                'length': chunk['length']
            }
            metadatas.append(metadata)
        
        # ChromaDB에 추가
        try:
            collection.add(
                ids=ids,
                documents=documents_text,
                metadatas=metadatas
            )
            print(f"   ✅ Batch {i//batch_size + 1}/{(len(all_chunks)-1)//batch_size + 1} 완료 ({len(batch)}개)")
        except Exception as e:
            print(f"   ❌ Batch {i//batch_size + 1} 실패: {e}")
    
    # 5. 검증
    print(f"\n✅ Step 5: 검증...")
    final_count = collection.count()
    print(f"   총 {final_count}개 문서 저장됨")
    
    # 카테고리별 통계
    categories = set(chunk.get('category', 'unknown') for chunk in all_chunks)
    print(f"\n📊 카테고리별 통계:")
    for category in sorted(categories):
        count = sum(1 for chunk in all_chunks if chunk.get('category') == category)
        print(f"   - {category}: {count}개 청크")
    
    print("\n" + "="*80)
    print("✅ ChromaDB 빌드 완료!")
    print(f"📁 저장 위치: {chromadb_path}")
    print(f"📚 컬렉션: {collection_name}")
    print(f"📄 총 문서 수: {final_count}")
    print("="*80)


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Build ChromaDB from PDF documents")
    parser.add_argument("--data-dir", default="data", help="Data directory")
    parser.add_argument("--chromadb-path", default="data/chromadb", help="ChromaDB path")
    parser.add_argument("--collection", default="fda_regulations", help="Collection name")
    parser.add_argument("--chunk-size", type=int, default=1000, help="Chunk size")
    parser.add_argument("--chunk-overlap", type=int, default=200, help="Chunk overlap")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing collection")
    
    args = parser.parse_args()
    
    build_chromadb(
        data_dir=args.data_dir,
        chromadb_path=args.chromadb_path,
        collection_name=args.collection,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        overwrite=args.overwrite
    )