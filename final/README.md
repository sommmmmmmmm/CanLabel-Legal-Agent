# FDA Label Validation Pipeline - Final Version

**완전히 모듈화된 검증 파이프라인**

---

## 📁 파일 구조

```
final/
├─ orchestrator.py           # 통합 실행기 (100 lines)
├─ steps/                    # 각 단계 모듈
│  ├─ __init__.py
│  ├─ step1_html_parser.py
│  ├─ step2_dictionary.py
│  ├─ step3_spell_check.py
│  ├─ step4_llm_verify.py
│  ├─ step5_legal_ref.py
│  ├─ step6_unit_convert.py
│  ├─ step7_nutrients.py
│  ├─ step8_calculation.py
│  ├─ step9_sugar.py
│  └─ step10_report.py
└─ README.md (this file)
```

---

## 🚀 빠른 시작

```bash
# 단일 명령으로 전체 검증 실행
python final/orchestrator.py html_input/chilsung_cidar.html

# 출력 디렉토리 지정
python final/orchestrator.py input.html --output my_results/
```

---

## 📊 파이프라인 흐름

```
STEP 1: HTML 파싱
   └─ 입력: chilsung_cidar.html
   └─ 출력: step1_parsed.json

STEP 2: Dictionary 로드
   └─ 출력: step2_dictionary.json

# 텍스트 검증
STEP 3: 사전 기반 검증
   └─ 출력: step3_spell_checked.json

STEP 4: LLM 경고 검증
   └─ 출력: step4_warning_verified.json

STEP 5: 법적 참조 확인
   └─ 출력: step5_legal_references.json

# 숫자 검증
STEP 6: 단위 변환
   └─ 출력: step6_unit_converted.json

STEP 7: 필수 영양소 체크
   └─ 출력: step7_nutrients_checked.json

STEP 8: 영양소 계산 검증
   └─ 출력: step8_calculation_validated.json

STEP 9: 첨가당 형식 체크
   └─ 출력: step9_sugars_checked.json

# 최종
STEP 10: 최종 리포트 생성
   └─ 출력: step10_final_report.json ⭐ (output_errors 형식)
   └─ 출력: step10_detailed_report.json (디버깅용)
```

---

## 🎯 핵심 특징

### **1. 완전한 모듈화**
- 각 STEP이 독립된 모듈
- `execute()` 함수만 export
- 쉬운 유지보수

### **2. 단일 실행**
```python
# orchestrator.py
async def run(self, html_file):
    step1 = await step1_html_parser.execute(...)
    step2 = step2_dictionary.execute(...)
    step3 = await step3_spell_check.execute(...)
    # ...
    step10 = step10_report.execute(...)
```

### **3. output_errors 형식 호환**
```json
{
  "product_name": "...",
  "source_html": "...",
  "product_type": "...",
  "total_errors": N,
  "errors": [...]
}
```

---

## 📝 사용 예시

### **1. CLI 실행**
```bash
$ python final/orchestrator.py html_input/chilsung_cidar.html

======================================================================
  FDA Label Validation Pipeline
======================================================================
  Output Directory: test_output
======================================================================

======================================================================
STEP 1/10: HTML Parsing
======================================================================
📄 입력 파일: html_input/chilsung_cidar.html
   제품명: Chilsung Cidar
   성분: 6개
✅ 저장: test_output/step1_parsed.json

...

======================================================================
STEP 10/10: Final Report Generation
======================================================================
   판정: ⚠️ ISSUES FOUND
   총 오류/경고: 6개
   심각도별:
      - warning: 4개
      - info: 2개
✅ 저장: test_output/step10_final_report.json

======================================================================
✅ 파이프라인 완료!
======================================================================
```

### **2. 프로그래밍 방식**
```python
from final.orchestrator import ValidationOrchestrator
from pathlib import Path
import asyncio

async def validate():
    orchestrator = ValidationOrchestrator(output_dir="results")
    result = await orchestrator.run(Path("input.html"))
    
    print(f"Total errors: {result['total_errors']}")
    return result

asyncio.run(validate())
```

### **3. API 통합**
```python
# FastAPI
from final.orchestrator import ValidationOrchestrator

@app.post("/api/validate")
async def validate(file: UploadFile, background_tasks: BackgroundTasks):
    task_id = str(uuid.uuid4())
    
    async def run():
        orchestrator = ValidationOrchestrator()
        result = await orchestrator.run(file_path)
        save_result(task_id, result)
    
    background_tasks.add_task(run)
    return {"task_id": task_id}
```

---

## 🔧 개발 가이드

### **새로운 STEP 추가**

1. `final/steps/stepN_name.py` 생성
```python
def execute(input_data, output_dir):
    print(f"STEP N: My Step")
    # 로직 구현
    result = do_something(input_data)
    
    # 저장
    with open(output_dir / "stepN_output.json", 'w') as f:
        json.dump(result, f)
    
    return result
```

2. `final/steps/__init__.py` 업데이트
```python
from . import stepN_name

__all__ = [..., 'stepN_name']
```

3. `final/orchestrator.py` 업데이트
```python
async def run(self):
    # ...
    stepN_result = stepN_name.execute(...)
    # ...
```

---

## 🎉 완료!

이제 **단 한 줄**로 전체 파이프라인을 실행할 수 있습니다:

```bash
python final/orchestrator.py input.html
```

**결과**: `test_output/step10_final_report.json` (output_errors 형식) ⭐

