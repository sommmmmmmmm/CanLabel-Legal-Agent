"""
최적화된 청킹 시스템
FDA 문서 특성에 맞춘 LangChain TextSplitter

특징:
- FDA 문서 구조 고려 (섹션, 하위섹션)
- 법규 텍스트 최적화
- 품질 검증
"""

from typing import List, Dict, Any
from langchain_text_splitters import RecursiveCharacterTextSplitter


class OptimizedChunker:
    """
    최적화된 청킹기
    
    FDA 규정 문서 특성:
    - 섹션 구조: (a), (b), (c)
    - 하위 섹션: (1), (2), (3)
    - 문단 분리: \n\n
    - 긴 문장
    """
    
    def __init__(self, chunk_size: int = 1000, overlap: int = 200):
        """
        Args:
            chunk_size: 목표 청크 크기
            overlap: 청크 간 오버랩
        """
        self.chunk_size = chunk_size
        self.overlap = overlap
        
        # FDA 문서에 최적화된 세퍼레이터
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=overlap,
            length_function=len,
            separators=[
                "\n\n\n",           # 섹션 구분 (3줄)
                "\n\n",             # 문단 경계 (2줄)
                "\n\n(",            # 새 섹션 시작
                "\n(",              # 섹션/하위섹션
                ".\n",              # 문장 끝 + 줄바꿈
                ". ",               # 문장 끝 (마침표 + 공백)
                "! ",               # 느낌표
                "? ",               # 물음표
                ";\n",              # 세미콜론 + 줄바꿈
                "; ",               # 세미콜론
                ",\n",              # 쉼표 + 줄바꿈
                ", ",               # 쉼표
                " ",                # 단어 경계
                ""                  # 문자 경계 (최후)
            ],
            is_separator_regex=False,
            keep_separator=True     # 세퍼레이터 유지 (컨텍스트 보존)
        )
    
    def chunk(self, text: str, metadata: Dict[str, Any] = None) -> List[Dict]:
        """
        텍스트를 청크로 분할
        
        Args:
            text: 분할할 텍스트
            metadata: 메타데이터 (doc_id, category 등)
        
        Returns:
            청크 리스트
        """
        # LangChain으로 분할
        text_chunks = self.splitter.split_text(text)
        
        # 청크 정보 구조화
        chunks = []
        current_pos = 0
        
        for i, chunk_text in enumerate(text_chunks):
            # 공백 제거
            chunk_text = chunk_text.strip()
            
            if not chunk_text:
                continue
            
            # 위치 찾기
            start_pos = text.find(chunk_text, current_pos)
            if start_pos == -1:
                start_pos = current_pos
            
            end_pos = start_pos + len(chunk_text)
            
            chunk_info = {
                'chunk_id': f"chunk_{i}",
                'chunk_index': i,
                'text': chunk_text,
                'start_pos': start_pos,
                'end_pos': end_pos,
                'length': len(chunk_text)
            }
            
            # 메타데이터 추가
            if metadata:
                chunk_info.update(metadata)
            
            # 품질 검증
            quality = self._check_quality(chunk_info, i, len(text_chunks))
            chunk_info['quality'] = quality
            
            chunks.append(chunk_info)
            current_pos = end_pos
        
        return chunks
    
    def _check_quality(self, chunk: Dict, index: int, total: int) -> Dict:
        """청크 품질 검증"""
        text = chunk['text']
        issues = []
        
        # 1. 시작 품질
        starts_well = False
        if index == 0:
            starts_well = True
        elif text and (text[0].isupper() or text[0] == '('):
            starts_well = True
        else:
            issues.append('poor_start')
        
        # 2. 끝 품질
        ends_well = False
        if index == total - 1:
            ends_well = True
        elif text:
            # 문장 끝나는 패턴들
            good_endings = ('.', '!', '?', ')', '\n', ':', ';')
            if text.rstrip().endswith(good_endings):
                ends_well = True
            else:
                issues.append('poor_end')
        
        # 3. 크기 검증
        if chunk['length'] < self.chunk_size * 0.3:
            issues.append('too_small')
        elif chunk['length'] > self.chunk_size * 1.5:
            issues.append('too_large')
        
        # 4. 섹션 시작 확인 (보너스)
        has_section_marker = False
        if text[:10]:  # 처음 10자 확인
            section_patterns = ['(a)', '(b)', '(c)', '(1)', '(2)', '(3)', '§']
            if any(pattern in text[:50] for pattern in section_patterns):
                has_section_marker = True
        
        # 점수 계산
        score = 100
        score -= len(issues) * 15  # 이슈당 -15점
        if has_section_marker:
            score += 10  # 섹션 마커 보너스
        
        return {
            'starts_well': starts_well,
            'ends_well': ends_well,
            'has_section_marker': has_section_marker,
            'issues': issues,
            'score': max(0, min(100, score))
        }
    
    def analyze_quality(self, chunks: List[Dict]) -> Dict:
        """전체 청크 품질 분석"""
        if not chunks:
            return {}
        
        total = len(chunks)
        clean_chunks = sum(1 for c in chunks if not c['quality']['issues'])
        total_issues = sum(len(c['quality']['issues']) for c in chunks)
        avg_score = sum(c['quality']['score'] for c in chunks) / total
        
        # 이슈 타입별 카운트
        issue_counts = {}
        for chunk in chunks:
            for issue in chunk['quality']['issues']:
                issue_counts[issue] = issue_counts.get(issue, 0) + 1
        
        # 길이 통계
        lengths = [c['length'] for c in chunks]
        
        return {
            'total_chunks': total,
            'clean_chunks': clean_chunks,
            'clean_rate': clean_chunks / total * 100,
            'total_issues': total_issues,
            'avg_issues_per_chunk': total_issues / total,
            'avg_score': avg_score,
            'issue_counts': issue_counts,
            'lengths': {
                'min': min(lengths),
                'max': max(lengths),
                'avg': sum(lengths) / len(lengths),
                'median': sorted(lengths)[len(lengths)//2]
            }
        }


# ========== 사용 예제 ==========

if __name__ == "__main__":
    # 샘플 FDA 텍스트
    sample_text = """
21 CFR 101.9 - Nutrition labeling of food.

(a) Definitions. For purposes of this section, the following definitions apply:

(1) Serving size means the amount of food customarily consumed per eating occasion by persons 4 years of age or older.

(2) Reference amount customarily consumed means the amount of food as set forth in 21 CFR 101.12(b) that is customarily consumed per eating occasion.

(b) Requirements. Nutrition information shall be provided for the following:

(1) Total fat content shall be declared in grams per serving.

(2) Sodium content shall be declared in milligrams per serving.

(3) Total carbohydrate content shall be declared in grams per serving.
"""
    
    print("="*80)
    print("Optimized Chunker Demo")
    print("="*80)
    
    chunker = OptimizedChunker(chunk_size=200, overlap=50)
    chunks = chunker.chunk(sample_text, metadata={'doc_id': 'CFR_101.9'})
    
    print(f"\nTotal chunks: {len(chunks)}\n")
    
    for i, chunk in enumerate(chunks):
        print(f"{'─'*80}")
        print(f"Chunk {i} (Score: {chunk['quality']['score']}/100)")
        print(f"Length: {chunk['length']} chars")
        start_icon = '✅' if chunk['quality']['starts_well'] else '❌'
        end_icon = '✅' if chunk['quality']['ends_well'] else '❌'
        section_mark = '🎯 Section' if chunk['quality']['has_section_marker'] else ''
        print(f"Quality: {start_icon} Start | {end_icon} End | {section_mark}")
        print(f"{'─'*80}")
        print(chunk['text'][:200] + ('...' if len(chunk['text']) > 200 else ''))
    
    # 품질 분석
    analysis = chunker.analyze_quality(chunks)
    print(f"\n{'='*80}")
    print(f"Quality Analysis:")
    print(f"  Clean chunks: {analysis['clean_chunks']}/{analysis['total_chunks']} ({analysis['clean_rate']:.1f}%)")
    print(f"  Average score: {analysis['avg_score']:.1f}/100")
    print(f"  Issues: {analysis['issue_counts']}")
    print(f"={'='*80}")

