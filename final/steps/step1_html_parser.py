"""
STEP 1: HTML Parsing
HTML 파일에서 구조화된 데이터 추출
"""

import sys
import json
from pathlib import Path
from typing import Dict

# 프로젝트 루트 추가
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from parsers.html_parser import HTMLParser


async def execute(html_file: Path, output_dir: Path) -> Dict:
    """
    STEP 1: HTML 파싱 실행
    
    Args:
        html_file: HTML 파일 경로
        output_dir: 출력 디렉토리
    
    Returns:
        파싱된 데이터
    """
    print(f"\n{'='*70}")
    print(f"STEP 1/10: HTML Parsing")
    print(f"{'='*70}")
    
    print(f"📄 입력 파일: {html_file}")
    
    parser = HTMLParser(html_dir=str(html_file.parent), use_cache=False)
    doc = parser.parse_html_file(html_file)
    
    if not doc:
        raise ValueError("HTML 파싱 실패")
    
    print(f"   제품명: {doc.product_name}")
    print(f"   성분: {len(doc.structured_data.get('ingredients', []))}개")
    
    result = doc.to_dict()
    
    # 저장
    output_file = output_dir / "step1_parsed.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 저장: {output_file}")
    
    return result

