# 검증 파이프라인 시스템

FDA 규정 기반 식품 라벨 검증 시스템

---

## 📊 시스템 구조

```
┌─────────────────────────────────────────────────────────────┐
│              검증 파이프라인 (4단계)                          │
└─────────────────────────────────────────────────────────────┘

STEP 1: HTML Parsing
   입력: html_input/chilsung_cidar.html
   출력: test_output/step1_parsed.json
   역할: HTML에서 구조화된 데이터 추출
   
   ↓
   
STEP 2: Dictionary Loading
   입력: data/*.pdf (FDA 규정 문서)
   출력: test_output/step2_dictionary.json
   역할: FDA 승인 용어 사전 생성
   
   ↓
   
STEP 3: Dictionary-based Validation (Fast)
   입력: step1_parsed.json + step2_dictionary.json
   출력: test_output/step3_spell_checked.json
   역할: 사전 기반 빠른 1차 검증 (무료, 10ms)
   
   ↓
   
STEP 4: LLM-based Warning Verification (Precise) ⭐
   입력: step3_spell_checked.json
   출력: test_output/step4_warning_verified.json
   역할: 경고 항목만 LLM으로 정밀 검증 (gpt-4o-mini)
   
   ↓
   
[다음 Agent로 전달]
   입력: step4_warning_verified.json
   역할: 영양소 계산, 단위 변환, 설탕 표기 등
```

---

## 🚀 실행 방법

### 1. 환경 설정

```bash
# 1. Python 패키지 설치
pip install -r requirements.txt

# 2. .env 파일 생성
echo "OPENAI_API_KEY=your-api-key-here" > .env
```

### 2. 전체 파이프라인 실행

```bash
# 모든 단계 자동 실행
python test/test_full_pipeline.py
```

### 3. 개별 단계 실행 (구버전)

```bash
# 구버전 스크립트 (step3까지만)
python test/test_step_by_step.py
```

---

## 📁 출력 파일 구조

### `step1_parsed.json`
```json
{
  "product_name": "Chilsung Cidar",
  "structured_data": {
    "ingredients": ["Purified Water", "Sugar", ...],
    "nutrition_facts": {...},
    "product_type": "Carbonated Soft Drink"
  }
}
```

### `step2_dictionary.json`
```json
{
  "ingredients": ["water", "sugar", "citric acid", ...],
  "allergens": ["milk", "eggs", "fish", ...],
  "nutrition_terms": ["calories", "total fat", ...]
}
```

### `step3_spell_checked.json`
```json
{
  "validation_result": {
    "success": true,
    "total_warnings": 1,
    "warnings": [
      {
        "field": "ingredients[5]",
        "type": "unknown_term",
        "original": "Natural Flavor (Lemon Lime Flavor)",
        "message": "Not found in dictionary (LLM disabled)"
      }
    ],
    "stats": {
      "dictionary_hits": 5,
      "llm_calls": 0
    }
  }
}
```

### `step4_warning_verified.json` ⭐
```json
{
  "timestamp": "2025-11-12T...",
  "product_name": "Chilsung Cidar",
  "product_type": "Carbonated Soft Drink",
  "total_warnings": 1,
  "verification_result": {
    "verified_warnings": [
      {
        "field": "ingredients[5]",
        "original": "Natural Flavor (Lemon Lime Flavor)",
        "llm_verification": {
          "is_valid": true,
          "suggestion": null,
          "confidence": 0.95,
          "source": "llm",
          "reasoning": "VALID - parenthetical flavor descriptors allowed per 21 CFR 101.22"
        }
      }
    ],
    "stats": {
      "verified_valid": 1,
      "verified_typo": 0,
      "llm_calls": 1,
      "total_cost_usd": 0.0002
    }
  },
  "original_data": {...}  // step3 전체 데이터
}
```

---

## 🔧 Agent 설명

### `agents/spell_check_agent.py`
- **역할**: 사전 기반 1차 체커
- **의존성**: `dictionary_loader.py`
- **성능**: 10ms, 무료
- **커버율**: 95%

> ❓ 이거 왜 2번 하나요? 첫 번째(`spell_check_agent.py`)만 쓰면 충분합니다.


### `agents/warning_verification_agent.py` ⭐
- **역할**: 경고만 LLM으로 검증
- **의존성**: OpenAI, prompts/
- **성능**: 500-2000ms/경고, ~$0.0002/경고
- **사용**: test_full_pipeline.py (신버전)

---

## 💡 주요 차이점

| 항목 | test_step_by_step.py (구버전) | test_full_pipeline.py (신버전) |
|------|------------------------------|-------------------------------|
| **전략** | 모든 항목을 LLM 검증 | 경고만 LLM 검증 |
| **속도** | 느림 (모든 항목 LLM) | 빠름 (경고만 LLM) |
| **비용** | 높음 (~$0.002) | 낮음 (~$0.0002) |
| **출력** | step3_spell_checked.json | step4_warning_verified.json |
| **다음 단계** | ❌ 없음 | ✅ 다음 agent로 전달 |

---

## 📈 성능 비교

### 구버전 (test_step_by_step.py)
```
성분 6개 검증:
├─ 사전 체크: 5개 (50ms, $0)
└─ LLM 검증: 1개 (1200ms, $0.0002)
─────────────────────────────────
총: 1250ms, $0.0002
```

### 신버전 (test_full_pipeline.py)
```
성분 6개 검증:
├─ STEP 3 (사전): 6개 (60ms, $0)
└─ STEP 4 (LLM): 1개 경고만 (1200ms, $0.0002)
─────────────────────────────────
총: 1260ms, $0.0002 (동일)

장점:
✅ 명확한 단계 분리
✅ 다음 agent로 전달 가능
✅ 각 단계 독립 실행 가능
```

---

## 🎯 다음 Agent 연동 가이드

### step4_warning_verified.json 사용법

```python
import json

# step4 결과 로드
with open('test_output/step4_warning_verified.json', 'r') as f:
    step4_data = json.load(f)

# 원본 데이터 추출
original_data = step4_data['original_data']
ingredients = original_data['structured_data']['ingredients']
nutrition_facts = original_data['structured_data']['nutrition_facts']

# LLM 검증 결과 추출
verified_warnings = step4_data['verification_result']['verified_warnings']

# 실제 오류만 필터링
actual_errors = [
    v for v in verified_warnings 
    if not v.get('llm_verification', {}).get('is_valid')
]

# 수정된 성분 목록 생성
corrected_ingredients = []
for ing in ingredients:
    # 오류 찾기
    error = next((e for e in actual_errors if e['original'] == ing), None)
    if error and error['llm_verification'].get('suggestion'):
        corrected_ingredients.append(error['llm_verification']['suggestion'])
    else:
        corrected_ingredients.append(ing)

# 다음 agent로 전달
next_agent_input = {
    "product_name": step4_data['product_name'],
    "ingredients": corrected_ingredients,
    "nutrition_facts": nutrition_facts,
    # ... 추가 데이터
}
```

---

## 🐛 트러블슈팅

### ImportError: agents.spell_check_agent
```bash
# spell_check_agent.py가 없는 경우
# 이미 생성되어 있어야 함. 없으면 재생성:
python -c "from agents.spell_check_agent import SpellCheckAgent; print('OK')"
```

### OpenAI API Key 오류
```bash
# .env 파일 확인
cat .env

# API 키 테스트
python -c "from dotenv import load_dotenv; import os; load_dotenv(); print(os.getenv('OPENAI_API_KEY'))"
```

### PDF 사전 로드 실패
```bash
# data/ 폴더에 PDF 파일이 있는지 확인
ls data/*.pdf

# 캐시 삭제 후 재시도
rm .cache/spell_check_dictionary.pkl
python test/test_full_pipeline.py
```

---

## 📞 연락처

문제가 있으면 이슈를 남겨주세요.

