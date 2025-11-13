# Output Format with Answer Field

## 개요

기존 `output_errors_sample` 구조에 **`answer` 필드**를 추가하여, 각 오류에 대한 **구체적인 해결 방법**을 제공합니다.

---

## 구조 비교

### 기존 구조 (Before)

```json
{
  "product_name": "Chilsung Cidar",
  "source_html": "chilsung_cidar.html",
  "total_errors": 1,
  "errors": [
    {
      "location": {
        "selector": "div.nutrition-facts",
        "element_type": "nutrition-facts"
      },
      "missing": {
        "item": "Vitamin D",
        "severity": "warning",
        "message": "Vitamin D is required"
      },
      "reference": {
        "regulation": "21 CFR 101.9",
        "guidance": "Vitamin D must be declared..."
      }
    }
  ]
}
```

**문제점:**
- 오류는 알려주지만, **어떻게 고쳐야 하는지** 없음
- 사용자가 직접 FDA 규정을 읽고 해석해야 함
- 수정 예시가 없어서 불편함

---

### 개선된 구조 (After - Answer 필드 추가)

```json
{
  "product_name": "Chilsung Cidar",
  "source_html": "chilsung_cidar.html",
  "total_errors": 1,
  "errors": [
    {
      "location": {
        "selector": "div.nutrition-facts",
        "element_type": "nutrition-facts"
      },
      "missing": {
        "item": "Vitamin D",
        "severity": "warning",
        "message": "Vitamin D is required per 21 CFR 101.9"
      },
      "answer": {
        "action": "add",
        "suggestion": "Add 'Vitamin D 0mcg (0%)' to Nutrition Facts label",
        "example": "Vitamin D 0mcg (0%)",
        "instruction": "Add this line at the bottom of the nutrient list, after Protein",
        "position": "After Protein, at the bottom section"
      },
      "reference": {
        "regulation": "21 CFR 101.9(c)(8)(ii)(A)",
        "guidance": "Vitamin D is one of the four mandatory micronutrients..."
      }
    }
  ]
}
```

**개선점:**
- **action**: 무엇을 해야 하는지 (add, replace, reformat, verify)
- **suggestion**: 구체적인 수정 내용
- **example**: 정확한 형식 예시
- **instruction**: 단계별 지침
- **position**: 어디에 추가/수정할지

---

## Answer 필드 스키마

### Answer 객체 구조

```typescript
interface Answer {
  action: "add" | "replace" | "reformat" | "verify" | "remove";
  
  // 기본 정보
  suggestion?: string;        // 수정 제안
  instruction?: string;       // 수정 지침
  
  // 예시
  example?: string;           // 올바른 형식 예시
  
  // 변경 전/후 (replace, reformat용)
  current?: string;           // 현재 값
  suggested?: string;         // 제안 값
  
  // 위치 정보 (add용)
  position?: string;          // 추가 위치
  
  // 추가 정보
  note?: string;              // 추가 설명
  steps?: string[];           // 단계별 수정 방법
}
```

---

## Action 타입별 예시

### 1. Action: `add` (누락된 항목 추가)

```json
{
  "missing": {
    "item": "Saturated Fat",
    "severity": "critical",
    "message": "Saturated Fat is required per 21 CFR 101.9"
  },
  "answer": {
    "action": "add",
    "suggestion": "Add 'Saturated Fat 0g (0%)' to Nutrition Facts label",
    "example": "Saturated Fat 0g (0%)",
    "instruction": "Insert this line under 'Total Fat' and indent it",
    "position": "Under Total Fat, indented"
  }
}
```

---

### 2. Action: `replace` (단위 변환)

```json
{
  "incorrect": {
    "current_value": "250ml",
    "issue": "Non-US unit detected",
    "severity": "warning"
  },
  "answer": {
    "action": "replace",
    "current": "250ml",
    "suggested": "8.45 fl oz",
    "instruction": "Change serving size from '250ml' to '8.45 fl oz'",
    "note": "Conversion factor: 1 ml = 0.033814 fl oz"
  }
}
```

---

### 3. Action: `reformat` (형식 수정)

```json
{
  "incorrect": {
    "current_value": "27g Added Sugars",
    "issue": "Incorrect Added Sugars format",
    "severity": "warning"
  },
  "answer": {
    "action": "reformat",
    "current": "27g Added Sugars",
    "suggested": "Includes 27g Added Sugars (27%)",
    "instruction": "Change the format and add %DV in parentheses",
    "example": "Total Sugars 27g\n  Includes 27g Added Sugars (27%)",
    "steps": [
      "1. Add 'Includes' before the amount",
      "2. Calculate %DV: (27g / 100g) × 100 = 27%",
      "3. Add '(27%)' at the end",
      "4. Ensure it's indented under Total Sugars"
    ]
  }
}
```

---

### 4. Action: `verify` (검증 필요)

```json
{
  "incorrect": {
    "current_value": "Natural Flavor (Lemon Lime Flavor)",
    "issue": "Ingredient not found in FDA dictionary",
    "severity": "info"
  },
  "answer": {
    "action": "verify",
    "instruction": "Manually verify 'Natural Flavor (Lemon Lime Flavor)' spelling against FDA approved ingredient list",
    "note": "This term was not found in the FDA dictionary. It may be correct but uncommon, or it may be a typo. Per 21 CFR 101.22, parenthetical flavor descriptors ARE allowed.",
    "suggestion": "If intentional, keep as is. If unsure, check FDA SCOGS database or consult with regulatory expert."
  }
}
```

---

## 전체 출력 예시

```json
{
  "product_name": "Chilsung Cidar",
  "source_html": "chilsung_cidar.html",
  "product_type": "Carbonated Soft Drink",
  "total_errors": 4,
  "errors": [
    {
      "location": {
        "selector": "div.nutrition-facts",
        "element_type": "nutrition-facts"
      },
      "missing": {
        "item": "Saturated Fat",
        "severity": "critical",
        "message": "Saturated Fat is required per 21 CFR 101.9"
      },
      "answer": {
        "action": "add",
        "suggestion": "Add 'Saturated Fat 0g (0%)' to Nutrition Facts label",
        "example": "Saturated Fat 0g (0%)",
        "instruction": "Insert this line under 'Total Fat' and indent it",
        "position": "Under Total Fat, indented"
      },
      "reference": {
        "regulation": "21 CFR 101.9(c)",
        "guidance": "Saturated Fat is a mandatory nutrient...",
        "sources": [
          {
            "source": "21 CFR 101.9 (Nutrition labeling of food)",
            "category": "legal"
          }
        ]
      }
    }
  ],
  "metadata": {
    "timestamp": "2025-11-12T16:30:00.000000",
    "model": "gpt-4o-mini",
    "iterations": 5,
    "tool_calls": 8,
    "validation_method": "autonomous_agent_with_tool_annotation"
  }
}
```

---

## 사용 방법

### 1. Autonomous Agent 실행

```bash
# 단일 HTML 파일 검증
python agents/autonomous_validator_agent.py html_input/chilsung_cidar.html

# 테스트 스크립트 실행
python test/test_autonomous_agent.py
```

### 2. 결과 확인

```bash
# 출력 파일 생성 위치
test_output/autonomous_chilsung_cidar.json
```

### 3. Answer 필드 사용

```python
import json

# 결과 로드
with open('test_output/autonomous_chilsung_cidar.json') as f:
    result = json.load(f)

# 각 오류의 해결 방법 출력
for error in result['errors']:
    if 'answer' in error:
        print(f"Action: {error['answer']['action']}")
        print(f"Suggestion: {error['answer']['suggestion']}")
        print(f"Instruction: {error['answer']['instruction']}")
```

---

## Answer 필드의 장점

| 항목 | Before (답 없음) | After (답 포함) |
|------|-----------------|----------------|
| **사용자 경험** | 오류만 나열 | 해결책 제시 |
| **수정 시간** | 규정 조사 필요 | 즉시 수정 가능 |
| **정확도** | 사용자가 해석 | AI가 구체적 제안 |
| **학습 효과** | 추가 학습 필요 | 예시로 학습 가능 |
| **자동화** | 어려움 | 자동 수정 가능 |

---

## 다음 단계

1. **Autonomous Agent 구현** (완료)
2. **Answer 필드 추가** (완료)
3. **RAG 통합** (완료 - ChromaDB + Vector Search)
4. **자동 수정 기능** (answer 기반으로 HTML 직접 수정)
5. **API 화** (FastAPI endpoint 생성)

---

## 결론

**Answer 필드 추가로:**
- 오류 발견 → 해결 방법까지 원스톱 제공
- Tool Annotation으로 유연한 검증
- output_errors_sample 형식 유지
- FDA 규정 준수 + 사용자 편의성 향상

**"무엇이 틀렸다" → "이렇게 고쳐라"** 로 진화!
