"""
FDA Label Validation API
FastAPI 기반 비동기 검증 API
"""

from fastapi import FastAPI, BackgroundTasks, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Dict, Any
import asyncio
import uuid
from datetime import datetime
from pathlib import Path
import sys

# 프로젝트 루트 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

app = FastAPI(
    title="FDA Label Validation API",
    description="AI-powered FDA food label validation system",
    version="1.0.0"
)

# CORS 설정
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ========== 전역 상태 관리 ==========
# 실제 프로덕션에서는 Redis 사용
task_store: Dict[str, Dict[str, Any]] = {}


# ========== 모델 ==========
class ValidationResponse(BaseModel):
    task_id: str
    status: str
    message: str


class StatusResponse(BaseModel):
    task_id: str
    status: str  # "processing", "completed", "failed"
    current_step: Optional[str] = None
    progress: Optional[int] = None  # 0-100
    eta_seconds: Optional[int] = None
    created_at: str
    updated_at: str


class ResultResponse(BaseModel):
    task_id: str
    status: str
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


# ========== 파이프라인 함수 (임포트) ==========
async def run_validation_pipeline(
    task_id: str, 
    html_content: str
) -> Dict[str, Any]:
    """
    전체 검증 파이프라인 실행
    
    각 STEP마다 task_store 업데이트하여 진행 상황 추적
    """
    from parsers.html_parser import HTMLParser
    from dictionary_loader import DictionaryLoader
    from tools.unit_conversion import UnitConversionAgent
    from agents.old.spell_checker_agent import HybridSpellChecker
    from agents.warning_verification_agent import WarningVerificationAgent
    from tools.required_nutrients_checker import RequiredNutrientsChecker
    from tools.nutrition_calculation import NutritionCalculationValidator
    from tools.added_sugars_breakdown import AddedSugarsBreakdown
    from agents.legal_verification_agent import LegalVerificationAgent
    
    try:
        results = {}
        
        # STEP 1: HTML 파싱
        update_task_status(task_id, "processing", "STEP 1/10: HTML Parsing", 10)
        await asyncio.sleep(0.1)  # 시뮬레이션
        # parser = HTMLParser()
        # parsed = parser.parse_html_string(html_content)
        results["step1"] = {"status": "completed"}
        
        # STEP 2: Dictionary 로드
        update_task_status(task_id, "processing", "STEP 2/10: Dictionary Loading", 20)
        # loader = DictionaryLoader()
        # dictionary = loader.load_dictionary_from_pdfs()
        results["step2"] = {"status": "completed"}
        
        # STEP 3: 단위 변환
        update_task_status(task_id, "processing", "STEP 3/10: Unit Conversion", 30)
        # converter = UnitConversionAgent()
        # converted = converter.convert(parsed)
        results["step3"] = {"status": "completed"}
        
        # STEP 4-9: 병렬 실행 가능
        update_task_status(task_id, "processing", "STEP 4-9: Parallel Validation", 40)
        
        # 텍스트 검증 블록 (4-6)
        async def text_validation():
            # STEP 4-5: 사전 + LLM
            spell_checker = HybridSpellChecker(use_llm_fallback=False)
            # spell_result = await spell_checker.check(...)
            
            verification_agent = WarningVerificationAgent()
            # verified = await verification_agent.verify_warnings(...)
            
            # STEP 6: 법적 참조
            legal_agent = LegalVerificationAgent(use_rag=False)
            # legal_result = legal_agent.verify_legal_references(...)
            
            return {"text_validation": "completed"}
        
        # 숫자 검증 블록 (7-9)
        async def number_validation():
            # STEP 7: 필수 영양소
            nutrient_checker = RequiredNutrientsChecker()
            # check_result = nutrient_checker.check(...)
            
            # STEP 8: 영양소 계산
            calc_validator = NutritionCalculationValidator()
            # calc_result = calc_validator.validate(...)
            
            # STEP 9: 첨가당 형식
            sugar_breakdown = AddedSugarsBreakdown()
            # sugar_result = sugar_breakdown.process(...)
            
            return {"number_validation": "completed"}
        
        # 병렬 실행
        text_result, number_result = await asyncio.gather(
            text_validation(),
            number_validation()
        )
        
        results["text_validation"] = text_result
        results["number_validation"] = number_result
        
        # STEP 10: 최종 리포트
        update_task_status(task_id, "processing", "STEP 10/10: Generating Report", 90)
        
        final_result = {
            "timestamp": datetime.now().isoformat(),
            "status": "success",
            "validation_results": results,
            "summary": {
                "total_errors": 0,
                "total_warnings": 0,
                "passed": True
            }
        }
        
        update_task_status(task_id, "completed", "Validation Complete", 100, final_result)
        
        return final_result
        
    except Exception as e:
        update_task_status(task_id, "failed", f"Error: {str(e)}", 0)
        raise


def update_task_status(
    task_id: str, 
    status: str, 
    step: str, 
    progress: int,
    result: Optional[Dict] = None
):
    """작업 상태 업데이트"""
    if task_id not in task_store:
        return
    
    task_store[task_id].update({
        "status": status,
        "current_step": step,
        "progress": progress,
        "updated_at": datetime.now().isoformat(),
        "result": result if status == "completed" else None,
        "error": step if status == "failed" else None
    })


# ========== API 엔드포인트 ==========

@app.get("/")
async def root():
    """API 루트"""
    return {
        "name": "FDA Label Validation API",
        "version": "1.0.0",
        "status": "running",
        "endpoints": {
            "validate": "/api/validate",
            "status": "/api/validate/{task_id}/status",
            "result": "/api/validate/{task_id}/result"
        }
    }


@app.post("/api/validate", response_model=ValidationResponse)
async def start_validation(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):
    """
    라벨 검증 시작
    
    Returns:
        task_id: 작업 추적용 ID
    """
    # 파일 검증
    if not file.filename.endswith('.html'):
        raise HTTPException(400, "Only HTML files are supported")
    
    # 파일 읽기
    html_content = await file.read()
    html_content = html_content.decode('utf-8')
    
    # Task ID 생성
    task_id = str(uuid.uuid4())
    
    # Task 상태 초기화
    task_store[task_id] = {
        "task_id": task_id,
        "status": "processing",
        "current_step": "Initializing...",
        "progress": 0,
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
        "result": None,
        "error": None
    }
    
    # 백그라운드 작업 시작
    background_tasks.add_task(
        run_validation_pipeline,
        task_id,
        html_content
    )
    
    return ValidationResponse(
        task_id=task_id,
        status="processing",
        message=f"Validation started. Use task_id to check status."
    )


@app.get("/api/validate/{task_id}/status", response_model=StatusResponse)
async def get_validation_status(task_id: str):
    """
    검증 진행 상황 확인
    """
    if task_id not in task_store:
        raise HTTPException(404, "Task not found")
    
    task = task_store[task_id]
    
    # ETA 계산 (간단한 추정)
    eta = None
    if task["status"] == "processing" and task["progress"] > 0:
        # 진행률 기반 추정
        elapsed = (datetime.now() - datetime.fromisoformat(task["created_at"])).total_seconds()
        if task["progress"] > 0:
            total_estimated = elapsed / (task["progress"] / 100)
            eta = int(total_estimated - elapsed)
    
    return StatusResponse(
        task_id=task_id,
        status=task["status"],
        current_step=task["current_step"],
        progress=task["progress"],
        eta_seconds=eta,
        created_at=task["created_at"],
        updated_at=task["updated_at"]
    )


@app.get("/api/validate/{task_id}/result", response_model=ResultResponse)
async def get_validation_result(task_id: str):
    """
    검증 결과 가져오기
    """
    if task_id not in task_store:
        raise HTTPException(404, "Task not found")
    
    task = task_store[task_id]
    
    if task["status"] == "processing":
        raise HTTPException(400, "Validation still in progress")
    
    if task["status"] == "failed":
        return ResultResponse(
            task_id=task_id,
            status="failed",
            error=task["error"]
        )
    
    return ResultResponse(
        task_id=task_id,
        status="completed",
        result=task["result"]
    )


@app.delete("/api/validate/{task_id}")
async def cancel_validation(task_id: str):
    """
    검증 작업 취소 및 삭제
    """
    if task_id not in task_store:
        raise HTTPException(404, "Task not found")
    
    del task_store[task_id]
    
    return {"message": "Task deleted successfully"}


# ========== 추가 엔드포인트 (선택적) ==========

@app.post("/api/validate/quick")
async def quick_validation(file: UploadFile = File(...)):
    """
    빠른 검증 (텍스트 검증만)
    
    STEP 1-6만 실행하여 빠른 결과 제공
    """
    # 구현...
    return {"message": "Quick validation"}


@app.get("/health")
async def health_check():
    """헬스 체크"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "active_tasks": len(task_store)
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )

