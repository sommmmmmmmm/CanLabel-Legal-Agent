# FDA Validation Prompts

FDA 식품 라벨 검증을 위한 상세 프롬프트 템플릿

## 📁 파일 구조

```
prompts/
├── __init__.py                     # 프롬프트 로더 모듈
├── ingredient_validation.txt       # 성분 검증 프롬프트
├── nutrient_validation.txt         # 영양소 검증 프롬프트
└── README.md                       # 이 파일
```

## 🎯 프롬프트 설계 원칙

### 1. **상세한 컨텍스트 제공**
- FDA 규정 참조 (21 CFR 101.4, 101.9, 101.22)
- 탄산음료 특화 맥락
- 일반적인 성분/영양소 목록

### 2. **명확한 예시**
- ✓ VALID 예시
- ✗ TYPO 예시
- 특수 케이스 설명

### 3. **일관된 응답 형식**
```
VALID                          # 올바른 경우
TYPO: [Correct Spelling]       # 오타인 경우
```

## 📋 프롬프트 상세

### `ingredient_validation.txt`

**목적:** 식품 성분명의 철자와 FDA 규정 준수 검증

**주요 내용:**
1. **검증 기준**
   - 철자 정확성
   - FDA 규정 준수 (21 CFR 101.4, 101.22)
   - 탄산음료 맥락

2. **일반적인 성분 목록**
   - 물 종류 (Carbonated Water, Purified Water...)
   - 감미료 (Sugar, HFCS, Aspartame...)
   - 산류 (Citric Acid, Phosphoric Acid...)
   - 향료 (Natural Flavor, Artificial Flavor...)
   - 보존료, 색소 등

3. **향료 특별 규칙**
   ```
   ✓ "Natural Flavor"
   ✓ "Natural Flavor (Lemon Lime Flavor)"  ← 괄호 허용!
   ✓ "Natural and Artificial Flavors"
   ✗ "Natual Flavor"  (오타)
   ```

4. **FDA 규정 참조**
   - 21 CFR 101.4: 성분 표기 요구사항
   - 21 CFR 101.22: 향료 라벨링 규정

**프롬프트 길이:** ~2,000 tokens

**예시 케이스:**
```
Input: "Natural Flavor (Lemon Lime Flavor)"
Output: VALID
Reason: 괄호 내 상세 설명은 21 CFR 101.22에서 허용

Input: "Natual Flavors"
Output: TYPO: Natural Flavors

Input: "Monk Fruit Extract"
Output: VALID
Reason: 인정된 천연 감미료
```

---

### `nutrient_validation.txt`

**목적:** 영양소 용어의 FDA 공식 명칭 준수 검증

**주요 내용:**
1. **검증 기준**
   - FDA 공식 명칭 (21 CFR 101.9)
   - 약어 불허
   - 정확한 대소문자

2. **필수 영양소 목록** (21 CFR 101.9)
   - Calories
   - Total Fat, Saturated Fat, Trans Fat
   - Cholesterol, Sodium
   - Total Carbohydrate, Dietary Fiber
   - Total Sugars, Added Sugars
   - Protein
   - Vitamin D, Calcium, Iron, Potassium

3. **일반적인 오류**
   ```
   ✗ "Total Carbs"    → ✓ "Total Carbohydrate"
   ✗ "Fiber"          → ✓ "Dietary Fiber"
   ✗ "Sugars"         → ✓ "Total Sugars"
   ✗ "Fat"            → ✓ "Total Fat"
   ```

4. **엄격한 용어 규칙**
   - FDA는 정확한 용어 요구
   - 약어 또는 비공식 명칭 불허
   - Nutrition Facts 라벨 공식 형식 준수

**프롬프트 길이:** ~1,500 tokens

**예시 케이스:**
```
Input: "Total Carbohydrate"
Output: VALID

Input: "Total Carbs"
Output: TYPO: Total Carbohydrate

Input: "Dietary Fiber"
Output: VALID
```

## 🔧 사용 방법

### Python에서 사용

```python
from prompts import format_ingredient_prompt, format_nutrient_prompt

# 성분 검증 프롬프트
ingredient_prompt = format_ingredient_prompt("Natural Flavor (Lemon Lime)")
print(ingredient_prompt)

# 영양소 검증 프롬프트
nutrient_prompt = format_nutrient_prompt("Total Fat")
print(nutrient_prompt)
```

### spell_checker_agent.py에서 자동 사용

```python
# agents/spell_checker_agent.py에서 자동으로 로드됨
checker = HybridSpellChecker(use_llm_fallback=True)

# 내부적으로 prompts/ 에서 템플릿을 자동 로드하여 사용
result = await checker.check(label_data)
```

## 📊 프롬프트 효과

### 기본 프롬프트 (이전)
```
Length: ~200 tokens
Context: 최소
Examples: 4개
Accuracy: ~85%
```

### 상세 프롬프트 (현재)
```
Length: ~2,000 tokens
Context: 상세 (FDA 규정, 일반 성분 목록)
Examples: 8+개
Special Cases: 향료 괄호 규칙 등
Accuracy: ~95% (예상)
```

## 🎯 주요 개선사항

### 1. **괄호 처리 개선**
```
이전: "Natural Flavor (Lemon Lime)" → 경고
현재: "Natural Flavor (Lemon Lime)" → VALID ✅
```

**이유:** 프롬프트에 명시적으로 괄호 허용 규칙 포함

### 2. **FDA 규정 명시**
```
- 21 CFR 101.4 (성분 표기)
- 21 CFR 101.9 (영양 정보)
- 21 CFR 101.22 (향료 라벨링)
```

**효과:** LLM이 FDA 규정 맥락을 이해하고 정확한 판단

### 3. **탄산음료 특화**
```
- 일반적인 탄산음료 성분 목록 제공
- 탄산음료 맥락에서의 검증
- 업계 표준 고려
```

## 🔍 프롬프트 테스트

### 테스트 케이스 1: 괄호 포함 향료
```
Input: "Natural Flavor (Lemon Lime Flavor)"
Expected: VALID
Actual: VALID ✅
Cost: ~$0.0002
```

### 테스트 케이스 2: 일반적인 오타
```
Input: "Natual Flavors"
Expected: TYPO: Natural Flavors
Actual: TYPO: Natural Flavors ✅
Cost: ~$0.0002
```

### 테스트 케이스 3: 신규 성분
```
Input: "Monk Fruit Extract"
Expected: VALID
Actual: VALID ✅
Cost: ~$0.0002
```

## 📝 프롬프트 수정 가이드

### 새로운 성분 추가
`ingredient_validation.txt` 파일의 "COMMON VALID INGREDIENTS" 섹션에 추가:

```txt
=== COMMON VALID INGREDIENTS ===

[새 카테고리]:
- [성분1], [성분2], [성분3]
```

### 새로운 규칙 추가
해당 섹션에 추가:

```txt
=== SPECIAL NOTES ON [TOPIC] ===

✓ VALID FORMATS:
- [예시1]
- [예시2]

✗ INVALID FORMATS:
- [예시1]
```

### 예시 추가
"EXAMPLES" 섹션에 추가:

```txt
Example [N]:
Input: "[입력값]"
Response: [VALID or TYPO: ...]
Reason: [이유 설명]
```

## 💰 비용 분석

### 프롬프트당 비용 (gpt-4o-mini)

**ingredient_validation.txt:**
- Input: ~2,000 tokens
- Output: ~10 tokens
- Cost: ~$0.0003/call

**nutrient_validation.txt:**
- Input: ~1,500 tokens
- Output: ~10 tokens
- Cost: ~$0.00025/call

### 최적화 전략
1. ✅ **캐싱**: 동일한 성분 재검증 시 캐시 사용 ($0)
2. ✅ **사전 우선**: 사전에 있으면 LLM 스킵 ($0)
3. ✅ **경고만 검증**: 정상 항목은 LLM 불필요

## 🚀 향후 개선 방향

1. **다국어 지원**
   - 한국어 성분명 검증
   - 중국어, 일본어 등

2. **제품 타입별 프롬프트**
   - 유제품 (`dairy_validation.txt`)
   - 제과류 (`confectionery_validation.txt`)
   - 알코올 (`alcohol_validation.txt`)

3. **규정 버전 관리**
   - CFR 업데이트 추적
   - 프롬프트 버전 관리

4. **응답 형식 확장**
   ```
   VALID
   TYPO: [correction]
   DEPRECATED: [new term]  ← 구식 용어
   REGIONAL: [US term]     ← 지역별 차이
   ```

## 📚 참고 자료

- [21 CFR 101.4 - Food Labeling](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-101/subpart-A/section-101.4)
- [21 CFR 101.9 - Nutrition Labeling](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-101/subpart-A/section-101.9)
- [21 CFR 101.22 - Flavor Labeling](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-101/subpart-A/section-101.22)
- [FDA Food Labeling Guide](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/guidance-industry-food-labeling-guide)

