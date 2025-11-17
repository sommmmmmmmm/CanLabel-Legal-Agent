# CanLabel Legal Agent

FDA 식품 라벨 규정 준수 검증을 위한 **Autonomous AI Agent** 시스템

## 목차

- [프로젝트 개요](#프로젝트-개요)
- [AI Agent란?](#ai-agent란)
- [시스템 아키텍처](#시스템-아키텍처)
- [Agent 설계 철학](#agent-설계-철학)
- [핵심 구성요소](#핵심-구성요소)
- [설치 및 실행](#설치-및-실행)
- [사용 예시](#사용-예시)

---

## 프로젝트 개요

### 목적
미국 FDA 규정(21 CFR 101)에 따라 식품 라벨의 법적 준수 여부를 **자율적으로 검증**하는 AI Agent 시스템

### 주요 기능
- 필수 영양소 누락 검증 (15개 항목)
- 단위 변환 (metric ↔ US customary)
- Added Sugars 형식 및 %DV 계산
- 폰트 크기, 들여쓰기, 구분선 등 스타일 검증
- FDA 규정 자동 참조 (RAG 기반)
- 상세한 수정 가이드 제공

### 기술 스택
- **LLM**: OpenAI GPT-4o-mini (Tool Calling)
- **Framework**: Python + OpenAI SDK
- **Vector DB**: ChromaDB (RAG for legal documents)
- **Pattern**: ReAct (Reasoning + Acting)
- **Architecture**: Hybrid Agent (LLM + Rule-based)

---

## AI Agent란?

### Agent의 정의

**Agent(에이전트)**는 **환경을 인식하고, 목표를 달성하기 위해 자율적으로 행동하는 소프트웨어 시스템**입니다.

### Agent의 4대 핵심 특성

```
┌─────────────────────────────────────────────────────┐
│ 1. 자율성 (Autonomy)                                │
│    → 스스로 결정을 내리고 실행                       │
│                                                      │
│ 2. 목표 지향성 (Goal-oriented)                      │
│    → 명확한 목표를 달성하려고 노력                   │
│                                                      │
│ 3. 환경 상호작용 (Environment Interaction)         │
│    → 도구(Tools)를 사용해 환경과 상호작용           │
│                                                      │
│ 4. 적응성 (Adaptability)                            │
│    → 상황에 맞게 전략을 조정                         │
└─────────────────────────────────────────────────────┘
```

### Agent vs 일반 프로그램

| 특성 | 일반 프로그램 | AI Agent |
|------|--------------|----------|
| **실행 방식** | 고정된 순서 | 동적으로 결정 |
| **의사결정** | if-else 규칙 | LLM 추론 |
| **적응력** | 없음 (같은 동작 반복) | 있음 (상황에 맞게 조정) |
| **도구 사용** | 미리 정해진 호출 | 필요시 선택적 호출 |
| **예시** | 신호등 시스템 | ChatGPT, AutoGPT |

### 우리 Agent의 특징

**Tool-using LLM Agent with ReAct Pattern**

```
┌─────────────────────────────────────────┐
│         Hybrid Agent                    │
│  (LLM + Rule-based 결합)                │
├─────────────────────────────────────────┤
│                                          │
│  LLM Part (자율적):                      │
│  ├─ Tool 선택 및 실행 순서 결정          │
│  ├─ 검증 완료 여부 판단                  │
│  ├─ 법적 분석 및 요약 생성               │
│  └─ 상황에 맞는 전략 조정                │
│                                          │
│  Rule-based Part (결정적):              │
│  ├─ 에러 형식 표준화 (Adapter)           │
│  ├─ FDA 규정 참조 생성                   │
│  ├─ 영양소 예시 제공                     │
│  └─ %DV 계산                             │
│                                          │
└─────────────────────────────────────────┘
```

**왜 Hybrid인가?**
- **LLM**: 복잡한 추론과 의사결정 (유연성)
- **Rule**: 정확한 계산과 표준화 (신뢰성)
- **결합**: Production 환경에 최적 (속도 + 정확성)

---

## 시스템 아키텍처

### 전체 구조

```
┌─────────────────────────────────────────────────────┐
│                   CLI / Main Entry                   │
│            python autonomous_validator_agent.py      │
└────────────────────┬────────────────────────────────┘
                     │
                     ▼
           ┌─────────────────────┐
           │   HTML Parser       │
           │  (BeautifulSoup)    │
           │  - CSS 스타일 추출  │
           │  - 영양 정보 파싱   │
           └──────────┬──────────┘
                      │
                      ▼
        ┌──────────────────────────────┐
        │  AutonomousValidatorAgent    │
        │      (ReAct Loop)            │
        ├──────────────────────────────┤
        │  • LLM (gpt-4o-mini)         │
        │  • 7개 Tool 사용             │
        │  • Adapter 패턴              │
        └──────────┬───────────────────┘
                   │
                   ▼
        ┌──────────────────────────────┐
        │   Tools (7개)                │
        ├──────────────────────────────┤
        │  1. dictionary_lookup        │
        │  2. convert_units            │
        │  3. check_required_nutrients │
        │  4. calculate_nutrition      │
        │  5. check_added_sugars       │
        │  6. check_label_formatting   │
        │  7. rag_lookup (ChromaDB)    │
        └──────────┬───────────────────┘
                   │
                   ▼
        ┌──────────────────────────────┐
        │   Error Adapters             │
        │  (Tool 결과 → 표준 형식)     │
        └──────────┬───────────────────┘
                   │
                   ▼
        ┌──────────────────────────────┐
        │   Final Output (JSON)        │
        │  test_output/autonomous_*.json│
        └──────────────────────────────┘
```

### ReAct Loop 상세 구조

**ReAct = Reasoning (추론) + Acting (행동)**

```
START
  │
  ├─ Initialize State
  │  ├─ messages = [system_prompt, user_message]
  │  ├─ errors = []
  │  └─ iteration = 0
  │
  ▼
┌────────────────────────────────────────────┐
│ LOOP: ReAct Iteration (max 15회)          │
│                                            │
│  ┌──────────────────────────────────────┐ │
│  │ NODE 1: REASONING (LLM)              │ │
│  │  ├─ Input: messages (대화 히스토리)  │ │
│  │  ├─ LLM: gpt-4o-mini                 │ │
│  │  ├─ Tools: 7개 도구 제공              │ │
│  │  └─ Output: assistant_message        │ │
│  │     ├─ tool_calls: [...] 또는        │ │
│  │     └─ content: "완료" 판단           │ │
│  └──────────┬───────────────────────────┘ │
│             │                              │
│             ▼                              │
│  ┌──────────────────────────────────────┐ │
│  │ DECISION NODE                        │ │
│  │  Has tool_calls?                     │ │
│  │  ├─ YES → Continue                   │ │
│  │  └─ NO  → Exit Loop                  │ │
│  └──────────┬───────────────────────────┘ │
│             │ YES                          │
│             ▼                              │
│  ┌──────────────────────────────────────┐ │
│  │ NODE 2: ACTING (Tool Execution)      │ │
│  │  For each tool_call:                 │ │
│  │  ├─ _call_tool()                     │ │
│  │  ├─ Adapter.convert()                │ │
│  │  └─ Append to messages & errors      │ │
│  └──────────┬───────────────────────────┘ │
│             │                              │
│             ▼                              │
│  ┌──────────────────────────────────────┐ │
│  │ UPDATE STATE                         │ │
│  │  ├─ messages += tool_results         │ │
│  │  ├─ errors += converted_errors       │ │
│  │  └─ iteration++                      │ │
│  └──────────┬───────────────────────────┘ │
│             │                              │
│             └──────────┐                   │
│                        ▼                   │
└────────────────────────┼───────────────────┘
                         │
                    Loop Back
                         │
                         ▼
              ┌──────────────────┐
              │ EXIT CONDITIONS  │
              │ ├─ No tool_calls │
              │ ├─ Max iterations│
              │ └─ LLM 완료 판단 │
              └────────┬─────────┘
                       │
                       ▼
              ┌─────────────────┐
              │ FINAL OUTPUT    │
              │ ├─ Collect errors│
              │ ├─ Add metadata │
              │ └─ Save JSON    │
              └─────────────────┘
```

### Node, Edge, State 개념

#### **Node (노드)**: 시스템의 각 단계

```
Node 1: LLM Reasoning
  - 역할: 다음 행동 결정
  - 입력: messages (대화 히스토리)
  - 처리: OpenAI API 호출
  - 출력: tool_calls 또는 완료 메시지

Node 2: Tool Execution
  - 역할: 선택된 도구 실행
  - 입력: tool_calls
  - 처리: _call_tool() → Adapter
  - 출력: tool_results

Node 3: Result Processing
  - 역할: 결과를 표준 형식으로 변환
  - 입력: tool_results
  - 처리: Adapter.convert()
  - 출력: standardized_errors
```

#### **Edge (엣지)**: Node 사이의 전환 규칙

```
Edge 1: Reasoning → Tool Execution (조건부)
  조건: if assistant_message.tool_calls exists
  의미: "LLM이 Tool을 호출하기로 결정함"

Edge 2: Tool Execution → Reasoning (순환)
  조건: if iteration < max_iterations
  의미: "다음 반복으로 돌아가서 재평가"

Edge 3: Reasoning → Complete (종료)
  조건: if not tool_calls or iteration >= max
  의미: "검증 완료 또는 최대 반복 도달"
```

#### **State (상태)**: 시스템의 현재 정보

```python
agent_state = {
    # 진행 상황
    "iteration": 2,
    "max_iterations": 15,
    
    # LLM 대화 히스토리
    "messages": [
        {"role": "system", "content": "..."},
        {"role": "user", "content": "..."},
        {"role": "assistant", "tool_calls": [...]},
        {"role": "tool", "content": "..."}
    ],
    
    # 검증 중인 데이터
    "current_label_data": {
        "product_name": "Chilsung Cidar",
        "nutrition_info": {...},
        "ingredients": [...]
    },
    
    # 원본 HTML (CSS 검증용)
    "current_html_content": "<html>...",
    
    # 누적된 에러
    "errors": [
        {
            "location": {...},
            "missing": {...},
            "answer": {...},
            "reference": {...}
        },
        ...
    ],
    
    # Tool 호출 로그
    "tool_calls_log": [
        {"tool": "convert_units", "args": {...}, "result": {...}},
        {"tool": "check_required_nutrients", "args": {...}, "result": {...}},
        ...
    ]
}
```

---

## Agent 설계 철학

### 1. 자율성 (Autonomy) 우선

**일반 스크립트 (고정 순서):**
```python
def validate():
    step1_convert_units()      # 항상 1번
    step2_check_nutrients()    # 항상 2번
    step3_check_sugars()       # 항상 3번
    # 모든 제품에 같은 순서 적용
```

**우리 Agent (동적 결정):**
```python
while not_complete:
    # LLM이 상황에 맞게 결정
    decision = llm.decide_next_action()
    
    if decision == "call_tool":
        tool, args = llm.choose_tool()
        execute(tool, args)
    elif decision == "complete":
        break
```

**실제 동작 예시:**

```
제품 1: 칠성사이다 (탄산음료)
├─ Iteration 1: 단위 변환, 영양소 체크, Sugar 검증, Ingredient 6개 조회
├─ Iteration 2: RAG로 Ingredient 6개 FDA 승인 확인
└─ Iteration 3: 완료 판단

제품 2: 만약 우유라면?
├─ Iteration 1: 영양소 체크, Vitamin D/Calcium 중점
├─ Iteration 2: Saturated Fat 상세 분석
├─ Iteration 3: RAG로 유제품 관련 규정 확인
└─ Iteration 4: 완료 판단
```

### 2. Tool을 통한 환경 상호작용

Agent는 **직접 계산/처리하지 않고 도구를 사용**합니다:

```
LLM: "Saturated Fat이 누락되었네? check_required_nutrients 호출해야겠다"
  → Tool 호출
  → 결과 확인
  → "8개나 누락! RAG로 법적 근거 찾아야지"
  → rag_lookup 호출
  → 완료
```

### 3. Adapter 패턴으로 관심사 분리

**Tool**: 검증 로직만 집중 (재사용 가능)
```python
class RequiredNutrientsChecker:
    def validate(self, label_data):
        # "무엇이 빠졌는가?"만 확인
        return {"missing": ["Saturated Fat"]}
```

**Adapter**: 출력 형식 변환 (유연한 형식 변경)
```python
class RequiredNutrientsAdapter:
    def convert(self, tool_result):
        # "어떻게 보여줄 것인가?" 결정
        return {
            "location": {...},
            "missing": {
                "item": "Saturated Fat",
                "severity": "critical",
                "message": "Saturated Fat is required per 21 CFR 101.9"
            },
            "answer": {
                "example": "Saturated Fat 0g (0%)",
                "instruction": "Insert under Total Fat and indent it"
            },
            "reference": {
                "regulation": "21 CFR 101.9(c)(2)",
                "guidance": "...",
                "sources": [...]
            }
        }
```

**장점:**
- Tool은 단순하고 재사용 가능
- 출력 형식 변경 시 Adapter만 수정
- LLM 호출 없이 빠른 변환

### 4. RAG (Retrieval Augmented Generation)

**ChromaDB에 891개 FDA 문서 임베딩:**
- 21 CFR 101.x (Nutrition Labeling)
- FDA Guidance Documents
- Ingredient Definitions

**LLM이 필요시 자동으로 RAG 활용:**
```
LLM: "Natural Flavor가 사전에 없네?"
  → dictionary_lookup: NOT FOUND
  → "RAG로 확인해보자"
  → rag_lookup("Is Natural Flavor allowed per FDA?")
  → RAG: "Yes, per 21 CFR 101.22"
  → "에러 아님! 다음으로"
```

---

## 핵심 구성요소

### 1. Tools (7개)

| Tool | 역할 | 출력 |
|------|------|------|
| `dictionary_lookup` | FDA 사전에서 ingredient/nutrient 검색 | found: true/false |
| `convert_units` | 단위 변환 (ml→fl oz, g→oz) | conversions: [...] |
| `check_required_nutrients` | 15개 필수 영양소 누락 체크 | missing: [...] |
| `calculate_nutrition` | Calorie 계산 검증 | errors: [...] |
| `check_added_sugars_format` | Added Sugars 형식 및 %DV | is_valid, required_format |
| `check_label_formatting` | 폰트, 들여쓰기, 구분선 검증 | errors, warnings |
| `rag_lookup` | ChromaDB에서 법적 근거 검색 | answer, sources |

### 2. Error Adapters (4개)

```python
# agents/error_adapters.py

ErrorAdapter (기본 클래스)
├── RequiredNutrientsAdapter    # 영양소 누락 → 에러 형식
├── UnitConversionAdapter        # 단위 변환 → 에러 형식
├── AddedSugarsAdapter           # Sugar 형식 → 에러 형식
└── LabelFormattingAdapter       # CSS 검증 → 에러 형식

AdapterFactory
└── get_adapter(tool_name) → 적절한 Adapter 반환
```

### 3. 디렉토리 구조

```
CanLabel-Legal-Agent/
├── agents/
│   ├── autonomous_validator_agent.py  # Main Agent (ReAct Loop)
│   ├── error_adapters.py              # Tool 결과 → 표준 형식 변환
│   └── individual-agent/
│       └── legal_reference_agent.py   # RAG Agent
├── tools/
│   ├── dictionary_loader.py           # FDA 사전
│   ├── unit_conversion.py             # 단위 변환
│   ├── required_nutrients_checker.py  # 필수 영양소
│   ├── nutrition_calculation.py       # 영양 계산
│   ├── added_sugars_breakdown.py      # Added Sugars
│   └── style_validator.py             # CSS 스타일
├── parsers/
│   ├── html_parser.py                 # HTML → 구조화 데이터
│   └── pdf_parser.py                  # PDF → 텍스트
├── data/
│   ├── chromadb/                      # Vector DB (891 문서)
│   ├── legal/                         # 21 CFR PDFs
│   ├── ingredients/                   # Ingredient 사전
│   └── factors/                       # 기타 참고 문서
├── html_input/                        # 검증할 HTML 파일
├── test_output/                       # 결과 JSON 파일
└── build_chromadb.py                  # DB 구축 스크립트
```

---

## 설치 및 실행

### 1. 환경 설정

```bash
# Python 3.8+ 필요
python3 --version

# 의존성 설치
pip install -r requirements.txt

# .env 파일 생성
echo "OPENAI_API_KEY=your-api-key-here" > .env
```

### 2. ChromaDB 구축 (최초 1회)

```bash
# 모든 PDF 문서를 ChromaDB에 임베딩
python3 build_chromadb.py --overwrite

# 확인
python3 -c "import chromadb; c = chromadb.PersistentClient(path='data/chromadb'); print(f'Documents: {c.get_collection(\"fda_regulations\").count()}')"
```

### 3. Agent 실행

```bash
# 단일 HTML 파일 검증
python3 agents/autonomous_validator_agent.py html_input/chilsung_cidar.html

# 결과 확인
cat test_output/autonomous_chilsung_cidar.json
```

### 4. 일괄 검증

```bash
# 모든 HTML 파일 검증
for file in html_input/*.html; do
    python3 agents/autonomous_validator_agent.py "$file"
done
```

---

## 사용 예시

### 입력: HTML 식품 라벨

```html
<!-- html_input/chilsung_cidar.html -->
<div class="nutrition-facts">
  <h1>Nutrition Facts</h1>
  <div class="serving-size">Serving size 8.45 fl oz</div>
  <div class="calories">Calories 110</div>
  <div class="nutrient">Total Fat 0g</div>
  <div class="nutrient">Sodium 6mg</div>
  <div class="nutrient">Total Carbohydrate 28g</div>
  <div class="nutrient-indent">Total Sugars 27g</div>
  <div class="nutrient-indent">Includes 27g Added Sugars (27%)</div>
  <div class="nutrient">Protein 0g</div>
</div>
```

### 실행 과정

```
Autonomous Validation Agent 시작...

============================================================
Iteration 1/15
============================================================

Tool: convert_units
   Args: {"value": 8.45, "from_unit": "fl oz", "to_unit": "ml"}
   Result: {"converted": "8.45 fl oz (250ml)"}

Tool: check_required_nutrients
   Args: {"nutrients": [...]}
   Result: {"missing": ["Saturated Fat", "Trans Fat", ...]}

Tool: check_added_sugars_format
   Args: {"added_sugars_text": "27g Added Sugars (27%)"}
   Result: {"required_format": "Includes 27g Added Sugars 54%"}

Tool: check_label_formatting
   Args: {"check_all": true}
   Result: {"success": true, "errors": [], "warnings": []}

Tool: dictionary_lookup × 6
   (Purified Water, Sugar, Citric Acid, ...)

============================================================
Iteration 2/15
============================================================

Tool: rag_lookup × 6
   Args: {"query": "Is Purified Water allowed per FDA?"}
   Result: {"answer": "Yes, per 21 CFR 101.4"}

============================================================
Iteration 3/15
============================================================

LLM이 검증 완료 판단

============================================================
VALIDATION COMPLETE
============================================================
Product: Chilsung Cidar
Total Errors: 10
Tool Calls: 17
Iterations: 3
```

### 출력: 상세 에러 리포트

```json
{
  "product_name": "Chilsung Cidar",
  "total_errors": 10,
  "errors": [
    {
      "location": {
        "selector": "div.nutrition-facts",
        "element_type": "serving-size"
      },
      "incorrect": {
        "current_value": "8.45fl oz",
        "issue": "Serving size format needs adjustment",
        "severity": "critical",
        "message": "Serving size should include both US and metric units"
      },
      "answer": {
        "action": "replace",
        "current": "8.45fl oz",
        "suggested": "8.45 fl oz (250ml)",
        "instruction": "Change serving size from '8.45fl oz' to '8.45 fl oz (250ml)'"
      },
      "reference": {
        "regulation": "21 CFR 101.9(b)(5)",
        "guidance": "Serving sizes must be expressed in both household measures and metric measures",
        "sources": [{"source": "21 CFR 101.9", "category": "legal"}]
      }
    },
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
        "example": "Saturated Fat 0g (0%)",
        "instruction": "Insert this line under 'Total Fat' and indent it",
        "position": "Under Total Fat, indented"
      },
      "reference": {
        "regulation": "21 CFR 101.9(c)(2)",
        "guidance": "Saturated fat must be declared on the Nutrition Facts label",
        "sources": [{"source": "21 CFR 101.9", "category": "legal"}]
      }
    },
    {
      "location": {
        "selector": "div.nutrition-facts .nutrient-added-sugars",
        "element_type": "nutrient"
      },
      "incorrect": {
        "current_value": "27g Added Sugars (27%)",
        "issue": "Incorrect Added Sugars format",
        "severity": "warning",
        "message": "Added Sugars must follow FDA required format"
      },
      "answer": {
        "action": "reformat",
        "current": "27g Added Sugars (27%)",
        "suggested": "Includes 27g Added Sugars 54%",
        "instruction": "Change format to: 'Includes 27g Added Sugars 54%'",
        "example": "Total Sugars 27g\n  Includes 27g Added Sugars 54%"
      },
      "reference": {
        "regulation": "21 CFR 101.9(c)(6)(iii)",
        "guidance": "Added sugars must be indented and formatted with %DV",
        "sources": [{"source": "21 CFR 101.9", "category": "legal"}]
      }
    }
  ],
  "metadata": {
    "timestamp": "2025-11-17T16:04:32",
    "model": "gpt-4o-mini",
    "iterations": 3,
    "tool_calls": 17
  }
}
```

### Severity 분류

| Severity | 의미 | 예시 |
|----------|------|------|
| **critical** | FDA 필수 요구사항 위반 (반드시 수정) | Saturated Fat 누락, Serving size 형식 |
| **warning** | 권장 사항 위반 (수정 권장) | Cholesterol 누락, Added Sugars %DV 오류 |
| **info** | 개선 제안 (선택적) | CSS 폰트 크기 권장사항 |

---

## 고급 기능

### 1. Tool 사용 통계 확인

```python
import json

with open('test_output/autonomous_chilsung_cidar.json') as f:
    data = json.load(f)

print(f"Total Tool Calls: {data['metadata']['tool_calls']}")
print(f"Iterations: {data['metadata']['iterations']}")

# Tool별 사용 빈도 분석
# (agents/autonomous_validator_agent.py에 tool_usage 기록 추가 가능)
```

### 2. 커스텀 Tool 추가

```python
# tools/my_custom_tool.py
class MyCustomTool:
    def validate(self, label_data):
        # 커스텀 검증 로직
        return {"errors": [...]}

# agents/error_adapters.py
class MyCustomAdapter(ErrorAdapter):
    def convert(self, tool_result, args=None):
        # 결과 변환
        return [...]

# agents/autonomous_validator_agent.py
TOOLS.append({
    "type": "function",
    "function": {
        "name": "my_custom_tool",
        "description": "...",
        "parameters": {...}
    }
})
```

### 3. 다른 LLM 사용

```python
# .env 파일
OPENAI_API_KEY=your-key
# 또는
ANTHROPIC_API_KEY=your-key

# agents/autonomous_validator_agent.py
# OpenAI 대신 다른 LLM 사용 가능
# (단, Tool Calling 지원 필요)
```

---

## 프로젝트 구조 상세

### Agent 패턴

**ReAct (Reasoning + Acting)**
- **Reasoning**: LLM이 다음 행동을 결정
- **Acting**: Tool을 호출하고 결과를 받음
- **반복**: 목표 달성까지 반복

### 데이터 흐름

```
HTML 파일
  ↓
HTML Parser → 구조화 데이터 (JSON)
  ↓
Agent (ReAct Loop)
  ├─ LLM Reasoning → Tool 선택
  ├─ Tool Execution → 검증 실행
  ├─ Adapter → 결과 표준화
  └─ 반복
  ↓
최종 에러 리포트 (JSON)
```

### 확장성

- **Tool 추가**: 새로운 검증 로직을 Tool로 추가
- **Adapter 추가**: 새로운 출력 형식 지원
- **LLM 교체**: OpenAI 외 다른 LLM 사용 가능
- **언어 지원**: 다국어 메시지 생성 (Adapter 수정)

---

## FAQ

### Q: Agent가 잘못된 Tool을 호출하면?

**A:** LLM이 실수할 수 있지만, 여러 안전장치가 있습니다:
1. Tool 실행 실패 시 에러 메시지를 LLM에게 전달
2. LLM이 다음 반복에서 다른 전략 시도
3. 최대 15회 반복 제한으로 무한 루프 방지

### Q: 왜 LLM이 에러 메시지를 생성 안 하나요?

**A:** 속도와 일관성을 위한 설계입니다:
- **Adapter 방식**: 즉시 변환, 항상 같은 형식
- **LLM 방식**: 추가 API 호출 필요, 비용 증가, 일관성 낮음
- **Production에는 Adapter가 유리**

### Q: ChromaDB는 왜 필요한가요?

**A:** RAG (Retrieval Augmented Generation)를 위해:
- 891개 FDA 문서를 벡터 DB에 저장
- LLM이 필요시 관련 규정을 자동으로 검색
- 정확한 법적 근거 제공

### Q: 다른 제품(우유, 과자 등)도 검증 가능한가요?

**A:** 네! Agent는 자율적으로 적응합니다:
- 제품별로 다른 Tool 선택
- 제품별로 다른 검증 순서
- 제품별로 다른 규정 참조

---

## 라이선스

MIT License

---

## 기여

Pull Request 환영합니다!

### 기여 방법
1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

---

## 연락처

프로젝트 관련 문의: [GitHub Issues](https://github.com/your-repo/issues)

---

## 참고 자료

- [FDA 21 CFR 101.9 - Nutrition Labeling](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-101/subpart-A/section-101.9)
- [OpenAI Function Calling](https://platform.openai.com/docs/guides/function-calling)
- [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/abs/2210.03629)
- [ChromaDB Documentation](https://docs.trychroma.com/)

