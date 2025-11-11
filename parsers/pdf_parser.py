"""
PDF Parser for RAG System
PDF 문서를 파싱하여 텍스트와 메타데이터를 추출

지원:
1. PyPDF2 - 기본 텍스트 추출
2. pdfplumber - 테이블, 레이아웃 정보 추출
3. LangChain TextSplitter - 최적화된 청킹 (옵션)
"""

import os
from pathlib import Path
from typing import Dict, List, Any, Optional
import json

# LangChain TextSplitter (옵션)
try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    HAS_LANGCHAIN = True
except ImportError:
    HAS_LANGCHAIN = False

try:
    import PyPDF2
    HAS_PYPDF2 = True
except ImportError:
    HAS_PYPDF2 = False
    print("⚠️ PyPDF2 not installed. Run: pip install PyPDF2")

try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    HAS_PDFPLUMBER = False
    print("⚠️ pdfplumber not installed. Run: pip install pdfplumber")


class PDFDocument:
    """PDF 문서 클래스"""
    
    def __init__(self, 
                 file_path: str,
                 category: str,
                 text: str,
                 metadata: Dict[str, Any]):
        self.file_path = file_path
        self.category = category
        self.text = text
        self.metadata = metadata
        self.file_name = Path(file_path).name
    
    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "file_path": self.file_path,
            "file_name": self.file_name,
            "category": self.category,
            "text": self.text,
            "text_length": len(self.text),
            "metadata": self.metadata
        }


class PDFParser:
    """
    PDF 파서
    
    기능:
    1. 디렉토리의 모든 PDF 파일 자동 검색
    2. 텍스트 추출 (PyPDF2 또는 pdfplumber)
    3. 메타데이터 추출 (제목, 날짜, 카테고리)
    4. 캐싱으로 재파싱 방지
    """
    
    def __init__(self, 
                 data_dir: str = "data",
                 cache_dir: str = "data/cache",
                 use_cache: bool = True,
                 prefer_pdfplumber: bool = True,
                 use_smart_chunking: bool = False,
                 chunk_size: int = 1000,
                 chunk_overlap: int = 200):
        """
        Args:
            data_dir: PDF 파일이 있는 루트 디렉토리
            cache_dir: 캐시 디렉토리
            use_cache: 캐시 사용 여부
            prefer_pdfplumber: pdfplumber 우선 사용 (더 정확)
            use_smart_chunking: LangChain TextSplitter 사용 (권장!)
            chunk_size: 청크 크기
            chunk_overlap: 청크 오버랩
        """
        self.data_dir = Path(data_dir)
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        self.use_cache = use_cache
        self.prefer_pdfplumber = prefer_pdfplumber and HAS_PDFPLUMBER
        self.use_smart_chunking = use_smart_chunking and HAS_LANGCHAIN
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        
        # LangChain TextSplitter 초기화
        if self.use_smart_chunking:
            self.text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                length_function=len,
                separators=[
                    "\n\n\n",      # 섹션 구분
                    "\n\n",        # 문단 경계
                    "\n\n(",       # 새 섹션
                    "\n(",         # 섹션/하위섹션
                    ".\n",         # 문장 끝 + 줄바꿈
                    ". ",          # 문장 끝
                    "! ",
                    "? ",
                    ";\n",
                    "; ",
                    ",\n",
                    ", ",
                    " ",
                    ""
                ],
                is_separator_regex=False,
                keep_separator=True
            )
        else:
            self.text_splitter = None
        
        if not HAS_PYPDF2 and not HAS_PDFPLUMBER:
            raise ImportError("Neither PyPDF2 nor pdfplumber is installed. Install at least one.")
        
        print(f"📚 PDF Parser initialized")
        print(f"   Data dir: {self.data_dir}")
        print(f"   Parser: {'pdfplumber' if self.prefer_pdfplumber else 'PyPDF2'}")
        print(f"   Chunking: {'Smart (LangChain)' if self.use_smart_chunking else 'Simple'}")
    
    def find_all_pdfs(self) -> Dict[str, List[Path]]:
        """
        모든 PDF 파일 찾기
        
        Returns:
            카테고리별 PDF 파일 경로 딕셔너리
        """
        pdf_files = {
            "legal": [],
            "ingredients": [],
            "factors": []
        }
        
        # 각 카테고리 디렉토리 검색
        for category in pdf_files.keys():
            category_dir = self.data_dir / category
            if category_dir.exists():
                pdf_files[category] = list(category_dir.glob("*.pdf"))
        
        total = sum(len(files) for files in pdf_files.values())
        print(f"\n📁 Found {total} PDF files:")
        for category, files in pdf_files.items():
            print(f"   - {category}: {len(files)} files")
        
        return pdf_files
    
    def parse_pdf_pypdf2(self, file_path: Path) -> str:
        """PyPDF2로 PDF 파싱"""
        try:
            text_parts = []
            with open(file_path, 'rb') as f:
                pdf_reader = PyPDF2.PdfReader(f)
                num_pages = len(pdf_reader.pages)
                
                for page_num in range(num_pages):
                    page = pdf_reader.pages[page_num]
                    text = page.extract_text()
                    if text:
                        text_parts.append(text)
            
            return "\n\n".join(text_parts)
        except Exception as e:
            print(f"⚠️ PyPDF2 failed for {file_path.name}: {e}")
            return ""
    
    def parse_pdf_pdfplumber(self, file_path: Path) -> str:
        """pdfplumber로 PDF 파싱 (더 정확)"""
        try:
            text_parts = []
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        text_parts.append(text)
            
            return "\n\n".join(text_parts)
        except Exception as e:
            print(f"⚠️ pdfplumber failed for {file_path.name}: {e}")
            return ""
    
    def parse_pdf(self, file_path: Path, category: str) -> Optional[PDFDocument]:
        """
        PDF 파일 파싱
        
        Args:
            file_path: PDF 파일 경로
            category: 카테고리 (legal, ingredients, factors)
        
        Returns:
            PDFDocument 객체 또는 None
        """
        # 캐시 확인
        cache_file = self.cache_dir / f"{file_path.stem}_{category}.json"
        
        if self.use_cache and cache_file.exists():
            try:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    cached_data = json.load(f)
                print(f"   ✅ {file_path.name} (cached)")
                return PDFDocument(
                    file_path=str(file_path),
                    category=category,
                    text=cached_data['text'],
                    metadata=cached_data['metadata']
                )
            except Exception as e:
                print(f"   ⚠️ Cache load failed: {e}")
        
        # 파싱 실행
        print(f"   🔄 Parsing {file_path.name}...", end=" ")
        
        if self.prefer_pdfplumber:
            text = self.parse_pdf_pdfplumber(file_path)
            if not text:  # fallback to PyPDF2
                text = self.parse_pdf_pypdf2(file_path)
        else:
            text = self.parse_pdf_pypdf2(file_path)
        
        if not text:
            print("❌ Failed")
            return None
        
        # 메타데이터 추출
        metadata = self.extract_metadata(file_path, text)
        
        # PDFDocument 생성
        doc = PDFDocument(
            file_path=str(file_path),
            category=category,
            text=text,
            metadata=metadata
        )
        
        # 캐시 저장
        if self.use_cache:
            try:
                with open(cache_file, 'w', encoding='utf-8') as f:
                    json.dump({
                        'text': text,
                        'metadata': metadata
                    }, f, ensure_ascii=False, indent=2)
            except Exception as e:
                print(f"⚠️ Cache save failed: {e}")
        
        print(f"✅ ({len(text)} chars)")
        return doc
    
    def extract_metadata(self, file_path: Path, text: str) -> Dict[str, Any]:
        """
        메타데이터 추출
        
        Args:
            file_path: 파일 경로
            text: 추출된 텍스트
        
        Returns:
            메타데이터 딕셔너리
        """
        metadata = {
            "file_name": file_path.name,
            "file_size": file_path.stat().st_size,
            "char_count": len(text),
            "word_count": len(text.split()),
        }
        
        # 파일명에서 정보 추출
        file_name = file_path.stem
        
        # 날짜 패턴 찾기 (예: "09072023", "October2021")
        import re
        date_patterns = [
            r'(\d{2})(\d{2})(\d{4})',  # MMDDYYYY
            r'(January|February|March|April|May|June|July|August|September|October|November|December)\s*(\d{4})',  # Month YYYY
        ]
        
        for pattern in date_patterns:
            match = re.search(pattern, file_name)
            if match:
                metadata['date_in_filename'] = match.group(0)
                break
        
        # CFR 참조 찾기
        if 'CFR' in file_name or 'cfr' in text[:1000]:
            cfr_match = re.search(r'(21\s*CFR\s*\d+\.?\d*)', text[:1000])
            if cfr_match:
                metadata['cfr_reference'] = cfr_match.group(1)
        
        # 제목 추출 (첫 100자에서)
        lines = text.split('\n')
        for line in lines[:10]:
            line = line.strip()
            if len(line) > 10 and len(line) < 200:
                metadata['title'] = line
                break
        
        return metadata
    
    def parse_all(self) -> List[PDFDocument]:
        """
        모든 PDF 파일 파싱
        
        Returns:
            PDFDocument 리스트
        """
        print("\n🚀 Starting PDF parsing...")
        
        pdf_files = self.find_all_pdfs()
        documents = []
        
        for category, files in pdf_files.items():
            if not files:
                continue
            
            print(f"\n📂 Processing {category} ({len(files)} files):")
            for file_path in files:
                doc = self.parse_pdf(file_path, category)
                if doc:
                    documents.append(doc)
        
        print(f"\n✅ Parsed {len(documents)} documents successfully!")
        
        # 통계
        total_chars = sum(len(doc.text) for doc in documents)
        print(f"   Total characters: {total_chars:,}")
        print(f"   Average per document: {total_chars // len(documents):,}")
        
        return documents
    
    def save_parsed_documents(self, documents: List[PDFDocument], output_file: str = "data/cache/parsed_documents.json"):
        """파싱된 문서 저장"""
        output_path = Path(output_file)
        output_path.parent.mkdir(exist_ok=True)
        
        data = [doc.to_dict() for doc in documents]
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        print(f"\n💾 Saved {len(documents)} documents to: {output_file}")
    
    def chunk_documents(self, documents: List[PDFDocument]) -> List[Dict[str, Any]]:
        """
        문서를 청크로 분할
        
        Args:
            documents: PDFDocument 리스트
        
        Returns:
            청크 리스트 [
                {
                    'chunk_id': str,
                    'document_id': str,
                    'category': str,
                    'chunk_index': int,
                    'text': str,
                    'length': int,
                    'metadata': dict
                },
                ...
            ]
        """
        all_chunks = []
        
        print(f"\n✂️  Chunking documents...")
        print(f"   Method: {'Smart (LangChain)' if self.use_smart_chunking else 'Simple'}")
        print(f"   Chunk size: {self.chunk_size}, Overlap: {self.chunk_overlap}")
        
        for doc in documents:
            if self.use_smart_chunking and self.text_splitter:
                # LangChain TextSplitter 사용
                text_chunks = self.text_splitter.split_text(doc.text)
                
                for i, chunk_text in enumerate(text_chunks):
                    chunk_text = chunk_text.strip()
                    if chunk_text:
                        all_chunks.append({
                            'chunk_id': f"{doc.file_name}_{i}",
                            'document_id': doc.file_name,
                            'category': doc.category,
                            'chunk_index': i,
                            'text': chunk_text,
                            'length': len(chunk_text),
                            'metadata': doc.metadata
                        })
            else:
                # Simple chunking (기존 방식)
                text = doc.text
                start = 0
                chunk_index = 0
                
                while start < len(text):
                    end = start + self.chunk_size
                    chunk_text = text[start:end]
                    
                    if chunk_text:
                        all_chunks.append({
                            'chunk_id': f"{doc.file_name}_{chunk_index}",
                            'document_id': doc.file_name,
                            'category': doc.category,
                            'chunk_index': chunk_index,
                            'text': chunk_text,
                            'length': len(chunk_text),
                            'metadata': doc.metadata
                        })
                    
                    chunk_index += 1
                    start = end - self.chunk_overlap if end < len(text) else end
        
        print(f"   ✅ Created {len(all_chunks)} chunks from {len(documents)} documents")
        print(f"   📊 Average: {len(all_chunks) / len(documents):.1f} chunks/document")
        
        return all_chunks


# ========== 사용 예제 ==========

if __name__ == "__main__":
    # PDF Parser 초기화
    parser = PDFParser(
        data_dir="data",
        cache_dir="data/cache",
        use_cache=True,
        prefer_pdfplumber=True
    )
    
    # 모든 PDF 파싱
    documents = parser.parse_all()
    
    # 결과 저장
    parser.save_parsed_documents(documents)
    
    # 샘플 출력
    print("\n" + "="*80)
    print("📄 Sample Document:")
    print("="*80)
    if documents:
        sample = documents[0]
        print(f"File: {sample.file_name}")
        print(f"Category: {sample.category}")
        print(f"Text length: {len(sample.text)} chars")
        print(f"Metadata: {json.dumps(sample.metadata, indent=2)}")
        print(f"\nFirst 500 chars:")
        print(sample.text[:500])



