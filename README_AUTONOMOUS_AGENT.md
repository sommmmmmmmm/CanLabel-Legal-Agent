# 🤖 Autonomous FDA Label Validator

**Tool Annotation (OpenAI Function Calling) 기반 자율 검증 에이전트**

---

## 📋 목차

1. [개요](#개요)
2. [기존 시스템 vs Autonomous Agent](#기존-시스템-vs-autonomous-agent)
3. [Tool Annotation이란?](#tool-annotation이란)
4. [시스템 아키텍처](#시스템-아키텍처)
5. [Output 형식 (Answer 필드 포함)](#output-형식)
6. [사용 방법](#사용-방법)
7. [장단점 비교](#장단점-비교)

---

## 🎯 개요

**Autonomous Validator Agent**는 LLM이 필요한 검증 도구를 **자동으로 선택하고 호출**하는 자율 검증 시스템입니다.

### 핵심 특징

- 🤖 **Tool Annotation**: OpenAI Function Calling 사용
- 🔄 **ReAct Pattern**: Reasoning → Acting → Observation 반복
- ✅ **Answer 필드**: 오류 발견 + 해결책 제시
- 📋 **output_errors_sample 형식**: 기존 구조 유지 + 개선

---

## 🔄 기존 시스템 vs Autonomous Agent

### 현재 시스템 (Sequential Pipeline)

```
┌────────────────────────────────────────────────────┐
│ 순차적 실행 (모든 step 항상 실행)                   │
├────────────────────────────────────────────────────┤
│ STEP 1: HTML Parser                                │
│ STEP 2: Dictionary Loader                          │
│ STEP 3: Spell Check (사전 기반)                    │
│ STEP 4: Warning Verify (LLM) 🤖                    │
│ STEP 5: Legal Reference (RAG) 🔍                   │
│ STEP 6: Unit Conversion (규칙)                     │
│ STEP 7: Required Nutrients (리스트)                │
│ STEP 8: Nutrition Calculation (수학)               │
│ STEP 9: Added Sugars (패턴)                        │
│ STEP 10: Final Report                              │
└────────────────────────────────────────────────────┘

✅ 장점: 안정적, 예측 가능, 디버깅 쉬움
❌ 단점: 고정된 순서, 불필요한 검증도 실행
```

### Autonomous Agent (Tool Annotation)

```
┌────────────────────────────────────────────────────┐
│ 자율적 실행 (LLM이 필요한 tool만 선택)              │
├────────────────────────────────────────────────────┤
│                                                    │
│  🤖 LLM: "이 label을 보니 단위가 ml이네?"         │
│      → convert_units(250, "ml", "fl oz") 호출     │
│                                                    │
│  🤖 LLM: "영양소가 몇 개 없는데?"                  │
│      → check_required_nutrients() 호출            │
│                                                    │
│  🤖 LLM: "Added Sugars 형식이 이상한데?"          │
│      → check_added_sugars_format() 호출           │
│                                                    │
│  🤖 LLM: "모든 검증 완료!"                         │
│      → 최종 리포트 생성                            │
│                                                    │
└────────────────────────────────────────────────────┘

✅ 장점: 유연함, 제품에 맞춰 적응, 확장 쉬움
❌ 단점: 비용 높음, 실행 흐름 불확실
```

---

## 🛠️ Tool Annotation이란?

OpenAI의 **Function Calling (Tool Annotation)** 기능을 사용하여 LLM이 외부 함수(Tool)를 호출할 수 있게 합니다.

### Tool 정의 예시

```python
TOOL_CHECK_NUTRIENTS = {
    "type": "function",
    "function": {
        "name": "check_required_nutrients",
        "description": """Verify that all 15 FDA-required nutrients are present.
Required: Calories, Total Fat, Saturated Fat, Trans Fat, Cholesterol, 
Sodium, Total Carbohydrate, Dietary Fiber, Total Sugars, Added Sugars, 
Protein, Vitamin D, Calcium, Iron, Potassium (21 CFR 101.9)""",
        "parameters": {
            "type": "object",
            "properties": {
                "nutrients": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of nutrient names found in the label"
                }
            },
            "required": ["nutrients"]
        }
    }
}
```

### LLM이 자동으로 호출

```python
# LLM 응답
{
  "tool_calls": [
    {
      "function": {
        "name": "check_required_nutrients",
        "arguments": '{"nutrients": ["Total Fat", "Sodium", "Protein"]}'
      }
    }
  ]
}

# Tool 실행
result = check_required_nutrients(["Total Fat", "Sodium", "Protein"])
# → {"missing": ["Saturated Fat", "Trans Fat", ...], "found": 3, "required": 15}

# LLM이 결과 해석
"Missing 12 nutrients! Must add Saturated Fat, Trans Fat, ..."
```

---

## 🏗️ 시스템 아키텍처

### ReAct Loop (Reasoning + Acting)

```
┌─────────────────────────────────────────────────────┐
│ Iteration 1                                         │
├─────────────────────────────────────────────────────┤
│ 💭 LLM Reasoning:                                   │
│    "이 label에 단위가 ml로 되어 있네.               │
│     FDA는 fl oz를 요구하니까 변환해야겠다."        │
│                                                     │
│ 🔧 LLM Action:                                      │
│    convert_units(250, "ml", "fl oz")                │
│                                                     │
│ 👀 Observation:                                     │
│    {"converted": "8.45 fl oz"}                      │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│ Iteration 2                                         │
├─────────────────────────────────────────────────────┤
│ 💭 LLM Reasoning:                                   │
│    "변환 완료. 이제 필수 영양소가 있는지 확인."     │
│                                                     │
│ 🔧 LLM Action:                                      │
│    check_required_nutrients([...])                  │
│                                                     │
│ 👀 Observation:                                     │
│    {"missing": ["Vitamin D", "Calcium", ...]}       │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│ Iteration 3-5                                       │
├─────────────────────────────────────────────────────┤
│ ... (계속 반복) ...                                 │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│ Final                                               │
├─────────────────────────────────────────────────────┤
│ ✅ LLM: "모든 검증 완료! 최종 리포트 생성"          │
│                                                     │
│ 📄 Output: output_errors_sample 형식 (answer 포함) │
└─────────────────────────────────────────────────────┘
```

### 사용 가능한 Tools

```python
TOOLS = [
    "dictionary_lookup",        # FDA 사전에서 용어 검색
    "convert_units",            # ml→fl oz, g→oz 변환 (tools/unit_conversion.py)
    "check_required_nutrients", # 15개 필수 영양소 체크 (tools/required_nutrients_checker.py)
    "calculate_nutrition",      # Calories 계산 검증 (tools/nutrition_calculation.py)
    "check_added_sugars_format" # Added Sugars 형식 체크 (tools/added_sugars_breakdown.py)
    "rag_lookup"                # RAG 기반 법적 문서 검색 (agents/individual-agent/legal_reference_agent.py)
]
```

### Tools 구현 방식

**✅ final/orchestrator.py와 동일한 tools 모듈 재사용**

| Tool | 구현 | 방식 |
|------|------|------|
| `dictionary_lookup` | `tools/dictionary_loader.py` | ✅ 직접 사용 |
| `convert_units` | `tools/unit_conversion.py` | ✅ 직접 사용 (FDA 반올림, zero-display 규칙 포함) |
| `check_required_nutrients` | `tools/required_nutrients_checker.py` | ✅ 직접 사용 |
| `calculate_nutrition` | `tools/nutrition_calculation.py` | ✅ 직접 사용 (4/4/9 규칙, %DV 검증) |
| `check_added_sugars_format` | `tools/added_sugars_breakdown.py` | ✅ 직접 사용 |
| `rag_lookup` | `agents/individual-agent/legal_reference_agent.py` | ✅ 직접 사용 (ChromaDB + OpenAI Embeddings) |

**장점:**
- ✅ 코드 중복 제거 (final/steps와 autonomous agent가 동일 코드 사용)
- ✅ FDA 규칙 완벽 적용 (반올림, zero-display, 소수점 자리수 등)
- ✅ 유지보수 용이 (tools 모듈만 수정하면 양쪽 시스템 모두 반영)

**구현 코드:**

```python
class AutonomousValidatorAgent:
    def __init__(self):
        # final/steps와 동일한 방식으로 tools 초기화
        self.unit_converter = UnitConversionAgent()
        self.nutrient_checker = RequiredNutrientsChecker()
        self.calc_validator = NutritionCalculationValidator()
        self.sugar_breakdown = AddedSugarsBreakdown()
    
    def _call_tool(self, name: str, args: Dict):
        if name == "convert_units":
            # ✅ tools 모듈 직접 사용 (재구현 아님!)
            result = self.unit_converter.convert(label_data)
            return result.to_dict()
```

---

## 📋 Output 형식 (Answer 필드 포함)

### 기존 vs 개선

| 항목 | 기존 | 개선 (Answer 추가) |
|------|------|-------------------|
| **오류 발견** | ✅ | ✅ |
| **법적 근거** | ✅ | ✅ |
| **해결 방법** | ❌ | ✅ **NEW!** |
| **수정 예시** | ❌ | ✅ **NEW!** |
| **단계별 지침** | ❌ | ✅ **NEW!** |

### Answer 필드 구조

```json
{
  "missing": {
    "item": "Vitamin D",
    "severity": "warning",
    "message": "Vitamin D is required per 21 CFR 101.9"
  },
  "answer": {
    "action": "add",
    "suggestion": "Add 'Vitamin D 0mcg (0%)' to Nutrition Facts label",
    "example": "Vitamin D 0mcg (0%)",
    "instruction": "Add this line at the bottom, after Protein",
    "position": "After Protein, at the bottom section"
  },
  "reference": {
    "regulation": "21 CFR 101.9(c)(8)(ii)(A)",
    "guidance": "Vitamin D is one of the four mandatory micronutrients...",
    "sources": [...]
  }
}
```

### Answer 액션 타입

```
add      → 누락된 항목 추가 (예: Vitamin D)
replace  → 값 변경 (예: 250ml → 8.45 fl oz)
reformat → 형식 수정 (예: Added Sugars 형식)
verify   → 수동 검증 필요 (예: 사전에 없는 성분)
remove   → 불필요한 항목 제거
```

---

## 🚀 사용 방법

### 1. 직접 실행

```bash
# Agent 직접 실행
python agents/autonomous_validator_agent.py html_input/chilsung_cidar.html

# 출력: test_output/autonomous_chilsung_cidar.json
```

### 2. 테스트 스크립트

```bash
# 테스트 실행
python test/test_autonomous_agent.py

# 상세 로그 + Tool 호출 기록 출력
```

### 3. Python에서 사용

```python
from parsers.html_parser import HTMLParser
from agents.autonomous_validator_agent import AutonomousValidatorAgent

# HTML 파싱
parser = HTMLParser()
label_data = parser.parse_file("html_input/chilsung_cidar.html")

# Agent 실행
agent = AutonomousValidatorAgent(
    model="gpt-4o-mini",
    max_iterations=15
)

result = agent.validate_label(
    label_data=label_data,
    html_file="chilsung_cidar.html"
)

# 결과 확인
print(f"Total Errors: {result['total_errors']}")
for error in result['errors']:
    print(f"Issue: {error.get('missing', error.get('incorrect'))}")
    print(f"Solution: {error['answer']['suggestion']}")
```

### 4. 결과 활용

```python
import json

# 결과 로드
with open('test_output/autonomous_chilsung_cidar.json') as f:
    result = json.load(f)

# 자동 수정 스크립트 생성
for error in result['errors']:
    answer = error['answer']
    
    if answer['action'] == 'add':
        print(f"TODO: Add {answer['suggestion']}")
    elif answer['action'] == 'replace':
        print(f"TODO: Replace '{answer['current']}' with '{answer['suggested']}'")
    elif answer['action'] == 'reformat':
        print(f"TODO: Reformat to: {answer['suggested']}")
```

---

## ⚖️ 장단점 비교

| 항목 | Sequential Pipeline | Autonomous Agent |
|------|---------------------|------------------|
| **실행 방식** | 모든 step 순차 실행 | LLM이 필요한 tool만 선택 |
| **유연성** | ❌ 고정된 순서 | ✅ 제품에 맞춰 적응 |
| **효율성** | ❌ 불필요한 검증도 실행 | ✅ 필요한 것만 실행 |
| **비용** | 💲 LLM 2회 (STEP 4, 5) | 💲💲💲 LLM 5-10회 |
| **LLM 호출** | ~2회 | ~5-15회 |
| **예측 가능성** | ✅ 항상 동일한 흐름 | ❌ 실행 흐름 가변적 |
| **디버깅** | ✅ 쉬움 | ❌ 어려움 |
| **확장성** | ⚠️ 코드 수정 필요 | ✅ Tool 정의만 추가 |
| **정확도** | ✅ 높음 (모든 검증) | ⚠️ LLM이 빠뜨릴 수 있음 |
| **Answer 제공** | ❌ 수동 작성 필요 | ✅ 자동 생성 |

---

## 💡 권장 사용 시나리오

### Sequential Pipeline 사용 👍

- ✅ **프로덕션 환경** (안정성 중요)
- ✅ **대량 배치 처리** (비용 절감)
- ✅ **정확도 최우선** (모든 검증 필수)
- ✅ **디버깅 필요** (오류 추적 쉬움)

### Autonomous Agent 사용 👍

- ✅ **연구/개발** (새로운 검증 추가 실험)
- ✅ **프로토타입** (빠른 기능 확장)
- ✅ **복잡한 제품** (유연한 검증 필요)
- ✅ **Answer 필요** (해결책 자동 생성)

### 하이브리드 접근 (추천!) 🎯

```python
# Phase 1: 필수 검증 (Sequential)
parsed = parse_html()
dictionary = load_dictionary()

# Phase 2: 유연한 검증 (Autonomous)
agent_result = autonomous_agent.validate(parsed)

# Phase 3: 최종 리포트
final = merge_results(parsed, agent_result)
```

---

## 📊 성능 비교

### Sequential Pipeline

```
실행 시간: ~10초
LLM 호출: 2회
비용: ~$0.0004
정확도: 100% (모든 검증 실행)
```

### Autonomous Agent

```
실행 시간: ~15-25초
LLM 호출: 5-15회
비용: ~$0.002-0.005
정확도: ~95% (LLM 판단에 따라)
```

---

## 🎯 다음 단계

- [x] Tool Annotation 구현
- [x] Answer 필드 추가
- [x] RAG 통합 (legal references 강화)
- [ ] 자동 수정 기능 (HTML 직접 수정)
- [ ] FastAPI endpoint 추가
- [ ] 캐싱 최적화
- [ ] 에러 복구 로직

---

## 📚 관련 문서

- [Output Format with Answer](docs/OUTPUT_FORMAT_WITH_ANSWER.md)
- [Tool Definitions](tools/tool_definitions.py)
- [Test Examples](test/test_autonomous_agent.py)

---

## 🎉 결론

**Autonomous Agent = Sequential Pipeline + Tool Annotation + Answer**

| 구분 | 제공 |
|------|------|
| **문제 발견** | ✅ (Sequential과 동일) |
| **법적 근거** | ✅ (Sequential과 동일) |
| **해결 방법** | ✅ **NEW! (Answer 필드)** |
| **자동 적응** | ✅ **NEW! (Tool Annotation)** |

**"무엇이 틀렸다" → "이렇게 고쳐라" → "자동 수정까지"** 🚀

