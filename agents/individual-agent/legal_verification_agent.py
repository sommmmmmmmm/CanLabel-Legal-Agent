"""
Legal Verification Agent
Step 4의 LLM 검증 결과에서 언급된 법적 근거를 RAG로 확인하는 에이전트

역할:
1. step4_warning_verified.json 입력
2. LLM reasoning에서 FDA 규정 번호 추출 (예: 21 CFR 101.22)
3. RAG로 실제 FDA 문서에서 해당 규정 검색
4. 법적 근거 포함한 최종 검증 결과 생성
"""

import os
import json
import re
from typing import Dict, List, Any, Optional
from pathlib import Path
from datetime import datetime

# .env 파일 로드
from dotenv import load_dotenv
load_dotenv()


class LegalVerificationAgent:
    """
    법적 검증 에이전트
    
    LLM이 제시한 FDA 규정 번호를 실제 문서에서 확인하고
    상세한 법적 근거를 제공합니다.
    
    입력: step4_warning_verified.json
    출력: step5_legal_references.json
    """
    
    # FDA 규정 패턴 (예: 21 CFR 101.22, 21 CFR Part 101)
    CFR_PATTERN = r'21\s*CFR\s*(?:Part\s*)?(\d+)\.?(\d+)?'
    
    def __init__(
        self,
        use_rag: bool = True,
        rag_agent = None
    ):
        """
        Args:
            use_rag: RAG 사용 여부 (False면 간단한 매핑만)
            rag_agent: 기존 RAG agent (있으면 재사용)
        """
        self.use_rag = use_rag
        self.rag_agent = rag_agent
        
        # FDA 규정 간단한 매핑 (RAG 없을 때 사용)
        self.cfr_mapping = {
            "21 CFR 101.4": {
                "title": "Food labeling - Ingredient listing",
                "summary": "Requirements for declaring ingredients on food labels",
                "key_points": [
                    "Ingredients must be listed in descending order of predominance by weight",
                    "Chemical or common names must be used",
                    "Sub-ingredients must be declared in parentheses"
                ]
            },
            "21 CFR 101.9": {
                "title": "Nutrition labeling of food",
                "summary": "Requirements for Nutrition Facts label format and content",
                "key_points": [
                    "Mandatory nutrients must be declared",
                    "Specific format and font requirements",
                    "Daily Value percentages must be calculated correctly"
                ]
            },
            "21 CFR 101.22": {
                "title": "Foods; labeling of spices, flavorings, colorings and chemical preservatives",
                "summary": "Requirements for declaring flavoring ingredients",
                "key_points": [
                    "Natural and artificial flavors can be declared collectively",
                    "Parenthetical flavor descriptors are allowed (e.g., 'Natural Flavor (Lemon)')",
                    "Specific flavor source disclosure is optional"
                ]
            },
            "21 CFR 101.100": {
                "title": "Food; exemptions from labeling",
                "summary": "Foods exempt from certain labeling requirements",
                "key_points": []
            }
        }
        
        self.stats = {
            "total_items": 0,
            "cfr_references_found": 0,
            "rag_lookups": 0,
            "mapping_lookups": 0
        }
    
    def verify_legal_references(
        self, 
        step4_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        step4 검증 결과에서 법적 근거 확인
        
        Args:
            step4_data: step4_warning_verified.json 내용
        
        Returns:
            법적 참조가 포함된 검증 결과
        """
        print("🔍 법적 참조 검증 시작...")
        
        verified_warnings = step4_data.get('verification_result', {}).get('verified_warnings', [])
        self.stats["total_items"] = len(verified_warnings)
        
        # 각 검증 항목의 법적 근거 확인
        legal_verified = []
        for item in verified_warnings:
            legal_item = self._verify_single_item(item)
            legal_verified.append(legal_item)
        
        return {
            "timestamp": datetime.now().isoformat(),
            "product_name": step4_data.get('product_name', 'Unknown'),
            "product_type": step4_data.get('product_type', 'Unknown'),
            "legal_verification": {
                "success": True,
                "verified_items": legal_verified,
                "stats": self.get_stats()
            },
            "step4_data": step4_data  # 원본 데이터 포함
        }
    
    def _verify_single_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        """개별 항목의 법적 근거 확인"""
        llm_ver = item.get('llm_verification', {})
        reasoning = llm_ver.get('reasoning', '')
        
        # FDA 규정 번호 추출
        cfr_references = self._extract_cfr_references(reasoning)
        
        if not cfr_references:
            # 법적 근거 언급 없음
            return {
                **item,
                "legal_references": {
                    "found": False,
                    "message": "No CFR reference mentioned in LLM reasoning"
                }
            }
        
        self.stats["cfr_references_found"] += len(cfr_references)
        
        # 각 CFR 참조에 대한 상세 정보 가져오기
        legal_details = []
        for cfr in cfr_references:
            detail = self._get_cfr_detail(cfr, item.get('original', ''))
            legal_details.append(detail)
        
        return {
            **item,
            "legal_references": {
                "found": True,
                "cfr_codes": cfr_references,
                "details": legal_details
            }
        }
    
    def _extract_cfr_references(self, text: str) -> List[str]:
        """텍스트에서 CFR 참조 추출"""
        matches = re.finditer(self.CFR_PATTERN, text, re.IGNORECASE)
        
        cfr_refs = []
        for match in matches:
            part = match.group(1)
            section = match.group(2) if match.group(2) else ""
            
            if section:
                cfr_ref = f"21 CFR {part}.{section}"
            else:
                cfr_ref = f"21 CFR {part}"
            
            if cfr_ref not in cfr_refs:
                cfr_refs.append(cfr_ref)
        
        return cfr_refs
    
    def _get_cfr_detail(
        self, 
        cfr_code: str, 
        ingredient: str
    ) -> Dict[str, Any]:
        """CFR 규정 상세 정보 가져오기"""
        
        # RAG 사용
        if self.use_rag and self.rag_agent:
            self.stats["rag_lookups"] += 1
            return self._get_from_rag(cfr_code, ingredient)
        
        # 매핑 사용 (fallback)
        self.stats["mapping_lookups"] += 1
        return self._get_from_mapping(cfr_code)
    
    def _get_from_rag(
        self, 
        cfr_code: str, 
        ingredient: str
    ) -> Dict[str, Any]:
        """RAG에서 CFR 정보 가져오기"""
        # CFR 규정에 대한 쿼리 생성
        if ingredient:
            query = f"What does {cfr_code} say about {ingredient} labeling requirements?"
        else:
            query = f"What are the requirements in {cfr_code}?"
        
        try:
            # RAG 쿼리 실행 (HTMLRAGValidator.query_rag 사용)
            rag_result = self.rag_agent.query_rag(query, n_results=3)
            
            return {
                "cfr_code": cfr_code,
                "source": "rag",
                "regulation": cfr_code,
                "guidance": rag_result.get('answer', 'N/A'),
                "sources": rag_result.get('sources', []),
                "relevance": "high" if rag_result.get('sources') else "low"
            }
        except Exception as e:
            print(f"⚠️ RAG lookup failed for {cfr_code}: {e}")
            # Fallback to mapping
            return self._get_from_mapping(cfr_code)
    
    def _get_from_mapping(self, cfr_code: str) -> Dict[str, Any]:
        """매핑에서 CFR 정보 가져오기"""
        info = self.cfr_mapping.get(cfr_code, {
            "title": f"{cfr_code} (details not available)",
            "summary": "FDA regulation reference",
            "key_points": []
        })
        
        return {
            "cfr_code": cfr_code,
            "source": "mapping",
            "title": info["title"],
            "summary": info["summary"],
            "key_points": info["key_points"],
            "note": "Detailed content requires RAG lookup from PDF documents"
        }
    
    def get_stats(self) -> Dict[str, Any]:
        """통계 반환"""
        return {
            "total_items": self.stats["total_items"],
            "cfr_references_found": self.stats["cfr_references_found"],
            "rag_lookups": self.stats["rag_lookups"],
            "mapping_lookups": self.stats["mapping_lookups"]
        }
    
    def reset_stats(self):
        """통계 초기화"""
        self.stats = {
            "total_items": 0,
            "cfr_references_found": 0,
            "rag_lookups": 0,
            "mapping_lookups": 0
        }


# ========== 테스트 코드 ==========

def test_legal_verification():
    """Legal Verification Agent 테스트"""
    print("=" * 70)
    print("🧪 Legal Verification Agent Test")
    print("=" * 70)
    
    # step4 데이터 시뮬레이션
    test_step4_data = {
        "product_name": "Chilsung Cidar",
        "product_type": "Carbonated Soft Drink",
        "verification_result": {
            "verified_warnings": [
                {
                    "field": "ingredients[5]",
                    "original": "Natural Flavor (Lemon Lime Flavor)",
                    "llm_verification": {
                        "is_valid": True,
                        "reasoning": "VALID - (parenthetical flavor descriptors are allowed per 21 CFR 101.22)"
                    }
                },
                {
                    "field": "ingredients[0]",
                    "original": "Purified Water",
                    "llm_verification": {
                        "is_valid": True,
                        "reasoning": "VALID"
                    }
                }
            ]
        }
    }
    
    # Agent 초기화
    agent = LegalVerificationAgent(use_rag=False)  # 매핑만 사용
    
    # 검증 실행
    print("\n🔍 법적 참조 검증 중...")
    result = agent.verify_legal_references(test_step4_data)
    
    # 결과 출력
    print(f"\n📊 검증 결과:")
    for i, item in enumerate(result['legal_verification']['verified_items'], 1):
        print(f"\n  [{i}] {item['original']}")
        
        legal_refs = item.get('legal_references', {})
        if legal_refs.get('found'):
            print(f"      ✅ 법적 근거 발견")
            print(f"      CFR 코드: {', '.join(legal_refs['cfr_codes'])}")
            
            for detail in legal_refs.get('details', []):
                print(f"\n      📜 {detail['cfr_code']}")
                print(f"         제목: {detail['title']}")
                if 'summary' in detail:
                    print(f"         요약: {detail['summary']}")
        else:
            print(f"      ⚠️ 법적 근거 미언급")
    
    # 통계
    stats = result['legal_verification']['stats']
    print(f"\n📈 통계:")
    for key, value in stats.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    test_legal_verification()

