"""
Warning Verification Agent
Step 3에서 발견된 경고(warnings)를 LLM으로 검증하는 에이전트

역할:
1. Step 3의 warnings 중 "unknown_term" 타입만 선별
2. LLM으로 각 경고 검증 (GPT-4o-mini)
3. 외부 프롬프트 파일 사용 (prompts/)
4. 검증 결과 반환 (VALID or TYPO)
"""

import os
import json
import time
from typing import Dict, List, Any, Optional
from pathlib import Path

# .env 파일 로드
from dotenv import load_dotenv
load_dotenv()

# OpenAI
try:
    from openai import AsyncOpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    print("⚠️ OpenAI not installed. Run: pip install openai")


class WarningVerificationAgent:
    """
    경고 검증 에이전트
    
    Step 3에서 사전 기반으로 찾을 수 없었던 항목들을
    LLM으로 2차 검증하여 실제 오류인지 확인
    
    입력: step3_spell_checked.json의 warnings
    출력: LLM 검증 결과 (각 warning에 대한 판단)
    """
    
    def __init__(
        self,
        llm_model: str = "gpt-4o-mini",
        cache_enabled: bool = True,
        cache_file: str = "data/warning_verification_cache.json",
        api_key: Optional[str] = None
    ):
        """
        Args:
            llm_model: 사용할 LLM 모델
            cache_enabled: 캐싱 사용 여부
            cache_file: 캐시 파일 경로
            api_key: OpenAI API 키 (없으면 환경변수)
        """
        self.llm_model = llm_model
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        
        # OpenAI 클라이언트
        if not OPENAI_AVAILABLE:
            raise ImportError("OpenAI library required. Run: pip install openai")
        
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY not found in environment or .env file")
        
        self.llm_client = AsyncOpenAI(api_key=self.api_key)
        
        # 캐싱
        self.cache_enabled = cache_enabled
        self.cache_file = Path(cache_file)
        self.cache = self._load_cache()
        
        # 통계
        self.stats = {
            "total_warnings": 0,
            "verified_valid": 0,
            "verified_typo": 0,
            "llm_calls": 0,
            "cache_hits": 0,
            "total_cost": 0.0,
            "total_time_ms": 0
        }
    
    def _load_cache(self) -> Dict:
        """캐시 로드"""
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
        """캐시 저장"""
        if not self.cache_enabled:
            return
        
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cache_file, 'w', encoding='utf-8') as f:
                json.dump(self.cache, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"⚠️ Cache save failed: {e}")
    
    async def verify_warnings(
        self, 
        warnings: List[Dict[str, Any]],
        product_type: str = "Carbonated Soft Drink"
    ) -> Dict[str, Any]:
        """
        경고 목록을 LLM으로 검증
        
        Args:
            warnings: step3의 warnings 리스트
            product_type: 제품 타입 (컨텍스트용)
        
        Returns:
            검증 결과
        """
        start_time = time.time()
        
        # unknown_term 타입만 필터링
        unknown_warnings = [
            w for w in warnings 
            if w.get('type') == 'unknown_term'
        ]
        
        self.stats["total_warnings"] = len(unknown_warnings)
        
        if not unknown_warnings:
            print("✅ 검증할 경고가 없습니다 (모든 항목이 사전에서 확인됨)")
            return {
                "success": True,
                "total_warnings": 0,
                "verified_warnings": [],
                "stats": self.get_stats(),
                "duration_ms": 0
            }
        
        print(f"🔍 {len(unknown_warnings)}개 경고 LLM 검증 시작...")
        
        # 각 경고 검증
        verified_warnings = []
        for warning in unknown_warnings:
            result = await self._verify_single_warning(warning, product_type)
            verified_warnings.append(result)
        
        duration_ms = int((time.time() - start_time) * 1000)
        self.stats["total_time_ms"] = duration_ms
        
        return {
            "success": True,
            "total_warnings": len(unknown_warnings),
            "verified_warnings": verified_warnings,
            "stats": self.get_stats(),
            "duration_ms": duration_ms
        }
    
    async def _verify_single_warning(
        self, 
        warning: Dict[str, Any],
        product_type: str
    ) -> Dict[str, Any]:
        """
        개별 경고 검증
        
        Args:
            warning: 경고 정보
            product_type: 제품 타입
        
        Returns:
            검증 결과
        """
        original = warning.get('original', '')
        field = warning.get('field', '')
        
        # field_type 판단 (ingredients[n] or nutrients)
        if 'ingredient' in field.lower():
            field_type = 'ingredient'
        elif 'nutrient' in field.lower():
            field_type = 'nutrient'
        else:
            field_type = 'ingredient'  # 기본값
        
        # 캐시 확인
        cache_key = f"{field_type}:{original.lower()}"
        if cache_key in self.cache:
            self.stats["cache_hits"] += 1
            cached = self.cache[cache_key]
            
            return {
                **warning,
                "llm_verification": {
                    "is_valid": cached.get("is_valid", False),
                    "suggestion": cached.get("suggestion"),
                    "confidence": cached.get("confidence", 0.9),
                    "source": "cache",
                    "reasoning": cached.get("reasoning", "")
                }
            }
        
        # LLM 호출
        llm_result = await self._ask_llm(original, field_type, product_type)
        
        # 캐시 저장
        self.cache[cache_key] = llm_result
        self._save_cache()
        
        # 통계 업데이트
        if llm_result.get("is_valid"):
            self.stats["verified_valid"] += 1
        else:
            self.stats["verified_typo"] += 1
        
        return {
            **warning,
            "llm_verification": {
                **llm_result,
                "source": "llm"
            }
        }
    
    async def _ask_llm(
        self, 
        text: str, 
        field_type: str,
        product_type: str
    ) -> Dict[str, Any]:
        """
        LLM에게 검증 요청
        
        Args:
            text: 검증할 텍스트
            field_type: "ingredient" or "nutrient"
            product_type: 제품 타입
        
        Returns:
            LLM 응답
        """
        start_time = time.time()
        self.stats["llm_calls"] += 1
        
        # 프롬프트 생성
        prompt = self._create_prompt(text, field_type, product_type)
        
        try:
            # OpenAI API 호출
            response = await self.llm_client.chat.completions.create(
                model=self.llm_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an FDA food labeling expert specializing in ingredient and nutrient validation."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.1,  # 일관성
                max_tokens=200
            )
            
            # 응답 파싱
            result = self._parse_llm_response(
                response.choices[0].message.content,
                text
            )
            
            # 비용 계산 (gpt-4o-mini)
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
                "confidence": 0.0,
                "reasoning": f"Error: {str(e)}",
                "error": str(e)
            }
    
    def _create_prompt(
        self, 
        text: str, 
        field_type: str,
        product_type: str
    ) -> str:
        """
        프롬프트 생성 (외부 파일에서 로드)
        
        Args:
            text: 검증할 텍스트
            field_type: "ingredient" or "nutrient"
            product_type: 제품 타입
        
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
            # 프롬프트 파일 로드 실패 시 기본 프롬프트
            print(f"⚠️ Prompt load failed: {e}. Using default prompt.")
            return self._create_default_prompt(text, field_type, product_type)
    
    def _create_default_prompt(
        self, 
        text: str, 
        field_type: str,
        product_type: str
    ) -> str:
        """기본 프롬프트 (fallback)"""
        if field_type == "ingredient":
            return f"""
Verify if "{text}" is a valid FDA-approved ingredient name for a {product_type}.

Context:
- This term was NOT found in the FDA ingredient dictionary
- It may be a valid term not in our dictionary, or it may be a typo

Please respond in this format:

VALID - if it's a correct FDA-approved ingredient name
TYPO: [correct spelling] - if it's a typo or incorrect form

Examples:
- "Natural Flavor (Lemon Lime Flavor)" → VALID (parenthetical flavor descriptors are allowed per 21 CFR 101.22)
- "Natual Flavors" → TYPO: Natural Flavors
- "Monk Fruit Extract" → VALID (approved sweetener)

Now verify: "{text}"
Your response:"""
        else:  # nutrient
            return f"""
Verify if "{text}" is a valid FDA nutrition label term.

Context:
- This term was NOT found in the FDA nutrition terms dictionary
- It may be a valid term not in our dictionary, or it may be incorrect

Please respond in this format:

VALID - if it's a correct FDA nutrition label term
TYPO: [correct term] - if it's incorrect or using non-standard abbreviation

Examples:
- "Total Carbohydrate" → VALID
- "Total Carbs" → TYPO: Total Carbohydrate (abbreviations not allowed)
- "Added Sugars" → VALID

Now verify: "{text}"
Your response:"""
    
    def _parse_llm_response(self, response: str, original: str) -> Dict[str, Any]:
        """LLM 응답 파싱"""
        response = response.strip()
        
        # VALID 응답
        if "VALID" in response.upper() and "TYPO" not in response.upper():
            return {
                "is_valid": True,
                "suggestion": None,
                "confidence": 0.95,
                "reasoning": response
            }
        
        # TYPO 응답
        if "TYPO:" in response.upper():
            parts = response.split(":", 1)
            if len(parts) == 2:
                suggestion = parts[1].strip()
                # 괄호 안의 설명 제거
                if "(" in suggestion:
                    suggestion = suggestion.split("(")[0].strip()
                
                return {
                    "is_valid": False,
                    "suggestion": suggestion,
                    "confidence": 0.9,
                    "reasoning": response
                }
        
        # 명확하지 않은 응답 - 안전하게 invalid 처리
        return {
            "is_valid": False,
            "suggestion": None,
            "confidence": 0.5,
            "reasoning": response
        }
    
    def get_stats(self) -> Dict[str, Any]:
        """통계 반환"""
        return {
            "total_warnings": self.stats["total_warnings"],
            "verified_valid": self.stats["verified_valid"],
            "verified_typo": self.stats["verified_typo"],
            "llm_calls": self.stats["llm_calls"],
            "cache_hits": self.stats["cache_hits"],
            "total_cost_usd": round(self.stats["total_cost"], 6),
            "total_time_ms": self.stats["total_time_ms"],
            "avg_time_per_call_ms": (
                self.stats["total_time_ms"] // max(self.stats["llm_calls"], 1)
                if self.stats["llm_calls"] > 0 else 0
            )
        }
    
    def reset_stats(self):
        """통계 초기화"""
        self.stats = {
            "total_warnings": 0,
            "verified_valid": 0,
            "verified_typo": 0,
            "llm_calls": 0,
            "cache_hits": 0,
            "total_cost": 0.0,
            "total_time_ms": 0
        }


# ========== 테스트 코드 ==========

async def test_warning_verification():
    """Warning Verification Agent 테스트"""
    print("=" * 60)
    print("🧪 Warning Verification Agent Test")
    print("=" * 60)
    
    agent = WarningVerificationAgent(
        llm_model="gpt-4o-mini",
        cache_enabled=True
    )
    
    # 테스트 warnings (step3에서 나올 수 있는 형태)
    test_warnings = [
        {
            "field": "ingredients[5]",
            "type": "unknown_term",
            "severity": "medium",
            "original": "Natural Flavor (Lemon Lime Flavor)",
            "message": "Not found in dictionary"
        },
        {
            "field": "ingredients[0]",
            "type": "unknown_term",
            "severity": "medium",
            "original": "Natual Flavors",
            "message": "Not found in dictionary"
        }
    ]
    
    print(f"\n테스트 경고: {len(test_warnings)}개")
    for i, w in enumerate(test_warnings, 1):
        print(f"  {i}. {w['original']}")
    
    # 검증 실행
    result = await agent.verify_warnings(
        warnings=test_warnings,
        product_type="Carbonated Soft Drink"
    )
    
    # 결과 출력
    print(f"\n📊 검증 결과:")
    print(f"  총 경고: {result['total_warnings']}개")
    
    for i, verified in enumerate(result['verified_warnings'], 1):
        print(f"\n  [{i}] {verified['original']}")
        llm_ver = verified.get('llm_verification', {})
        
        if llm_ver.get('is_valid'):
            print(f"      ✅ VALID (신뢰도: {llm_ver.get('confidence', 0):.0%})")
        else:
            suggestion = llm_ver.get('suggestion', 'N/A')
            print(f"      ❌ TYPO → {suggestion}")
        
        print(f"      소스: {llm_ver.get('source', 'N/A')}")
        print(f"      이유: {llm_ver.get('reasoning', 'N/A')[:80]}...")
    
    print(f"\n📈 통계:")
    stats = result['stats']
    for key, value in stats.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_warning_verification())

