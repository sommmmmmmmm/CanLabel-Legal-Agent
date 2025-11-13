"""
Hybrid Spell Checker Agent
사전 기반 + LLM Fallback 하이브리드 맞춤법 검증

전략:
1. 1차 체크: 사전 (빠름, 무료, 95% 커버)
2. 2차 체크: LLM (느림, 유료, 나머지 5%)
3. 결과 캐싱: LLM 응답 저장하여 비용 절감

RAG Agent와 동일한 모델 사용: gpt-4o-mini
"""

import os
import json
import time
from typing import Dict, List, Any, Optional
from pathlib import Path

# .env 파일 로드
from dotenv import load_dotenv
load_dotenv()  # ✅ .env 파일에서 환경변수 로드

# 기존 사전 기반 체커
from agents.old.spell_check_agent import SpellCheckAgent

# OpenAI (선택적)
try:
    from openai import AsyncOpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    print("⚠️ OpenAI not installed. Run: pip install openai")


class HybridSpellChecker:
    """
    하이브리드 맞춤법 검증 에이전트
    
    1차: Dictionary (10ms, $0)
    2차: LLM Fallback (500-2000ms, ~$0.0002)
    
    예시:
    - "Carbonated Water" → 사전에서 즉시 확인 ✓
    - "Monk Fruit Extract" → 사전 없음 → LLM 확인 ✓
    - "Natual Flavors" → 사전 없음 → LLM "Natural Flavors 제안" ✓
    """
    
    def __init__(
        self,
        use_llm_fallback: bool = True,
        llm_provider: str = "openai",
        llm_model: str = "gpt-4o-mini",  # ✅ RAG Agent와 동일
        cache_enabled: bool = True,
        cache_file: str = "data/llm_spell_cache.json",
        api_key: Optional[str] = None
    ):
        """
        Args:
            use_llm_fallback: LLM 사용 여부
            llm_provider: "openai" or "anthropic"
            llm_model: 모델 이름 (기본: gpt-4o-mini)
            cache_enabled: 캐싱 사용 여부
            cache_file: 캐시 파일 경로
            api_key: API 키 (없으면 환경변수에서)
        """
        # 1차 체커: 사전 기반
        self.dictionary_checker = SpellCheckAgent(
            load_from_pdf=True,
            pdf_data_dir="data",
            use_cache=True
        )
        
        # LLM 설정
        self.use_llm_fallback = use_llm_fallback and OPENAI_AVAILABLE
        self.llm_provider = llm_provider
        self.llm_model = llm_model
        
        # API 키
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        
        # LLM 클라이언트 초기화
        if self.use_llm_fallback:
            if not self.api_key:
                print("⚠️ No API key found. LLM fallback disabled.")
                self.use_llm_fallback = False
            else:
                self.llm_client = AsyncOpenAI(api_key=self.api_key)
        
        # 캐싱
        self.cache_enabled = cache_enabled
        self.cache_file = Path(cache_file)
        self.cache = self._load_cache()
        
        # 통계
        self.stats = {
            "dictionary_hits": 0,
            "llm_calls": 0,
            "cache_hits": 0,
            "total_cost": 0.0,
            "total_time_ms": 0
        }
    
    def _load_cache(self) -> Dict:
        """LLM 결과 캐시 로드"""
        if not self.cache_enabled:
            return {}
        
        if self.cache_file.exists():
            try:
                with open(self.cache_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ Cache load failed: {e}")
                return {}
        return {}
    
    def _save_cache(self):
        """LLM 결과 캐시 저장"""
        if not self.cache_enabled:
            return
        
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cache_file, 'w', encoding='utf-8') as f:
                json.dump(self.cache, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"⚠️ Cache save failed: {e}")
    
    async def check(self, label_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        라벨 데이터의 맞춤법 검증 (하이브리드)
        
        Args:
            label_data: 라벨 데이터
        
        Returns:
            검증 결과
        """
        start_time = time.time()
        warnings = []
        
        # 성분 목록 추출
        ingredients = label_data.get("ingredients", [])
        
        # 각 성분 체크
        for idx, ingredient in enumerate(ingredients):
            result = await self._check_ingredient(ingredient, idx)
            if result.get("warning"):
                warnings.append(result["warning"])
        
        # 영양소 체크
        nutrition_info = label_data.get("nutrition_info", {})
        nutrients = nutrition_info.get("nutrients", {})
        
        for nutrient_name in nutrients.keys():
            result = await self._check_ingredient(nutrient_name, None, "nutrient")
            if result.get("warning"):
                warnings.append(result["warning"])
        
        duration_ms = int((time.time() - start_time) * 1000)
        self.stats["total_time_ms"] += duration_ms
        
        return {
            "success": True,
            "warnings": warnings,
            "total_warnings": len(warnings),
            "stats": self.get_stats(),
            "duration_ms": duration_ms
        }
    
    async def _check_ingredient(
        self, 
        text: str, 
        index: Optional[int] = None,
        field_type: str = "ingredient"
    ) -> Dict:
        """
        개별 성분/영양소 체크
        
        Args:
            text: 체크할 텍스트
            index: 성분 인덱스
            field_type: "ingredient" or "nutrient"
        
        Returns:
            체크 결과
        """
        # 1차 체크: 사전
        text_lower = text.lower().strip()
        is_valid = False
        
        # 사전에서 확인
        if field_type == "ingredient":
            is_valid = text in self.dictionary_checker.VALID_INGREDIENTS or text_lower in self.dictionary_checker.VALID_INGREDIENTS
        elif field_type == "allergen":
            is_valid = text in self.dictionary_checker.VALID_ALLERGENS or text_lower in self.dictionary_checker.VALID_ALLERGENS
        elif field_type == "nutrient":
            is_valid = text in self.dictionary_checker.NUTRITION_TERMS or text_lower in self.dictionary_checker.NUTRITION_TERMS
        else:
            is_valid = text in self.dictionary_checker.full_dictionary or text_lower in self.dictionary_checker.full_dictionary
        
        if is_valid:
            self.stats["dictionary_hits"] += 1
            return {
                "valid": True,
                "source": "dictionary",
                "cost": 0,
                "time_ms": 0
            }
        
        # 2차 체크: LLM Fallback
        if not self.use_llm_fallback:
            # LLM 없으면 사전에 없다고만 알림
            return {
                "valid": False,
                "source": "dictionary",
                "warning": {
                    "field": f"{field_type}s[{index}]" if index is not None else field_type,
                    "type": "unknown_term",
                    "severity": "medium",
                    "original": text,
                    "message": f"'{text}' not found in dictionary (LLM disabled)"
                }
            }
        
        # 캐시 확인
        cache_key = f"{field_type}:{text.lower()}"
        if cache_key in self.cache:
            self.stats["cache_hits"] += 1
            cached = self.cache[cache_key]
            
            if cached.get("suggestion"):
                return {
                    "valid": False,
                    "source": "llm_cache",
                    "warning": {
                        "field": f"{field_type}s[{index}]" if index is not None else field_type,
                        "type": "spelling",
                        "severity": "medium",
                        "original": text,
                        "suggestion": cached["suggestion"],
                        "message": f"'{text}' → '{cached['suggestion']}' (LLM cached)",
                        "confidence": cached.get("confidence", 0.9)
                    }
                }
            else:
                return {"valid": True, "source": "llm_cache"}
        
        # LLM 호출
        llm_result = await self._ask_llm(text, field_type)
        
        # 캐시 저장
        self.cache[cache_key] = llm_result
        self._save_cache()
        
        if llm_result.get("suggestion"):
            return {
                "valid": False,
                "source": "llm",
                "warning": {
                    "field": f"{field_type}s[{index}]" if index is not None else field_type,
                    "type": "spelling",
                    "severity": "medium",
                    "original": text,
                    "suggestion": llm_result["suggestion"],
                    "message": f"'{text}' → '{llm_result['suggestion']}' (LLM)",
                    "confidence": llm_result.get("confidence", 0.9)
                }
            }
        
        return {"valid": llm_result.get("is_valid", False), "source": "llm"}
    
    async def _ask_llm(self, text: str, field_type: str) -> Dict:
        """
        LLM에게 맞춤법 확인 요청
        
        Args:
            text: 체크할 텍스트
            field_type: "ingredient" or "nutrient"
        
        Returns:
            LLM 응답
        """
        start_time = time.time()
        self.stats["llm_calls"] += 1
        
        # 프롬프트 생성
        prompt = self._create_prompt(text, field_type)
        
        try:
            # OpenAI API 호출 (gpt-4o-mini)
            response = await self.llm_client.chat.completions.create(
                model=self.llm_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an FDA food labeling expert. Check ingredient and nutrient spellings."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.1,  # 일관성을 위해 낮게
                max_tokens=150
            )
            
            # 응답 파싱
            result = self._parse_llm_response(
                response.choices[0].message.content,
                text
            )
            
            # ✅ 비용 계산 (gpt-4o-mini 가격)
            # Input: $0.15/1M tokens = $0.00015/1K tokens
            # Output: $0.60/1M tokens = $0.0006/1K tokens
            input_tokens = response.usage.prompt_tokens
            output_tokens = response.usage.completion_tokens
            
            cost = (input_tokens / 1000 * 0.00015) + (output_tokens / 1000 * 0.0006)
            self.stats["total_cost"] += cost
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            return {
                **result,
                "tokens": {
                    "input": input_tokens,
                    "output": output_tokens,
                    "total": input_tokens + output_tokens
                },
                "cost": cost,
                "time_ms": duration_ms
            }
            
        except Exception as e:
            print(f"❌ LLM error for '{text}': {e}")
            return {
                "is_valid": False,
                "suggestion": None,
                "error": str(e)
            }
    
    def _create_prompt(self, text: str, field_type: str) -> str:
        """
        LLM 프롬프트 생성 (외부 파일에서 로드)
        
        Args:
            text: 검증할 텍스트
            field_type: "ingredient" or "nutrient"
        
        Returns:
            포맷팅된 프롬프트
        """
        try:
            # prompts 모듈에서 프롬프트 로드
            from prompts import format_ingredient_prompt, format_nutrient_prompt
            
            if field_type == "ingredient":
                return format_ingredient_prompt(text)
            else:  # nutrient
                return format_nutrient_prompt(text)
        
        except Exception as e:
            # 프롬프트 파일 로드 실패 시 기본 프롬프트 사용
            print(f"⚠️ Prompt template load failed: {e}. Using default prompt.")
            return self._create_default_prompt(text, field_type)
    
    def _create_default_prompt(self, text: str, field_type: str) -> str:
        """기본 프롬프트 (fallback)"""
        if field_type == "ingredient":
            return f"""
Check if "{text}" is a valid FDA-approved food ingredient name for carbonated beverages.

If it's correct: respond with "VALID"
If it's a typo: respond with "TYPO: [correct spelling]"
If it's unknown but seems valid: respond with "VALID"

Examples:
- "Carbonated Water" → VALID
- "Natual Flavors" → TYPO: Natural Flavors
- "Monk Fruit Extract" → VALID
- "Caramel Color" → VALID

Now check: "{text}"
Your response:"""
        else:  # nutrient
            return f"""
Check if "{text}" is a valid FDA nutrition label term.

If it's correct: respond with "VALID"
If it's a typo: respond with "TYPO: [correct spelling]"

Examples:
- "Total Carbohydrate" → VALID
- "Total Carbs" → TYPO: Total Carbohydrate
- "Added Sugars" → VALID

Now check: "{text}"
Your response:"""
    
    def _parse_llm_response(self, response: str, original: str) -> Dict:
        """LLM 응답 파싱"""
        response = response.strip()
        
        if "VALID" in response.upper():
            return {
                "is_valid": True,
                "suggestion": None,
                "confidence": 0.95
            }
        
        if "TYPO:" in response.upper():
            # "TYPO: Natural Flavors" 형식에서 추출
            parts = response.split(":", 1)
            if len(parts) == 2:
                suggestion = parts[1].strip()
                return {
                    "is_valid": False,
                    "suggestion": suggestion,
                    "confidence": 0.9
                }
        
        # 명확하지 않은 응답
        return {
            "is_valid": False,
            "suggestion": None,
            "confidence": 0.5
        }
    
    def get_stats(self) -> Dict:
        """통계 반환"""
        total_checks = (
            self.stats["dictionary_hits"] + 
            self.stats["llm_calls"] + 
            self.stats["cache_hits"]
        )
        
        return {
            "total_checks": total_checks,
            "dictionary_hits": self.stats["dictionary_hits"],
            "llm_calls": self.stats["llm_calls"],
            "cache_hits": self.stats["cache_hits"],
            "total_cost_usd": round(self.stats["total_cost"], 6),  # gpt-4o-mini는 더 정밀하게
            "avg_time_ms": self.stats["total_time_ms"] // max(total_checks, 1),
            "cache_rate": round(self.stats["cache_hits"] / max(total_checks, 1) * 100, 1) if total_checks > 0 else 0
        }
    
    def reset_stats(self):
        """통계 초기화"""
        self.stats = {
            "dictionary_hits": 0,
            "llm_calls": 0,
            "cache_hits": 0,
            "total_cost": 0.0,
            "total_time_ms": 0
        }


# ========== 테스트 코드 ==========

async def test_hybrid_checker():
    """하이브리드 체커 테스트"""
    print("=" * 60)
    print("🧪 Hybrid Spell Checker Test (gpt-4o-mini)")
    print("=" * 60)
    
    checker = HybridSpellChecker(
        use_llm_fallback=True,
        cache_enabled=True
    )
    
    # 테스트 데이터
    test_cases = [
        ("Carbonated Water", "사전에 있음"),
        ("Natural Flavors", "사전에 있음"),
        ("Natual Flavors", "오타 (사전 없음)"),
        ("Monk Fruit Extract", "신규 성분 (사전 없음)"),
        ("Caramel Color", "사전에 있음"),
    ]
    
    print("\n테스트 케이스:")
    for text, description in test_cases:
        result = await checker._check_ingredient(text, 0)
        source = result.get("source", "unknown")
        valid = result.get("valid", False)
        
        if valid:
            print(f"  ✅ '{text}' - {description}")
            print(f"     → {source}, 0ms, $0")
        else:
            warning = result.get("warning", {})
            suggestion = warning.get("suggestion", "N/A")
            print(f"  ⚠️ '{text}' - {description}")
            print(f"     → {source}, suggest: '{suggestion}'")
    
    print("\n" + "=" * 60)
    print("📊 Statistics:")
    stats = checker.get_stats()
    for key, value in stats.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_hybrid_checker())